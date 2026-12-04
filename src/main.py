import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from secure import Secure
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from infrastructure.cache.redis import close_redis, init_redis, ping_redis
from infrastructure.config.logging_config import setup_logging
from infrastructure.config.settings import settings
from infrastructure.database.connection import get_db
from infrastructure.rate_limiting.limiters import (
    enforce_rate_limit,
    limiter_5_per_minute,
    limiter_10_per_minute,
)
from infrastructure.scheduler.brief_jobs import fail_orphan_brief_runs
from infrastructure.scheduler.service import scheduler_service
from presentation.api.v2.router import api_router
from presentation.dependencies.idempotency_deps import IDEMPOTENT_REPLAYED_HEADER
from presentation.middleware.exception_handler import (
    generic_exception_handler,
    http_exception_handler,
    lunance_exception_handler,
    validation_exception_handler,
)
from presentation.middleware.request_logging import RequestLoggingMiddleware
from shared.exceptions.base import LunanceException

# Configurar logging
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_redis(settings.REDIS_URL)
    if not await ping_redis():
        # La app arranca igual: los rate limits dejan pasar (o responden 503 en login y
        # registro) hasta que Redis vuelva.
        logger.error("Redis is not reachable at startup")
    await fail_orphan_brief_runs()
    scheduler_service.start()
    yield
    scheduler_service.shutdown()
    await close_redis()

    for handler in logging.getLogger().handlers:
        if hasattr(handler, "close"):
            handler.flush()
            handler.close()


app = FastAPI(
    title="Lunance IA - Your Personal Intelligence Assistant",
    description="Manage your finances efficiently with our API",
    version="2.0.0",
    docs_url="/docs" if settings.ENVIRONMENT.upper() != "PROD" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT.upper() != "PROD" else None,
    openapi_url="/openapi.json" if settings.ENVIRONMENT.upper() != "PROD" else None,
    lifespan=lifespan,
)
secure_header = Secure.with_default_headers()

# Configurar CORS
if settings.ENVIRONMENT.upper() == "PROD":
    origins = [
        "https://preview.lunance.app",
        "https://api.lunance.app",
        "https://lunance.app",
    ]
elif settings.ENVIRONMENT.upper() in ["DEV", "TEST"]:
    origins = [settings.FRONTEND_URL]
else:
    raise ValueError("Invalid environment")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Para que la web sepa cuándo una respuesta es la repetición de un reintento.
    expose_headers=[IDEMPOTENT_REPLAYED_HEADER],
)
app.add_middleware(RequestLoggingMiddleware)

# Registrar manejadores de excepciones
app.add_exception_handler(LunanceException, lunance_exception_handler)  # type: ignore[arg-type]
app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
app.add_exception_handler(Exception, generic_exception_handler)


# Swagger/ReDoc (solo habilitados fuera de PROD) cargan JS/CSS desde CDN y usan
# scripts inline, incompatibles con el CSP por defecto de `secure`.
DOCS_PATHS = {"/docs", "/redoc", "/openapi.json"}


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    await secure_header.set_headers_async(response)
    response.headers["Cache-Control"] = "no-store"
    if request.url.path in DOCS_PATHS:
        del response.headers["Content-Security-Policy"]
    return response


# Incluir rutas de la nueva arquitectura
app.include_router(api_router, prefix="/api/v2")


@app.get("/")
async def root(request: Request):
    await enforce_rate_limit(limiter_10_per_minute, request)
    return {
        "message": "Hello World",
        "version": "1.0.0",
    }


@app.get("/health")
async def health_check(request: Request, db: AsyncSession = Depends(get_db)):
    await enforce_rate_limit(limiter_5_per_minute, request)
    try:
        await db.execute(text("SELECT 1"))
        db_status = {"status": "healthy"}
    except Exception:
        db_status = {"status": "unhealthy"}
    redis_status = {"status": "healthy" if await ping_redis() else "unhealthy"}

    return {
        "API": "healthy",
        "version": "1.0.0",
        "services": db_status,
        "redis": redis_status,
    }
