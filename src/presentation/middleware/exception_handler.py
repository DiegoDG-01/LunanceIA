"""Manejador global de excepciones para estandarizar respuestas de error."""

import logging

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from infrastructure.config.settings import settings
from presentation.schemas.responses.error import ErrorDetail, StandardErrorResponse
from shared.constants.validation_messages import (
    get_http_code_error_message,
    get_main_validation_message,
    translate_validation_message,
)
from shared.exceptions.application import (
    CommandValidationError,
    ExternalServiceError,
    IdempotencyKeyInUseError,
    IdempotencyKeyReusedError,
    IdentityProviderUnavailableError,
    InvalidProviderTokenError,
    JWTValidationError,
    ProviderNotConfiguredError,
    QueryValidationError,
    RepositoryError,
    ServiceTemporarilyUnavailableError,
    TooManyAttemptsError,
)
from shared.exceptions.base import (
    BusinessRuleError,
    LunanceException,
    NotFoundError,
    UnauthorizedError,
)
from shared.exceptions.base import (
    ValidationError as LunanceValidationError,
)
from shared.exceptions.domain import (
    AccountCurrencyMismatchError,
    AccountHasBalanceError,
    AccountHasTransactionsError,
    AccountInactiveError,
    AccountNotFoundError,
    AIInvalidResponseError,
    AIProcessingError,
    AIServiceError,
    BriefGenerationDisabledError,
    BriefGenerationInProgressError,
    BriefGenerationLimitError,
    BriefGenerationRunNotFoundError,
    CategoryNotFoundError,
    CreditCardSettingsNotFoundError,
    CurrencyMismatchError,
    EmailAlreadyExistsError,
    EmailNotVerifiedError,
    FixedTermCapNotAllowedError,
    FixedTermDepositNotAllowedError,
    FixedTermWithdrawalNotAllowedError,
    InstallmentChargeAlreadyPaidError,
    InstallmentChargeNotFoundError,
    InstallmentTransactionModificationError,
    InstrumentNotFoundError,
    InsufficientFundsError,
    InsufficientSharesError,
    InvalidAccountSettingsError,
    InvalidBalanceUpdateError,
    InvalidBillingCycleDayError,
    InvalidCredentialsError,
    InvalidCreditLimitError,
    InvalidCurrencyError,
    InvalidCurrentPasswordError,
    InvalidEmailError,
    InvalidEmailTokenError,
    InvalidFixedTermConfigError,
    InvalidImageError,
    InvalidInvestmentRateError,
    InvalidMinimumPaymentError,
    InvalidOverflowTargetError,
    InvalidPaymentDueDayError,
    InvalidPenaltyPercentageError,
    InvalidPositionCapError,
    InvalidSecurityTradeError,
    InvalidTransactionAmountError,
    InvalidTransactionTypeError,
    InvestmentPositionLockedError,
    InvestmentPositionNotActiveError,
    InvestmentPositionNotFoundError,
    InvestmentPositionNotMaturedError,
    LastLoginMethodError,
    MarketBriefNotFoundError,
    NegativeAmountError,
    PasswordNotSetError,
    PositionAccountTypeNotAllowedError,
    PositionCapExceededError,
    ProviderAccountConflictError,
    ProviderAlreadyLinkedError,
    ProviderLinkRequiredError,
    RecentLoginRequiredError,
    SameAccountTransferError,
    SecurityAccountTypeNotAllowedError,
    SecurityCurrencyMismatchError,
    SecurityHoldingNotFoundError,
    SecurityTradeNotFoundError,
    SecurityTradeTransactionLockedError,
    SessionExpiredError,
    SessionNotFoundError,
    SubscriptionNotFoundError,
    TransactionNotActivityError,
    TransactionNotFoundError,
    TransferAccountTypeNotAllowedError,
    TransferCurrencyMismatchError,
    TransferNotAllowedError,
    UserInactiveError,
    UsernameAlreadyExistsError,
    UserNotFoundError,
)
from shared.i18n.messages import get_error_message
from shared.utils.language import get_user_language

logger = logging.getLogger(__name__)

# Definición del diccionario de mapeo
EXCEPTION_MAP: dict[type[Exception], tuple[str, int]] = {
    # --- Autenticación y Autorización (401) ---
    InvalidCredentialsError: ("AUTH_INVALID_CREDENTIALS", 401),
    SessionExpiredError: ("AUTH_SESSION_EXPIRED", 401),
    UnauthorizedError: ("AUTH_INVALID_CREDENTIALS", 401),
    UserInactiveError: ("AUTH_USER_INACTIVE", 401),
    JWTValidationError: ("JWT_VALIDATION_ERROR", 401),
    # Contraseña correcta de un registro sin confirmar: falta abrir el enlace del correo.
    EmailNotVerifiedError: ("AUTH_EMAIL_NOT_VERIFIED", 403),
    # --- Bloqueo por intentos fallidos (429) y protección no disponible (503) ---
    TooManyAttemptsError: ("AUTH_TOO_MANY_ATTEMPTS", 429),
    ServiceTemporarilyUnavailableError: ("SERVICE_UNAVAILABLE", 503),
    # --- Google y Apple ---
    InvalidProviderTokenError: ("AUTH_INVALID_PROVIDER_TOKEN", 401),
    ProviderNotConfiguredError: ("AUTH_PROVIDER_NOT_CONFIGURED", 503),
    IdentityProviderUnavailableError: ("AUTH_PROVIDER_UNAVAILABLE", 503),
    ProviderLinkRequiredError: ("AUTH_PROVIDER_LINK_REQUIRED", 409),
    ProviderAccountConflictError: ("AUTH_PROVIDER_CONFLICT", 409),
    ProviderAlreadyLinkedError: ("AUTH_PROVIDER_IN_USE", 409),
    LastLoginMethodError: ("AUTH_LAST_LOGIN_METHOD", 409),
    PasswordNotSetError: ("AUTH_PASSWORD_NOT_SET", 409),
    RecentLoginRequiredError: ("AUTH_REAUTH_REQUIRED", 403),
    # --- Recursos No Encontrados (404) ---
    UserNotFoundError: ("NOT_FOUND_USER", 404),
    SessionNotFoundError: ("NOT_FOUND_SESSION", 404),
    AccountNotFoundError: ("NOT_FOUND_ACCOUNT", 404),
    TransactionNotFoundError: ("NOT_FOUND_TRANSACTION", 404),
    CategoryNotFoundError: ("NOT_FOUND_CATEGORY", 404),
    SubscriptionNotFoundError: ("NOT_FOUND_SUBSCRIPTION", 404),
    InstallmentChargeNotFoundError: ("NOT_FOUND", 404),
    CreditCardSettingsNotFoundError: ("CREDIT_CARD_SETTINGS_NOT_FOUND", 404),
    TransactionNotActivityError: ("NOT_FOUND_ACTIVITY", 404),
    InvestmentPositionNotFoundError: ("NOT_FOUND_INVESTMENT_POSITION", 404),
    InstrumentNotFoundError: ("NOT_FOUND_INSTRUMENT", 404),
    SecurityTradeNotFoundError: ("NOT_FOUND_SECURITY_TRADE", 404),
    SecurityHoldingNotFoundError: ("NOT_FOUND_SECURITY_HOLDING", 404),
    MarketBriefNotFoundError: ("NOT_FOUND_MARKET_BRIEF", 404),
    BriefGenerationRunNotFoundError: ("NOT_FOUND_BRIEF_GENERATION_RUN", 404),
    BriefGenerationDisabledError: ("BRIEF_GENERATION_DISABLED", 409),
    BriefGenerationInProgressError: ("BRIEF_GENERATION_IN_PROGRESS", 409),
    BriefGenerationLimitError: ("BRIEF_GENERATION_LIMIT_REACHED", 429),
    # Fallback para cualquier NotFoundError sin entrada específica
    # (presupuestos, metas de ahorro, compras a plazos, bancos, etc.)
    NotFoundError: ("NOT_FOUND", 404),
    # --- Conflictos de Negocio (409) ---
    EmailAlreadyExistsError: ("BUSINESS_EMAIL_EXISTS", 409),
    UsernameAlreadyExistsError: ("BUSINESS_USERNAME_EXISTS", 409),
    AccountHasBalanceError: ("BUSINESS_ACCOUNT_HAS_BALANCE", 409),
    AccountHasTransactionsError: ("BUSINESS_ACCOUNT_HAS_TRANSACTIONS", 409),
    InstallmentChargeAlreadyPaidError: ("INSTALLMENT_CHARGE_ALREADY_PAID", 409),
    InstallmentTransactionModificationError: ("INSTALLMENT_TRANSACTION_LOCKED", 409),
    SameAccountTransferError: ("SAME_ACCOUNT_TRANSFER", 409),
    TransferAccountTypeNotAllowedError: ("TRANSFER_ACCOUNT_TYPE_NOT_ALLOWED", 409),
    TransferNotAllowedError: ("TRANSFER_NOT_ALLOWED", 409),
    InvalidAccountSettingsError: ("INVALID_ACCOUNT_SETTINGS", 409),
    InvestmentPositionNotActiveError: ("INVESTMENT_POSITION_NOT_ACTIVE", 409),
    InvestmentPositionLockedError: ("INVESTMENT_POSITION_LOCKED", 409),
    InvestmentPositionNotMaturedError: ("INVESTMENT_POSITION_NOT_MATURED", 409),
    FixedTermDepositNotAllowedError: ("FIXED_TERM_DEPOSIT_NOT_ALLOWED", 409),
    FixedTermWithdrawalNotAllowedError: ("FIXED_TERM_WITHDRAWAL_NOT_ALLOWED", 409),
    PositionAccountTypeNotAllowedError: ("POSITION_ACCOUNT_TYPE_NOT_ALLOWED", 409),
    PositionCapExceededError: ("POSITION_CAP_EXCEEDED", 409),
    InvalidOverflowTargetError: ("INVALID_OVERFLOW_TARGET", 409),
    FixedTermCapNotAllowedError: ("FIXED_TERM_CAP_NOT_ALLOWED", 409),
    InsufficientSharesError: ("INSUFFICIENT_SHARES", 409),
    SecurityAccountTypeNotAllowedError: ("SECURITY_ACCOUNT_TYPE_NOT_ALLOWED", 409),
    SecurityCurrencyMismatchError: ("SECURITY_CURRENCY_MISMATCH", 409),
    TransferCurrencyMismatchError: ("TRANSFER_CURRENCY_MISMATCH", 409),
    AccountCurrencyMismatchError: ("ACCOUNT_CURRENCY_MISMATCH", 409),
    SecurityTradeTransactionLockedError: ("SECURITY_TRADE_TRANSACTION_LOCKED", 409),
    # La clave existe sin respuesta guardada: el cliente debe consultar el recurso.
    IdempotencyKeyInUseError: ("IDEMPOTENCY_KEY_IN_USE", 409),
    # --- Errores de Validación y Reglas de Negocio (400 / 422) ---
    InsufficientFundsError: ("INSUFFICIENT_FUNDS", 422),
    IdempotencyKeyReusedError: ("IDEMPOTENCY_KEY_REUSED", 422),
    AccountInactiveError: ("BUSINESS_RULE_VIOLATION", 400),
    InvalidTransactionAmountError: ("VALIDATION_INVALID_AMOUNT", 400),
    NegativeAmountError: ("VALIDATION_INVALID_AMOUNT", 400),
    InvalidTransactionTypeError: ("INVALID_TRANSACTION_TYPE", 400),
    InvalidCurrencyError: ("VALIDATION_INVALID_CURRENCY", 400),
    CurrencyMismatchError: ("VALIDATION_INVALID_CURRENCY", 400),
    CommandValidationError: ("VALIDATION_ERROR", 400),
    QueryValidationError: ("VALIDATION_ERROR", 400),
    LunanceValidationError: ("VALIDATION_ERROR", 400),
    BusinessRuleError: ("VALIDATION_ERROR", 400),
    # --- Errores de servicios de IA ---
    AIProcessingError: ("AI_PROCESSING_ERROR", 422),
    AIInvalidResponseError: ("AI_PROCESSING_ERROR", 422),
    AIServiceError: ("AI_SERVICE_ERROR", 503),
    InvalidImageError: ("VALIDATION_INVALID_IMAGE", 400),
    # --- Infraestructura y Servicios Externos (500 / 503) ---
    RepositoryError: ("INTERNAL_SERVER_ERROR", 500),
    ExternalServiceError: ("SERVICE_UNAVAILABLE", 503),
    InvalidInvestmentRateError: ("VALIDATION_INVALID_INVESTMENT_RATE", 400),
    InvalidPenaltyPercentageError: ("VALIDATION_INVALID_PENALTY_PERCENTAGE", 400),
    InvalidBillingCycleDayError: ("VALIDATION_INVALID_BILLING_CYCLE_DAY", 400),
    InvalidPaymentDueDayError: ("VALIDATION_INVALID_PAYMENT_DUE_DAY", 400),
    InvalidCreditLimitError: ("VALIDATION_INVALID_CREDIT_LIMIT", 400),
    InvalidMinimumPaymentError: ("VALIDATION_INVALID_MINIMUM_PAYMENT", 400),
    InvalidEmailError: ("VALIDATION_INVALID_EMAIL", 400),
    # Enlaces del correo (verificación, recuperación) y cambio de contraseña.
    InvalidEmailTokenError: ("AUTH_INVALID_TOKEN", 400),
    InvalidCurrentPasswordError: ("AUTH_INVALID_CURRENT_PASSWORD", 400),
    InvalidBalanceUpdateError: ("VALIDATION_INVALID_BALANCE_UPDATE", 400),
    InvalidFixedTermConfigError: ("VALIDATION_INVALID_FIXED_TERM_CONFIG", 400),
    InvalidPositionCapError: ("VALIDATION_INVALID_POSITION_CAP", 400),
    InvalidSecurityTradeError: ("VALIDATION_INVALID_SECURITY_TRADE", 400),
}

SENSITIVE_FIELDS = {
    "password",
    "refresh_token",
    "access_token",
    "token",
    "authorization",
    "secret",
    "api_key",
    "id_token",
    "authorization_code",
    "nonce",
    "payload",
}


def is_sensitive_loc(loc) -> bool:
    return any(str(part).lower() in SENSITIVE_FIELDS for part in loc or [])


def sanitized_validation_errors(errors: list[dict]) -> list[dict]:
    sanitized = []
    for error in errors:
        clean = dict(error)
        if is_sensitive_loc(clean.get("loc")):
            clean["input"] = "[REDACTED]"
        retunable_ctx = clean.get("ctx")
        if isinstance(retunable_ctx, dict):
            clean["ctx"] = dict(retunable_ctx)
        sanitized.append(clean)
    return sanitized


def map_exception_to_error_code(exc: Exception) -> tuple[str, int]:
    """
    Map a domain or system exception to a standardized error code and HTTP status.

    Parameters:
        exc (Exception): The exception instance to map.

    Returns:
        tuple[str, int]: A tuple containing the error code and corresponding HTTP status code.
    """

    exc_type = type(exc)

    if exc_type in EXCEPTION_MAP:
        return EXCEPTION_MAP[exc_type]

    for error_class, response in EXCEPTION_MAP.items():
        if isinstance(exc, error_class):
            return response

    return "INTERNAL_SERVER_ERROR", 500


async def lunance_exception_handler(
    request: Request, exc: LunanceException
) -> JSONResponse:
    """
    Handles custom Lunance exceptions and returns a standardized JSON error response.

    The handler maps the exception to an error code and HTTP status, logs the error, detects the user's language from the request, translates the error message, and constructs a consistent error response.
    """
    error_code, status_code = map_exception_to_error_code(exc)

    # Error logging for development and production
    if settings.ENVIRONMENT.upper() == "DEV":
        logger.error(f"LunanceException: {error_code} - {exc.message}", exc_info=exc)
    elif settings.ENVIRONMENT.upper() == "PROD":
        logger.warning(f"LunanceException: {error_code} - {exc.message}")

    # Detectar idioma del usuario
    user_language = get_user_language(request)

    # Traducir el mensaje al idioma del usuario
    translated_message = get_http_code_error_message(
        code=error_code, language=user_language
    )

    details_list = None
    if hasattr(exc, "details") and exc.details:
        details_list = []
        for detail in exc.details:
            msg = get_error_message(detail.get("type"), "unknown error")
            details_list.append(
                ErrorDetail(
                    loc=detail.get("loc"),
                    msg=msg,
                    type=detail.get("type"),
                    input=detail.get("input"),
                )
            )

    error_response = StandardErrorResponse(
        error_code=error_code, message=translated_message, details=details_list
    )

    response = JSONResponse(
        status_code=status_code, content=error_response.model_dump()
    )
    retry_after = getattr(exc, "retry_after", None)
    if retry_after:
        response.headers["Retry-After"] = str(retry_after)
    return response


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """
    Handle FastAPI/Pydantic validation errors and return a standardized, localized error response.

    Extracts validation errors, translates each message based on the user's language, and returns a JSON response with detailed error information and a main validation error message.
    """
    logger.warning(f"Validation error: {sanitized_validation_errors(exc.errors())}")

    # Detectar idioma del usuario
    user_language = get_user_language(request)

    # Convertir errores de Pydantic al formato estándar
    details = []
    for error in exc.errors():
        # Extraer información del error
        error_type = error.get("type", "validation_error")
        field_name = None

        # Obtener el nombre del campo de la ubicación
        loc = error.get("loc", [])
        if len(loc) > 1:  # ['body', 'field_name']
            field_name = loc[-1]  # Último elemento es el campo

        # Traducir el mensaje al idioma del usuario
        translated_msg = translate_validation_message(
            error_type=error_type,
            field_name=field_name,
            language=user_language,
            **error.get("ctx", {}),  # Contexto adicional para formateo
        )

        details.append(
            ErrorDetail(
                loc=error.get("loc"),
                msg=translated_msg,
                type=error_type,
                input=None
                if is_sensitive_loc(error.get("loc"))
                else error.get("input"),
            )
        )

    # Mensaje principal en el idioma del usuario
    main_message = get_main_validation_message(user_language)

    error_response = StandardErrorResponse(
        error_code="VALIDATION_ERROR", message=main_message, details=details
    )

    return JSONResponse(status_code=422, content=error_response.model_dump())


async def http_exception_handler(
    request: Request, exc: HTTPException | StarletteHTTPException
) -> JSONResponse:
    """
    Handle standard HTTP exceptions and return a standardized JSON error response.

    Maps the HTTP status code to a predefined error code, translates the error message based on the user's language, and returns a consistent error response structure with the original HTTP status code.
    """
    logger.warning(f"HTTP Exception: {exc.status_code} - {exc.detail}")

    # Mapear códigos HTTP a códigos de error
    error_code_mapping = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMIT_EXCEEDED",
        500: "INTERNAL_SERVER_ERROR",
        502: "BAD_GATEWAY",
        503: "SERVICE_UNAVAILABLE",
    }

    error_code = error_code_mapping.get(exc.status_code, "HTTP_ERROR")

    user_language = get_user_language(request)
    main_message = get_http_code_error_message(code=error_code, language=user_language)

    details = None
    if exc.status_code == 429 and exc.detail:
        details = [
            ErrorDetail(
                loc=["rate_limit"],
                msg=str(exc.detail),
                type="rate_limit_exceeded",
                input=None,
            )
        ]

    error_response = StandardErrorResponse(
        error_code=error_code, message=main_message, details=details
    )

    response = JSONResponse(
        status_code=exc.status_code, content=error_response.model_dump()
    )
    if hasattr(exc, "headers") and exc.headers:
        response.headers.update(exc.headers)
    return response


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Handles uncaught exceptions and returns a standardized internal server error response in the user's language.

    Returns:
        JSONResponse: A JSON response with HTTP status 500 and a translated error message.
    """
    logger.error(f"Unhandled exception: {type(exc).__name__} - {exc!s}", exc_info=exc)

    # Detectar idioma del usuario
    user_language = get_user_language(request)

    # Traducir el mensaje al idioma del usuario
    translated_message = get_http_code_error_message(
        code="INTERNAL_SERVER_ERROR", language=user_language
    )

    error_response = StandardErrorResponse(
        error_code="INTERNAL_SERVER_ERROR", message=translated_message, details=None
    )

    return JSONResponse(status_code=500, content=error_response.model_dump())
