from enum import Enum


class Currency(str, Enum):
    """Monedas con las que se puede tener una cuenta o un apartado."""

    MXN = "MXN"
    USD = "USD"
    EUR = "EUR"


class InterestType(str, Enum):
    SIMPLE = "SIMPLE"
    COMPOUND = "COMPOUND"


class TransactionType(str, Enum):
    INCOME = "INCOME"
    EXPENSE = "EXPENSE"
    TRANSFER = "TRANSFER"


class AccountType(str, Enum):
    CHECKING = "CHECKING"
    SAVINGS = "SAVINGS"
    CREDIT_CARD = "CREDIT_CARD"
    DEBIT_CARD = "DEBIT_CARD"
    INVESTMENT = "INVESTMENT"
    CASH = "CASH"


class Frequency(str, Enum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    BIWEEKLY = "BIWEEKLY"
    MONTHLY = "MONTHLY"
    BIMONTHLY = "BIMONTHLY"
    QUARTERLY = "QUARTERLY"
    SEMI_ANNUAL = "SEMI_ANNUAL"
    ANNUAL = "ANNUAL"


class TransactionStatus(str, Enum):
    PENDIENTE = "pendiente"
    PAGADO = "pagado"
    FALLIDO = "fallido"
    CANCELADO = "cancelado"


class BudgetPeriod(str, Enum):
    SEMANAL = "semanal"
    QUINCENAL = "quincenal"
    MENSUAL = "mensual"
    TRIMESTRAL = "trimestral"
    ANUAL = "anual"


class ReminderType(str, Enum):
    PAGO = "pago"
    COBRO = "cobro"
    REVISION = "revision"
    OTRO = "otro"


class NotificationType(str, Enum):
    SMS = "sms"
    EMAIL = "email"
    PUSH = "push"


class CategoryName(str, Enum):
    COMIDA = "Comida"
    TRANSPORTE = "Transporte"
    SUELDO = "Sueldo"
    INVERSIONES = "Inversiones"
    VIAJES = "Viajes"
    VIVIENDA = "Vivienda"
    SERVICIOS = "Servicios"
    SALUD = "Salud"
    ENTRETENIMIENTO = "Entretenimiento"
    COMPRAS = "Compras"
    EDUCACION = "Educación"
    SUSCRIPCIONES = "Suscripciones"
    REGALOS = "Regalos"
    IMPUESTOS = "Impuestos"
    OTROS_GASTOS = "Otros Gastos"
    VENTAS = "Ventas"
    PREMIOS = "Premios"
    OTROS_INGRESOS = "Otros Ingresos"


class InstallmentType(str, Enum):
    NO_INTEREST = "NO_INTEREST"
    WITH_INTEREST = "WITH_INTEREST"


class PositionType(str, Enum):
    ON_DEMAND = "ON_DEMAND"
    FIXED_TERM = "FIXED_TERM"


class PositionStatus(str, Enum):
    ACTIVE = "ACTIVE"
    MATURED = "MATURED"
    LIQUIDATED = "LIQUIDATED"


class MaturityAction(str, Enum):
    AUTO_RENEW = "AUTO_RENEW"
    LIQUIDATE = "LIQUIDATE"
    HOLD = "HOLD"


class OverflowAction(str, Enum):
    """Destino del dinero que ya no cabe en un apartado con tope."""

    TO_AVAILABLE = "TO_AVAILABLE"
    TO_POSITION = "TO_POSITION"


class Market(str, Enum):
    """Dónde cotiza un valor. SIC: valores extranjeros listados en México, en pesos."""

    BMV = "BMV"
    SIC = "SIC"
    US = "US"


class InstrumentType(str, Enum):
    STOCK = "STOCK"
    ETF = "ETF"
    FIBRA = "FIBRA"
    OTHER = "OTHER"


class ProviderSymbolStatus(str, Enum):
    """Si un proveedor tiene el valor. UNSUPPORTED: no lo conoce o su plan no lo cubre."""

    ACTIVE = "ACTIVE"
    UNSUPPORTED = "UNSUPPORTED"


class TradeType(str, Enum):
    """Operaciones sobre un valor. DIVIDEND entra al disponible; SPLIT no mueve dinero."""

    BUY = "BUY"
    SELL = "SELL"
    DIVIDEND = "DIVIDEND"
    SPLIT = "SPLIT"


class HoldingStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class APIKeyScope(str, Enum):
    TRANSACTIONS_READ = "transactions:read"
    TRANSACTIONS_WRITE = "transactions:write"
    ACCOUNTS_READ = "accounts:read"
    CATEGORIES_READ = "categories:read"
    DASHBOARD_READ = "dashboard:read"
    BUDGETS_READ = "budgets:read"
    BUDGETS_WRITE = "budgets:write"
    GOALS_READ = "goals:read"
    GOALS_WRITE = "goals:write"
    INVESTMENTS_READ = "investments:read"
    INVESTMENTS_WRITE = "investments:write"
    ACCOUNTS_WRITE = "accounts:write"
    SUBSCRIPTIONS_READ = "subscriptions:read"
    SUBSCRIPTIONS_WRITE = "subscriptions:write"
    INSTALLMENTS_READ = "installments:read"
    INSTALLMENTS_WRITE = "installments:write"
    TRANSFERS_WRITE = "transfers:write"
    BANKS_READ = "banks:read"
    INCOMES_READ = "incomes:read"
    INCOMES_WRITE = "incomes:write"
    BRIEFS_READ = "briefs:read"
    BRIEFS_WRITE = "briefs:write"


class BriefAnalysisStatus(str, Enum):
    """Resultado de analizar un brief. UNSUPPORTED_SCHEMA: el brief no sigue la estructura
    de referencia (1.1/1.2) y no se puede calcular nada; no se reintenta."""

    DONE = "DONE"
    UNSUPPORTED_SCHEMA = "UNSUPPORTED_SCHEMA"
    FAILED = "FAILED"


class BriefRunStatus(str, Enum):
    """Estado de una corrida de generación de brief.

    SKIPPED: no había nada que generar (sin tenencias). CONFIG_ERROR: el modelo o la key
    no sirven (no se reintenta hasta que se corrija la configuración)."""

    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    CONFIG_ERROR = "CONFIG_ERROR"


class BriefRunTrigger(str, Enum):
    SCHEDULED = "SCHEDULED"
    MANUAL = "MANUAL"
