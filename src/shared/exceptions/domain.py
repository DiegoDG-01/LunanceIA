from shared.exceptions.base import (
    BusinessRuleError,
    LunanceException,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)


# User Exceptions
class UserNotFoundError(NotFoundError):
    """Usuario no encontrado."""

    def __init__(self):
        super().__init__("User not found")


class InvalidCredentialsError(BusinessRuleError):
    """Credenciales inválidas."""

    def __init__(self, type):
        super().__init__(f"Invalid credentials for {type}")


class UserInactiveError(BusinessRuleError):
    """Usuario inactivo."""

    def __init__(self):
        super().__init__("El usuario está inactivo")


class SessionExpiredError(UnauthorizedError):
    """La sesión no existe, se cerró o venció: hay que volver a iniciar sesión."""

    def __init__(self, reason: str = "Session expired or revoked"):
        super().__init__(reason)


class SessionNotFoundError(NotFoundError):
    """Sesión inexistente o de otro usuario."""

    def __init__(self, session_uuid: str):
        super().__init__(f"Sesión {session_uuid} no encontrada")


class EmailNotVerifiedError(BusinessRuleError):
    """La contraseña es la de un registro pendiente: falta abrir el enlace del correo."""

    def __init__(self):
        super().__init__("El correo aún no está confirmado")


class InvalidEmailTokenError(ValidationError):
    """Enlace de verificación o de recuperación inexistente, ya usado o caducado."""

    def __init__(self):
        super().__init__("El enlace no es válido o ya caducó")


class InvalidCurrentPasswordError(BusinessRuleError):
    """La contraseña actual no coincide al cambiarla (o la cuenta no tiene contraseña)."""

    def __init__(self):
        super().__init__("La contraseña actual no es correcta")


class PasswordUnchangedError(ValidationError):
    """La contraseña nueva es igual a la actual."""

    def __init__(self):
        super().__init__(
            "La contraseña nueva debe ser distinta de la actual",
            [
                {
                    "loc": ["body", "new_password"],
                    "msg": "",
                    "type": "PASSWORD_SAME_AS_CURRENT",
                }
            ],
        )


class EmailAlreadyExistsError(ValidationError):
    """Email ya existe. El mensaje no lleva el correo: acaba en los logs."""

    def __init__(self):
        super().__init__("El email ya está registrado")


# Account Exceptions
class AccountNotFoundError(NotFoundError):
    """Cuenta no encontrada."""

    def __init__(self, account_uuid: str):
        super().__init__(f"Cuenta con ID {account_uuid} no encontrada")


class SubscriptionNotFoundError(NotFoundError):
    """Suscripción no encontrada."""

    def __init__(self, subscription_uuid: str):
        super().__init__(f"Suscripción con ID {subscription_uuid} no encontrada")


class InstallmentChargeNotFoundError(NotFoundError):
    """Cargo de compra a plazos no encontrado."""

    def __init__(self, charge_uuid: str):
        super().__init__(f"Cargo de compra a plazos con ID {charge_uuid} no encontrado")


class InstallmentChargeAlreadyPaidError(BusinessRuleError):
    """Cargo de compra a plazos ya pagado."""

    def __init__(self, charge_uuid: str):
        super().__init__(f"El cargo de compra a plazos {charge_uuid} ya fue pagado")


class AccountInactiveError(BusinessRuleError):
    """Cuenta inactiva."""

    def __init__(self, account_id: int):
        super().__init__(f"La cuenta {account_id} está inactiva")


class InsufficientFundsError(BusinessRuleError):
    """Fondos insuficientes."""

    def __init__(self, required_amount: float, available_amount: float):
        self.required_amount = required_amount
        self.available_amount = available_amount
        message = f"Fondos insuficientes en cuenta. Requerido: {required_amount}, Disponible: {available_amount}"
        super().__init__(message)


class AccountHasBalanceError(BusinessRuleError):
    """No se puede eliminar cuenta con balance."""

    def __init__(self, account_id: int, balance: float):
        message = f"No se puede eliminar la cuenta {account_id} con balance {balance}"
        super().__init__(message)


class AccountHasTransactionsError(BusinessRuleError):
    """No se puede eliminar cuenta con transacciones."""

    def __init__(self, account_id: int):
        message = f"No se puede eliminar la cuenta {account_id} porque tiene transacciones asociadas"
        super().__init__(message)


# Transaction Exceptions
class TransactionNotFoundError(NotFoundError):
    """Transacción no encontrada."""

    def __init__(self, transaction_uuid: str):
        super().__init__(f"Transacción con UUID {transaction_uuid} no encontrada")


class TransactionNotActivityError(BusinessRuleError):
    """No se encontro actividad en la cuenta."""

    def __init__(self):
        super().__init__("No se encontró actividad en la cuenta (Ingresos/Egresos)")


class InvalidTransactionAmountError(ValidationError):
    """Monto de transacción inválido."""

    def __init__(self, amount: float):
        super().__init__(f"Monto de transacción inválido: {amount}")


class InvalidTransactionTypeError(ValidationError):
    """Tipo de transacción inválido."""

    def __init__(self, transaction_type: str):
        super().__init__(f"Tipo de transacción inválido: {transaction_type}")


class InstallmentTransactionModificationError(BusinessRuleError):
    """Evita modificar movimientos que forman parte de una compra a meses."""

    def __init__(self):
        super().__init__(
            "La transacción inicial de una compra a meses no puede editarse ni eliminarse por separado"
        )


class CategoryNotFoundError(NotFoundError):
    """Categoría no encontrada."""

    def __init__(self, category_id: int):
        super().__init__(f"Categoría con ID {category_id} no encontrada")


# Money Value Object Exceptions
class InvalidCurrencyError(ValidationError):
    """Moneda inválida."""

    def __init__(self, currency: str):
        super().__init__(f"Moneda inválida: {currency}")


class CreditCardSettingsNotFoundError(NotFoundError):
    def __init__(self, credit_card_uuid: str):
        super().__init__(f"Credit Card Setting para {credit_card_uuid} no encontrada")


class InvalidAccountSettingsError(BusinessRuleError):
    def __init__(self, type_account: str):
        super().__init__(
            f"Los Settings para el tipo cuenta son invalidos ({type_account}) "
        )


class CurrencyMismatchError(ValidationError):
    """Las monedas no coinciden."""

    def __init__(self, currency1: str, currency2: str):
        super().__init__(f"Las monedas no coinciden: {currency1} vs {currency2}")


class NegativeAmountError(ValidationError):
    """Monto negativo no permitido."""

    def __init__(self, amount: float):
        super().__init__(f"Cantidad negativa no permitida: {amount}")


class AIProcessingError(LunanceException):
    """Error al procesar datos con el servicio de IA"""

    def __init__(self, message: str = "Error procesando datos con el servicio de IA"):
        super().__init__(message)


class AIInvalidResponseError(LunanceException):
    """Respuesta inválida del servicio de IA"""

    def __init__(
        self, message: str = "El servicio de IA devolvió una respuesta inválida"
    ):
        super().__init__(message)


class AIServiceError(LunanceException):
    """Error de comunicación con el servicio de IA"""

    def __init__(self, message: str = "Error comunicándose con el servicio de IA"):
        super().__init__(message)


class InvalidImageError(LunanceException):
    """Imagen inválida o no procesable"""

    def __init__(self, message: str = "La imagen proporcionada no es válida"):
        """
        Initialize the exception for invalid or unprocessable images.

        Parameters:
            message (str): Optional custom error message describing the image validation failure.
        """
        super().__init__(message)


class FinancialEngineNotAvailableError(LunanceException):
    """Raised when the Rust financial engine (fincore) is not installed."""

    def __init__(self):
        super().__init__("Financial engine module is not installed")


class UsernameAlreadyExistsError(ValidationError):
    def __init__(self):
        super().__init__("Username already exists")


class InvalidInvestmentRateError(ValidationError):
    def __init__(self, investment_rate: str):
        super().__init__(f"Investment Rate invalido: {investment_rate}")


class InvalidPenaltyPercentageError(ValidationError):
    def __init__(self, penalty_percentage: str):
        super().__init__(f"Penalty percentage invalido: {penalty_percentage}")


class InvalidBillingCycleDayError(ValidationError):
    def __init__(self, billing_type: str):
        super().__init__(f"Billing type invalido: {billing_type}")


class InvalidPaymentDueDayError(ValidationError):
    def __init__(self, billing_type: str):
        super().__init__(f"Billing type invalido: {billing_type}")


class InvalidPaymentTypeError(ValidationError):
    def __init__(self, payment_type: str):
        super().__init__(f"Payment type invalido: {payment_type}")


class InvalidCreditLimitError(ValidationError):
    def __init__(self, credit_limit: str):
        super().__init__(f"Credit limit invalido: {credit_limit}")


class InvalidMinimumPaymentError(ValidationError):
    def __init__(self, minimum_payment: str):
        super().__init__(f"Minimum payment invalido: {minimum_payment}")


class InvalidEmailError(ValidationError):
    def __init__(self, email: str):
        super().__init__(f"Email invalido: {email}")


class InvalidBalanceUpdateError(BusinessRuleError):
    def __init__(self, valance_update: str):
        super().__init__(f"Valance update invalido: {valance_update}")


class InvalidInstallmentPaymentError(BusinessRuleError):
    def __init__(self, expected: str, received: str):
        super().__init__(
            f"Invalid account type: {expected} expected, {received} received"
        )


class BankNotFoundError(NotFoundError):
    """Banco no encontrado."""

    def __init__(self, bank_id: int | str):
        super().__init__(f"Banco con ID {bank_id} no encontrado")


class InstallmentPurchaseNotFoundError(NotFoundError):
    """Compra a plazos no encontrada."""

    def __init__(self, purchase_uuid: str):
        super().__init__(f"Compra a plazos con UUID {purchase_uuid} no encontrada")


class InvalidAIProviderError(ValidationError):
    """Proveedor de IA inválido."""

    def __init__(self, provider: str):
        super().__init__(f"Proveedor de IA inválido: {provider}")


class BulkDeleteFailedError(BusinessRuleError):
    """Eliminación masiva fallida."""

    def __init__(self, entity: str):
        super().__init__(f"No se pudieron eliminar los registros de {entity}")


class BudgetNotFoundError(NotFoundError):
    """Presupuesto no encontrado."""

    def __init__(self, budget_uuid: str):
        super().__init__(f"Presupuesto con UUID {budget_uuid} no encontrado")


class BudgetLimitExceededError(BusinessRuleError):
    """El gasto superó el límite del presupuesto."""

    def __init__(self, budget_name: str, limit: float, spent: float):
        super().__init__(
            f"El presupuesto '{budget_name}' ha superado su límite de {limit:.2f}. "
            f"Gasto actual: {spent:.2f}"
        )


class SavingGoalNotFoundError(NotFoundError):
    """Goal no encontrado."""

    def __init__(self, goal_uuid: str):
        super().__init__(f"Goal con UUID {goal_uuid} no encontrado")


class SameAccountTransferError(BusinessRuleError):
    """No se puede transferir a la misma cuenta."""

    def __init__(self):
        super().__init__("La cuenta origen y destino no pueden ser la misma")


class TransferNotAllowedError(BusinessRuleError):
    """Transferencia no permitida por regla de negocio."""

    def __init__(self, reason: str):
        super().__init__(f"Transferencia no permitida: {reason}")


class TransferAccountTypeNotAllowedError(BusinessRuleError):
    """Tipo de cuenta no permitida para transferencia."""

    def __init__(self, account_type: str):
        super().__init__(
            f"Tipo de cuenta no permitida para transferencia: {account_type}"
        )


class InvalidIncomeDateRangeError(ValidationError):
    """Rango de fechas de ingreso recurrente inválido."""

    def __init__(self, start_date: str, end_date: str):
        super().__init__(
            f"La fecha de fin ({end_date}) no puede ser anterior a la de inicio ({start_date})"
        )


class RecurringIncomeNotFoundError(NotFoundError):
    """Ingreso recurrente no encontrado."""

    def __init__(self, income_uuid: str):
        super().__init__(f"Ingreso recurrente con ID {income_uuid} no encontrado")


class IncomeDepositNotFoundError(NotFoundError):
    """Depósito de ingreso recurrente no encontrado."""

    def __init__(self, deposit_uuid: str):
        super().__init__(f"Depósito con ID {deposit_uuid} no encontrado")


class InvalidSubscriptionDateRangeError(ValidationError):
    """Rango de fechas de suscripción inválido."""

    def __init__(self, start_date: str, end_date: str):
        super().__init__(
            f"La fecha de fin ({end_date}) no puede ser anterior a la de inicio ({start_date})"
        )


# Investment Position Exceptions
class InstrumentNotFoundError(NotFoundError):
    """Valor (acción, ETF o FIBRA) no encontrado en el catálogo."""

    def __init__(self, instrument_uuid: str):
        super().__init__(f"Valor con ID {instrument_uuid} no encontrado")


class SecurityTradeNotFoundError(NotFoundError):
    """Operación (compra, venta, dividendo o split) no encontrada."""

    def __init__(self, trade_uuid: str):
        super().__init__(f"Operación con ID {trade_uuid} no encontrada")


class SecurityHoldingNotFoundError(NotFoundError):
    """Tenencia de un valor no encontrada."""

    def __init__(self, holding_uuid: str):
        super().__init__(f"Tenencia con ID {holding_uuid} no encontrada")


class InvalidSecurityTradeError(ValidationError):
    """Los datos de la operación no son válidos para su tipo."""

    def __init__(self, reason: str):
        super().__init__(f"Operación no válida: {reason}")


class InsufficientSharesError(BusinessRuleError):
    """Una venta o un split dejaría la tenencia con menos títulos de los que hay."""

    def __init__(self, symbol: str, on: str, available: str, requested: str):
        super().__init__(
            f"No hay suficientes títulos de {symbol} el {on}: hay {available} y se "
            f"necesitan {requested}"
        )


class SecurityAccountTypeNotAllowedError(BusinessRuleError):
    """El tipo de cuenta no admite acciones."""

    def __init__(self, account_type: str):
        super().__init__(f"Las cuentas de tipo {account_type} no admiten acciones")


class TransferCurrencyMismatchError(BusinessRuleError):
    """Las dos cuentas de una transferencia no están en la misma moneda."""

    def __init__(self, source_currency: str, destination_currency: str):
        super().__init__(
            f"La cuenta de origen es en {source_currency} y la de destino en "
            f"{destination_currency}: solo se transfiere entre cuentas de la misma moneda"
        )


class AccountCurrencyMismatchError(BusinessRuleError):
    """El monto o el destino no están en la moneda de la cuenta."""

    def __init__(self, account_currency: str, other_currency: str):
        super().__init__(
            f"La cuenta es en {account_currency} y se pidió {other_currency}: "
            "el dinero se queda en la moneda de su cuenta"
        )


class SecurityCurrencyMismatchError(BusinessRuleError):
    """La moneda de la cuenta no es la del valor."""

    def __init__(self, account_currency: str, instrument_currency: str):
        super().__init__(
            f"El valor cotiza en {instrument_currency} y la cuenta es en "
            f"{account_currency}: usa una cuenta en {instrument_currency}"
        )


class SecurityTradeTransactionLockedError(BusinessRuleError):
    """La transacción pertenece a una operación de acciones: se edita desde ahí."""

    def __init__(self):
        super().__init__(
            "Esta transacción es de una operación de acciones; edítala o bórrala desde "
            "/securities/trades"
        )


class InvestmentPositionNotFoundError(NotFoundError):
    """Apartado de inversión no encontrado."""

    def __init__(self, position_uuid: str):
        super().__init__(f"Apartado de inversión con ID {position_uuid} no encontrado")


class InvestmentPositionNotActiveError(BusinessRuleError):
    """Apartado de inversión no activo."""

    def __init__(self, position_uuid: str, status: str):
        super().__init__(
            f"El apartado {position_uuid} no admite esta operación (estado: {status})"
        )


class InvestmentPositionLockedError(BusinessRuleError):
    """Apartado de inversión bloqueado por periodo de permanencia."""

    def __init__(self, position_uuid: str, lock_period_end_date: str):
        super().__init__(
            f"El apartado {position_uuid} está bloqueado hasta {lock_period_end_date}"
        )


class FixedTermDepositNotAllowedError(BusinessRuleError):
    """Depósito no permitido en apartado a plazo fijo."""

    def __init__(self, position_uuid: str):
        super().__init__(
            f"El apartado {position_uuid} es a plazo fijo y no admite depósitos después de creado"
        )


class FixedTermWithdrawalNotAllowedError(BusinessRuleError):
    """Retiro parcial no permitido en apartado a plazo fijo."""

    def __init__(self, position_uuid: str):
        super().__init__(
            f"El apartado {position_uuid} es a plazo fijo y no admite retiros parciales; debe liquidarse por completo"
        )


class InvalidFixedTermConfigError(ValidationError):
    """Configuración de plazo fijo inválida."""

    def __init__(self):
        super().__init__(
            "Un apartado a plazo fijo requiere 'term_days' o 'maturity_date'"
        )


class InvestmentPositionNotMaturedError(BusinessRuleError):
    """Apartado de inversión aún no vencido."""

    def __init__(self, position_uuid: str, maturity_date: str):
        super().__init__(
            f"El apartado {position_uuid} aún no vence (vencimiento: {maturity_date})"
        )


class PositionAccountTypeNotAllowedError(BusinessRuleError):
    """Tipo de cuenta no admite apartados de inversión."""

    def __init__(self, account_type: str):
        super().__init__(
            f"Las cuentas de tipo {account_type} no admiten apartados de inversión"
        )


class InvalidPositionCapError(ValidationError):
    """Configuración de tope y desbordamiento inválida."""

    def __init__(self, reason: str):
        super().__init__(f"Configuración de tope inválida: {reason}")


class PositionCapExceededError(BusinessRuleError):
    """El monto inicial del apartado supera su propio tope."""

    def __init__(self, amount: str, max_balance: str):
        super().__init__(
            f"El monto {amount} supera el tope {max_balance} del apartado; "
            f"crea el apartado dentro del tope y deposita el resto después"
        )


class InvalidOverflowTargetError(BusinessRuleError):
    """Destino de desbordamiento inválido."""

    def __init__(self, reason: str):
        super().__init__(f"Destino de desbordamiento inválido: {reason}")


class FixedTermCapNotAllowedError(BusinessRuleError):
    """Tope y desbordamiento no aplican a apartados a plazo fijo."""

    def __init__(self):
        super().__init__(
            "Un apartado a plazo fijo no admite tope ni desbordamiento: "
            "su monto queda fijo hasta el vencimiento"
        )


class ProviderLinkRequiredError(BusinessRuleError):
    """Hay una cuenta con el correo del proveedor, pero ese buzón no prueba que sea del mismo
    dueño: hay que entrar con el método de siempre y vincular el proveedor desde ajustes."""

    def __init__(self, provider: str, login_methods: list[str]):
        self.provider = provider
        self.login_methods = login_methods
        super().__init__(
            f"Ya existe una cuenta con ese correo; inicia sesión con "
            f"{', '.join(login_methods) or 'tu método actual'} y vincula {provider} "
            "desde ajustes",
            details=[
                {
                    "loc": ["account", "login_methods"],
                    "type": "LOGIN_METHODS",
                    "input": login_methods,
                }
            ],
        )


class ProviderAccountConflictError(BusinessRuleError):
    """La cuenta de Lunance ya tiene vinculada otra cuenta de ese proveedor."""

    def __init__(self, provider: str):
        self.provider = provider
        super().__init__(f"La cuenta ya está vinculada a otra cuenta de {provider}")


class ProviderAlreadyLinkedError(BusinessRuleError):
    """Esa cuenta de Google/Apple ya está vinculada a otra cuenta de Lunance."""

    def __init__(self, provider: str):
        self.provider = provider
        super().__init__(f"Esa cuenta de {provider} ya está vinculada a otro usuario")


class LastLoginMethodError(BusinessRuleError):
    """Desvincular dejaría la cuenta sin ninguna forma de entrar."""

    def __init__(self):
        super().__init__("No puedes quitar el único método de acceso de tu cuenta")


class RecentLoginRequiredError(BusinessRuleError):
    """Vincular Google o Apple pide confirmar que quien tiene la sesión es el dueño: la
    contraseña actual o, en cuentas sin contraseña, un inicio de sesión reciente."""

    def __init__(self):
        super().__init__("Confirma tu identidad para vincular la cuenta")


class PasswordNotSetError(BusinessRuleError):
    """La cuenta (creada con Google o Apple) no tiene contraseña que cambiar: se crea una
    con "Olvidé mi contraseña", que además prueba que el correo es suyo."""

    def __init__(self):
        super().__init__("La cuenta no tiene contraseña")


class MarketBriefNotFoundError(NotFoundError):
    """Brief de mercado no encontrado."""

    def __init__(self, brief_id: str | None = None):
        if brief_id is None:
            super().__init__("No hay briefs de mercado guardados")
        else:
            super().__init__(f"Brief con ID {brief_id} no encontrado")


class BriefGenerationDisabledError(BusinessRuleError):
    """La generación de briefs con IA está apagada en este servidor."""

    def __init__(self):
        super().__init__("La generación de briefs no está configurada en este servidor")


class BriefGenerationInProgressError(BusinessRuleError):
    """Ya hay una generación en curso para el usuario."""

    def __init__(self, run_uuid: str):
        self.run_uuid = run_uuid
        super().__init__(
            f"Ya hay una generación en curso ({run_uuid})",
            [
                {
                    "loc": ["run_uuid"],
                    "type": "BRIEF_GENERATION_IN_PROGRESS",
                    "input": run_uuid,
                }
            ],
        )


class BriefGenerationLimitError(BusinessRuleError):
    """Se alcanzó el límite diario de generaciones a mano."""

    def __init__(self, limit: int, retry_after: int):
        self.retry_after = max(1, int(retry_after))
        super().__init__(f"Límite diario de {limit} generaciones alcanzado")


class BriefGenerationRunNotFoundError(NotFoundError):
    def __init__(self, run_uuid: str):
        super().__init__(f"Corrida de generación {run_uuid} no encontrada")
