import re
from uuid import UUID

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from presentation.mcp.client import get_api_key, request_api
from presentation.mcp.config import mcp_settings

transport_security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=mcp_settings.allowed_hosts,
    allowed_origins=mcp_settings.allowed_origins,
)

mcp = MCPServer(name="Lunance")


@mcp.tool()
async def list_transactions(
    ctx: Context,
    skip: int = 0,
    limit: int = 100,
    start_date: str | None = None,  # ISO: YYYY-MM-DD
    end_date: str | None = None,
    transaction_type: str | None = None,  # INCOME / EXPENSE
    category_id: int | None = None,
    account_uuid: str | None = None,
) -> str:
    """Lista las transacciones (gastos e ingresos) del usuario, con filtros
    opcionales por fecha, tipo, categoría o cuenta. Úsala para responder
    cuánto se ha gastado, movimientos recientes, etc.

    Cada movimiento trae 'currency' (la de su cuenta): no sumes montos de monedas
    distintas. Si viene de una operación de acciones (compra, venta, dividendo),
    trae 'security_trade_uuid' y 'security_holding_uuid'; edítala o bórrala con
    las tools de acciones, no como movimiento."""
    params = {
        k: v
        for k, v in {
            "skip": skip,
            "limit": limit,
            "start_date": start_date,
            "end_date": end_date,
            "transaction_type": transaction_type,
            "category_id": category_id,
            "account_uuid": account_uuid,
        }.items()
        if v is not None
    }
    return await request_api("GET", "/transaction", get_api_key(ctx), params=params)


@mcp.tool()
async def get_transaction(ctx: Context, transaction_uuid: str) -> str:
    """Obtiene el detalle de una transacción específica por su UUID."""
    try:
        UUID(transaction_uuid)
    except ValueError:
        return "El 'transaction_uuid' no tiene un formato válido."
    return await request_api(
        "GET", f"/transaction/{transaction_uuid}/", get_api_key(ctx)
    )


@mcp.tool()
async def create_transaction(
    ctx: Context,
    account_uuid: str,
    transaction_type: str,  # INCOME / EXPENSE
    amount: float,
    category_id: int | None = None,
    description: str | None = None,
    notes: str | None = None,
    transaction_date: str | None = None,  # ISO: YYYY-MM-DD
) -> str:
    """Registra una nueva transacción (gasto o ingreso) en una cuenta del usuario.
    'transaction_type' debe ser 'INCOME' o 'EXPENSE' y 'amount' debe ser positivo.
    'account_uuid' identifica la cuenta; usa list_accounts si no lo conoces.
    'amount' va en la moneda de la cuenta (un gasto de 50 en una cuenta USD son
    50 dólares)."""
    body = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "transaction_type": transaction_type,
            "amount": amount,
            "category_id": category_id,
            "description": description,
            "notes": notes,
            "transaction_date": transaction_date,
        }.items()
        if v is not None
    }
    return await request_api("POST", "/transaction", get_api_key(ctx), json=body)


@mcp.tool()
async def get_dashboard(ctx: Context) -> str:
    """Resumen del mes: gastos, ingresos, compras, categoría y cuenta principales,
    gastos de los últimos 7 días y el patrimonio ('net_worth', en pesos).

    Los campos de arriba son SOLO de cuentas en MXN. Cada moneda (MXN, USD, EUR)
    viene aparte en 'by_currency'. Nunca sumes montos de monedas distintas;
    preséntalos por separado."""
    return await request_api("GET", "/dashboard", get_api_key(ctx))


@mcp.tool()
async def get_monthly_summary(ctx: Context) -> str:
    """Resumen del mes por fecha del movimiento, con el presupuesto mensual:
    gastado, categorías y 'monthly_budget' (límite, gastado y restante, sumando
    los presupuestos activos llevados a un mes). Úsala para responder cómo va el
    usuario contra su presupuesto este mes.

    Igual que get_dashboard: los campos de arriba son solo MXN y cada moneda
    viene en 'by_currency' con su propio presupuesto. No sumes monedas."""
    return await request_api("GET", "/dashboard/mobile", get_api_key(ctx))


@mcp.tool()
async def list_categories(ctx: Context, only_active: bool = True) -> str:
    """Lista las categorías disponibles para clasificar transacciones."""
    return await request_api(
        "GET", "/category", get_api_key(ctx), params={"only_active": only_active}
    )


@mcp.tool()
async def list_accounts(
    ctx: Context, only_active: bool = False, limit: int = 50, offset: int = 0
) -> str:
    """Lista las cuentas del usuario (bancos, efectivo, etc.) con su saldo y su
    moneda ('currency': MXN, USD o EUR). 'only_active' deja fuera las cuentas
    desactivadas."""
    return await request_api(
        "GET",
        "/account",
        get_api_key(ctx),
        params={"only_active": only_active, "limit": limit, "offset": offset},
    )


@mcp.tool()
async def list_budgets(
    ctx: Context,
    active_only: bool = False,
    category_id: int | None = None,
) -> str:
    """Lista los presupuestos del usuario, con filtros opcionales por estado
    (solo activos) o categoría. Úsala para responder cuánto tiene presupuestado
    o si tiene un presupuesto para cierta categoría."""
    params = {
        k: v
        for k, v in {"active_only": active_only, "category_id": category_id}.items()
        if v is not None
    }
    return await request_api("GET", "/budgets", get_api_key(ctx), params=params)


@mcp.tool()
async def get_budget(ctx: Context, budget_uuid: str) -> str:
    """Obtiene el detalle de un presupuesto específico por su UUID."""
    try:
        UUID(budget_uuid)
    except ValueError:
        return "El 'budget_uuid' no tiene un formato válido."
    return await request_api("GET", f"/budgets/{budget_uuid}/", get_api_key(ctx))


@mcp.tool()
async def get_budget_progress(ctx: Context, budget_uuid: str) -> str:
    """Obtiene el progreso de un presupuesto en el periodo actual: cuánto se ha
    gastado, cuánto resta, si se disparó la alerta y si se superó el límite."""
    try:
        UUID(budget_uuid)
    except ValueError:
        return "El 'budget_uuid' no tiene un formato válido."
    return await request_api(
        "GET", f"/budgets/{budget_uuid}/progress/", get_api_key(ctx)
    )


@mcp.tool()
async def create_budget(
    ctx: Context,
    name: str,
    limit_amount: float,
    period: str,  # semanal / quincenal / mensual / trimestral / anual
    start_date: str,  # ISO: YYYY-MM-DD
    category_id: int | None = None,
    end_date: str | None = None,  # ISO: YYYY-MM-DD
    alert_percentage: int = 80,
    currency: str = "MXN",  # MXN / USD / EUR
) -> str:
    """Crea un nuevo presupuesto. 'period' debe ser uno de: semanal, quincenal,
    mensual, trimestral, anual. 'limit_amount' es el monto límite (positivo), en
    'currency' (MXN, USD o EUR): solo cuenta gastos de cuentas en esa moneda.
    'category_id' es opcional; si se omite el presupuesto aplica a todas las
    categorías. Confirma el resumen con el usuario antes de crear."""
    body = {
        k: v
        for k, v in {
            "name": name,
            "limit_amount": limit_amount,
            "period": period,
            "start_date": start_date,
            "category_id": category_id,
            "end_date": end_date,
            "alert_percentage": alert_percentage,
            "currency": currency,
        }.items()
        if v is not None
    }
    return await request_api("POST", "/budgets", get_api_key(ctx), json=body)


@mcp.tool()
async def list_goals(ctx: Context, active_only: bool = False) -> str:
    """Lista las metas de ahorro del usuario. Úsala para responder qué metas
    tiene, cuánto lleva ahorrado o cuánto le falta."""
    return await request_api(
        "GET", "/goals", get_api_key(ctx), params={"active_only": active_only}
    )


@mcp.tool()
async def get_goal(ctx: Context, goal_uuid: str) -> str:
    """Obtiene el detalle de una meta de ahorro específica por su UUID."""
    try:
        UUID(goal_uuid)
    except ValueError:
        return "El 'goal_uuid' no tiene un formato válido."
    return await request_api("GET", f"/goals/{goal_uuid}/", get_api_key(ctx))


@mcp.tool()
async def create_goal(
    ctx: Context,
    account_uuid: str,
    name: str,
    target_amount: float,
    target_date: str | None = None,  # ISO: YYYY-MM-DD
    description: str | None = None,
) -> str:
    """Crea una nueva meta de ahorro asociada a una cuenta. 'account_uuid'
    identifica la cuenta (usa list_accounts si no lo conoces) y 'target_amount'
    es el monto objetivo (positivo). Confirma el resumen con el usuario antes de crear."""
    body = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "name": name,
            "target_amount": target_amount,
            "target_date": target_date,
            "description": description,
        }.items()
        if v is not None
    }
    return await request_api("POST", "/goals", get_api_key(ctx), json=body)


@mcp.tool()
async def get_investment_yields(
    ctx: Context,
    account_uuid: str,
    limit: int = 365,
    offset: int = 0,
) -> str:
    """Lista los rendimientos históricos (yields) de una cuenta de inversión.
    'account_uuid' identifica la cuenta de inversión."""
    try:
        UUID(account_uuid)
    except ValueError:
        return "account_uuid invalid format"

    return await request_api(
        "GET",
        f"/investments/{account_uuid}/yields/",
        get_api_key(ctx),
        params={"limit": limit, "offset": offset},
    )


@mcp.tool()
async def get_investment_projections(
    ctx: Context,
    account_uuid: str,
    days: int | None = None,
) -> str:
    """Obtiene la proyección de rendimiento de una cuenta de inversión: balance
    actual, tasa anual, balance final proyectado y proyección diaria. 'days' son
    los días a proyectar; si se omite proyecta hasta el vencimiento (o 365 días)."""
    try:
        UUID(account_uuid)
    except ValueError:
        return "account_uuid invalid format"

    params = {"days": days} if days is not None else {}
    return await request_api(
        "GET",
        f"/investments/{account_uuid}/projections/",
        get_api_key(ctx),
        params=params,
    )


@mcp.tool()
async def get_account(ctx: Context, account_uuid: str) -> str:
    """Obtiene el detalle de una cuenta específica por su UUID (saldo, tipo, banco)."""
    try:
        UUID(account_uuid)
    except ValueError:
        return "El 'account_uuid' no tiene un formato válido."
    return await request_api("GET", f"/account/{account_uuid}", get_api_key(ctx))


@mcp.tool()
async def get_account_activity(ctx: Context, account_uuid: str) -> str:
    """Obtiene la actividad reciente (últimos movimientos) de una cuenta por su UUID."""
    try:
        UUID(account_uuid)
    except ValueError:
        return "El 'account_uuid' no tiene un formato válido."
    return await request_api(
        "GET", f"/account/{account_uuid}/activity", get_api_key(ctx)
    )


@mcp.tool()
async def list_banks(ctx: Context, only_active: bool = True) -> str:
    """Lista los bancos disponibles con su 'id'. Úsala para obtener el 'bank_id'
    que necesita create_account."""
    return await request_api(
        "GET", "/bank", get_api_key(ctx), params={"only_active": only_active}
    )


@mcp.tool()
async def create_account(
    ctx: Context,
    bank_id: int,
    name: str,
    account_type: str,  # CHECKING / SAVINGS / CREDIT_CARD / DEBIT_CARD / INVESTMENT / CASH
    initial_balance: float = 0.0,
    currency: str = "MXN",  # MXN / USD / EUR
    # Ajustes de tarjeta de crédito (solo cuando account_type == CREDIT_CARD)
    billing_cycle_day: int | None = None,  # día de facturación 1-31
    payment_due_day: int | None = None,  # día de pago 1-31
    credit_limit: float | None = None,
    minimum_payment_percentage: float | None = None,  # porcentaje 0-100
) -> str:
    """Crea una nueva cuenta del usuario. 'account_type' debe ser uno de:
    CHECKING, SAVINGS, CREDIT_CARD, DEBIT_CARD, INVESTMENT, CASH. 'bank_id' es el
    ID del banco (usa list_banks/list_accounts como referencia). 'currency' es
    MXN, USD o EUR y no se puede cambiar después.

    INVESTMENT es solo una etiqueta para organizar (plataformas de inversión);
    los rendimientos se configuran creando apartados con create_position en
    cualquier cuenta que no sea de crédito.

    Para tarjetas de crédito (account_type=CREDIT_CARD) puedes incluir los ajustes:
    'billing_cycle_day' (1-31), 'payment_due_day' (1-31), 'credit_limit' y
    'minimum_payment_percentage' (0-100) — se envían juntos y solo aplican a
    CREDIT_CARD. Confirma el resumen con el usuario antes de crear."""
    body: dict = {
        "bank_id": bank_id,
        "name": name,
        "account_type": account_type,
        "initial_balance": initial_balance,
        "currency": currency,
    }

    credit_card_settings = {
        k: v
        for k, v in {
            "billing_cycle_day": billing_cycle_day,
            "payment_due_day": payment_due_day,
            "credit_limit": credit_limit,
            "minimum_payment_percentage": minimum_payment_percentage,
        }.items()
        if v is not None
    }
    if credit_card_settings:
        body["credit_card_settings"] = credit_card_settings

    return await request_api("POST", "/account", get_api_key(ctx), json=body)


@mcp.tool()
async def list_subscriptions(
    ctx: Context,
    account_uuid: str | None = None,
    category_id: int | None = None,
    active_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> str:
    """Lista las suscripciones del usuario (Netflix, Spotify, etc.), con filtros
    opcionales por cuenta, categoría o estado. Úsala para responder qué paga
    recurrentemente o cuánto suma en suscripciones."""
    params = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "category_id": category_id,
            "active_only": active_only,
            "limit": limit,
            "offset": offset,
        }.items()
        if v is not None
    }
    return await request_api("GET", "/subscription", get_api_key(ctx), params=params)


@mcp.tool()
async def list_subscription_charges(
    ctx: Context, limit: int = 100, offset: int = 0
) -> str:
    """Lista los cargos de suscripciones del usuario con detalle de transacción,
    categoría y cuenta."""
    return await request_api(
        "GET",
        "/subscription/charges/",
        get_api_key(ctx),
        params={"limit": limit, "offset": offset},
    )


@mcp.tool()
async def get_subscription(ctx: Context, subscription_uuid: str) -> str:
    """Obtiene el detalle de una suscripción específica por su UUID."""
    try:
        UUID(subscription_uuid)
    except ValueError:
        return "El 'subscription_uuid' no tiene un formato válido."
    return await request_api(
        "GET", f"/subscription/{subscription_uuid}/", get_api_key(ctx)
    )


@mcp.tool()
async def get_subscription_last_charge(ctx: Context, subscription_uuid: str) -> str:
    """Los últimos 5 cargos de una suscripción, del más reciente al más viejo:
    cuándo y cuánto se cobró y en qué cuenta. Para los cargos de todas las
    suscripciones, usa list_subscription_charges."""
    if error := _validate_uuid(subscription_uuid, "subscription_uuid"):
        return error
    return await request_api(
        "GET", f"/subscription/{subscription_uuid}/transactions/", get_api_key(ctx)
    )


@mcp.tool()
async def create_subscription(
    ctx: Context,
    account_uuid: str,
    category_id: int,
    name: str,
    amount: float,
    frequency: str,  # DAILY / WEEKLY / BIWEEKLY / MONTHLY / BIMONTHLY / QUARTERLY / SEMI_ANNUAL / ANNUAL
    start_date: str,  # ISO: YYYY-MM-DD
    end_date: str | None = None,
    billing_day: int | None = None,  # día del mes 1-31
    description: str | None = None,
    service_url: str | None = None,
) -> str:
    """Crea una nueva suscripción recurrente. 'frequency' debe ser uno de: DAILY,
    WEEKLY, BIWEEKLY, MONTHLY, BIMONTHLY, QUARTERLY, SEMI_ANNUAL, ANNUAL. 'amount'
    es el monto por cargo (positivo). Usa list_accounts y list_categories si no
    conoces 'account_uuid' o 'category_id'. Confirma con el usuario antes de crear."""
    body = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "category_id": category_id,
            "name": name,
            "amount": amount,
            "frequency": frequency,
            "start_date": start_date,
            "end_date": end_date,
            "billing_day": billing_day,
            "description": description,
            "service_url": service_url,
        }.items()
        if v is not None
    }
    return await request_api("POST", "/subscription", get_api_key(ctx), json=body)


@mcp.tool()
async def list_installments(ctx: Context) -> str:
    """Lista las compras a plazos / meses sin intereses (MSI) del usuario, con sus
    cargos. Úsala para responder qué compras a plazos tiene y cuánto le resta."""
    return await request_api("GET", "/installments", get_api_key(ctx))


@mcp.tool()
async def create_installment(
    ctx: Context,
    account_uuid: str,
    description: str,
    total_amount: float,
    num_installments: int,  # 2 a 48
    installment_type: str,  # NO_INTEREST / WITH_INTEREST
    purchase_date: str,  # ISO: YYYY-MM-DD
    category_id: int | None = None,
    annual_interest_rate: float = 0.0,
    notes: str | None = None,
) -> str:
    """Crea una compra a plazos. 'installment_type' debe ser 'NO_INTEREST' (MSI) o
    'WITH_INTEREST'. 'num_installments' es el número de meses (2-48). Si es con
    interés, indica 'annual_interest_rate'. Usa list_accounts si no conoces
    'account_uuid'. Confirma con el usuario antes de crear."""
    body = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "category_id": category_id,
            "description": description,
            "total_amount": total_amount,
            "num_installments": num_installments,
            "installment_type": installment_type,
            "annual_interest_rate": annual_interest_rate,
            "purchase_date": purchase_date,
            "notes": notes,
        }.items()
        if v is not None
    }
    return await request_api("POST", "/installments", get_api_key(ctx), json=body)


@mcp.tool()
async def create_transfer(
    ctx: Context,
    source_account_uuid: str,
    destination_account_uuid: str,
    amount: float,
    description: str | None = None,
    notes: str | None = None,
    transfer_date: str | None = None,  # ISO: YYYY-MM-DD
) -> str:
    """Registra una transferencia de dinero entre dos cuentas del usuario. 'amount'
    es positivo. Las dos cuentas deben tener la misma moneda; entre monedas
    distintas la API responde 409 TRANSFER_CURRENCY_MISMATCH (todavía no hay
    transferencias con tipo de cambio). IMPORTANTE: mueve dinero real entre
    cuentas — muestra siempre un resumen (origen, destino, monto) y pide
    confirmación explícita antes de enviar."""
    body = {
        k: v
        for k, v in {
            "source_account_uuid": source_account_uuid,
            "destination_account_uuid": destination_account_uuid,
            "amount": amount,
            "description": description,
            "notes": notes,
            "transfer_date": transfer_date,
        }.items()
        if v is not None
    }
    return await request_api("POST", "/transfers", get_api_key(ctx), json=body)


@mcp.tool()
async def list_incomes(
    ctx: Context,
    account_uuid: str | None = None,
    category_id: int | None = None,
    active_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> str:
    """Lista los ingresos recurrentes del usuario (nómina, renta, etc.), con
    filtros opcionales por cuenta, categoría o estado. Úsala para responder
    cuánto ingresa recurrentemente o cuándo es su próximo pago."""
    params = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "category_id": category_id,
            "active_only": active_only,
            "limit": limit,
            "offset": offset,
        }.items()
        if v is not None
    }
    return await request_api("GET", "/incomes", get_api_key(ctx), params=params)


@mcp.tool()
async def get_income(ctx: Context, income_uuid: str) -> str:
    """Obtiene el detalle de un ingreso recurrente por su UUID: monto, moneda,
    frecuencia y próxima fecha de pago."""
    if error := _validate_uuid(income_uuid, "income_uuid"):
        return error
    return await request_api("GET", f"/incomes/{income_uuid}/", get_api_key(ctx))


@mcp.tool()
async def create_income(
    ctx: Context,
    account_uuid: str,
    category_id: int,
    name: str,
    amount: float,
    frequency: str,
    start_date: str,
    end_date: str | None = None,
    next_payment_date: str | None = None,
    description: str | None = None,
) -> str:
    """Crea un ingreso recurrente (nómina, renta, pensión). frequency acepta:
    DAILY, WEEKLY, BIWEEKLY, MONTHLY, BIMONTHLY, QUARTERLY, SEMI_ANNUAL,
    ANNUAL. Las fechas van en formato YYYY-MM-DD."""
    body = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "category_id": category_id,
            "name": name,
            "amount": amount,
            "frequency": frequency,
            "start_date": start_date,
            "end_date": end_date,
            "next_payment_date": next_payment_date,
            "description": description,
        }.items()
        if v is not None
    }
    return await request_api("POST", "/incomes", get_api_key(ctx), json=body)


@mcp.tool()
async def get_income_deposits(
    ctx: Context, income_uuid: str, limit: int = 100, offset: int = 0
) -> str:
    """Historial de depósitos generados por un ingreso recurrente (cuándo y
    cuánto se ha depositado)."""
    try:
        UUID(income_uuid)
    except ValueError:
        return "El 'income_uuid' no tiene un formato válido."
    return await request_api(
        "GET",
        f"/incomes/{income_uuid}/deposits/",
        get_api_key(ctx),
        params={"limit": limit, "offset": offset},
    )


def _validate_uuid(value: str, field: str) -> str | None:
    """Devuelve un mensaje de error si el uuid no es válido, None si lo es."""
    try:
        UUID(value)
        return None
    except ValueError:
        return f"El '{field}' no tiene un formato válido."


# ── Transactions ──────────────────────────────────────────────


@mcp.tool()
async def update_transaction(
    ctx: Context,
    transaction_uuid: str,
    description: str | None = None,
    notes: str | None = None,
    category_id: int | None = None,
    transaction_type: str | None = None,
    amount: float | None = None,
    transaction_date: str | None = None,
    account_uuid: str | None = None,
) -> str:
    """Actualiza una transacción existente. Solo envía los campos a cambiar.
    transaction_type acepta INCOME o EXPENSE; fechas en YYYY-MM-DD."""
    if error := _validate_uuid(transaction_uuid, "transaction_uuid"):
        return error
    body = {
        k: v
        for k, v in {
            "description": description,
            "notes": notes,
            "category_id": category_id,
            "transaction_type": transaction_type,
            "amount": amount,
            "transaction_date": transaction_date,
            "account_uuid": account_uuid,
        }.items()
        if v is not None
    }
    return await request_api(
        "PUT", f"/transaction/{transaction_uuid}/", get_api_key(ctx), json=body
    )


@mcp.tool()
async def delete_transaction(ctx: Context, transaction_uuid: str) -> str:
    """Elimina una transacción por su UUID. Esta acción es permanente y
    revierte su efecto en el balance de la cuenta. Pide confirmación explícita
    del usuario antes de ejecutar.
    """
    if error := _validate_uuid(transaction_uuid, "transaction_uuid"):
        return error
    return await request_api(
        "DELETE", f"/transaction/{transaction_uuid}/", get_api_key(ctx)
    )


# ── Accounts ──────────────────────────────────────────────────


@mcp.tool()
async def update_account(
    ctx: Context,
    account_uuid: str,
    name: str | None = None,
    bank_id: int | None = None,
    current_balance: float | None = None,
    # Ajustes de tarjeta de crédito: se mandan los cuatro juntos.
    billing_cycle_day: int | None = None,  # día de facturación 1-31
    payment_due_day: int | None = None,  # día de pago 1-31
    credit_limit: float | None = None,
    minimum_payment_percentage: float | None = None,  # porcentaje 0-100
) -> str:
    """Actualiza una cuenta (nombre, banco, balance o ajustes de tarjeta de
    crédito). Solo envía los campos a cambiar. La moneda no se puede cambiar.

    Para cambiar los ajustes de una tarjeta de crédito manda los cuatro juntos:
    'billing_cycle_day', 'payment_due_day', 'credit_limit' y
    'minimum_payment_percentage'."""
    if error := _validate_uuid(account_uuid, "account_uuid"):
        return error
    body: dict = {
        k: v
        for k, v in {
            "name": name,
            "bank_id": bank_id,
            "current_balance": current_balance,
        }.items()
        if v is not None
    }
    card = {
        "billing_cycle_day": billing_cycle_day,
        "payment_due_day": payment_due_day,
        "credit_limit": credit_limit,
        "minimum_payment_percentage": minimum_payment_percentage,
    }
    given = {k: v for k, v in card.items() if v is not None}
    if given and len(given) < len(card):
        missing = ", ".join(k for k in card if k not in given)
        return f"Para cambiar los ajustes de la tarjeta faltan: {missing}."
    if given:
        body["credit_card_settings"] = given
    return await request_api(
        "PATCH", f"/account/{account_uuid}/", get_api_key(ctx), json=body
    )


@mcp.tool()
async def set_account_status(ctx: Context, account_uuid: str, is_active: bool) -> str:
    """Activa o desactiva una cuenta."""
    if error := _validate_uuid(account_uuid, "account_uuid"):
        return error
    return await request_api(
        "PATCH",
        f"/account/{account_uuid}/status/",
        get_api_key(ctx),
        json={"is_active": is_active},
    )


@mcp.tool()
async def delete_account(ctx: Context, account_uuid: str) -> str:
    """Elimina una cuenta por su UUID. Esta acción es permanente; falla si la
    cuenta tiene balance o transacciones asociadas. Pide confirmación explícita
    del usuario antes de ejecutar.
    """
    if error := _validate_uuid(account_uuid, "account_uuid"):
        return error
    return await request_api("DELETE", f"/account/{account_uuid}/", get_api_key(ctx))


# ── Budgets ───────────────────────────────────────────────────


@mcp.tool()
async def update_budget(
    ctx: Context,
    budget_uuid: str,
    name: str | None = None,
    limit_amount: float | None = None,
    period: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    alert_percentage: int | None = None,
    category_id: int | None = None,
    currency: str | None = None,  # MXN / USD / EUR
) -> str:
    """Actualiza un presupuesto. Solo envía los campos a cambiar. period
    acepta: semanal, quincenal, mensual, trimestral, anual."""
    if error := _validate_uuid(budget_uuid, "budget_uuid"):
        return error
    body = {
        k: v
        for k, v in {
            "name": name,
            "limit_amount": limit_amount,
            "period": period,
            "start_date": start_date,
            "end_date": end_date,
            "alert_percentage": alert_percentage,
            "category_id": category_id,
            "currency": currency,
        }.items()
        if v is not None
    }
    return await request_api(
        "PATCH", f"/budgets/{budget_uuid}/", get_api_key(ctx), json=body
    )


@mcp.tool()
async def toggle_budget(ctx: Context, budget_uuid: str) -> str:
    """Pausa o reactiva un presupuesto (invierte su estado actual)."""
    if error := _validate_uuid(budget_uuid, "budget_uuid"):
        return error
    return await request_api(
        "PATCH", f"/budgets/{budget_uuid}/activate/", get_api_key(ctx)
    )


@mcp.tool()
async def delete_budget(ctx: Context, budget_uuid: str) -> str:
    """Elimina un presupuesto por su UUID. Esta acción es permanente. Pide confirmación explícita
    del usuario antes de ejecutar.
    """
    if error := _validate_uuid(budget_uuid, "budget_uuid"):
        return error
    return await request_api("DELETE", f"/budgets/{budget_uuid}/", get_api_key(ctx))


# ── Goals ─────────────────────────────────────────────────────


@mcp.tool()
async def update_goal(
    ctx: Context,
    goal_uuid: str,
    name: str | None = None,
    target_amount: float | None = None,
    target_date: str | None = None,
    description: str | None = None,
) -> str:
    """Actualiza una meta de ahorro. Solo envía los campos a cambiar."""
    if error := _validate_uuid(goal_uuid, "goal_uuid"):
        return error
    body = {
        k: v
        for k, v in {
            "name": name,
            "target_amount": target_amount,
            "target_date": target_date,
            "description": description,
        }.items()
        if v is not None
    }
    return await request_api("PUT", f"/goals/{goal_uuid}/", get_api_key(ctx), json=body)


@mcp.tool()
async def toggle_goal(ctx: Context, goal_uuid: str) -> str:
    """Pausa o reactiva una meta de ahorro (invierte su estado actual)."""
    if error := _validate_uuid(goal_uuid, "goal_uuid"):
        return error
    return await request_api("PATCH", f"/goals/{goal_uuid}/activate/", get_api_key(ctx))


@mcp.tool()
async def delete_goal(ctx: Context, goal_uuid: str) -> str:
    """Elimina una meta de ahorro por su UUID. Esta acción es permanente. Pide confirmación explícita
    del usuario antes de ejecutar.
    """
    if error := _validate_uuid(goal_uuid, "goal_uuid"):
        return error
    return await request_api("DELETE", f"/goals/{goal_uuid}/", get_api_key(ctx))


# ── Subscriptions ─────────────────────────────────────────────


@mcp.tool()
async def update_subscription(
    ctx: Context,
    subscription_uuid: str,
    account_uuid: str,
    name: str | None = None,
    amount: float | None = None,
    frequency: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    billing_day: int | None = None,
    is_active: bool | None = None,
    description: str | None = None,
    service_url: str | None = None,
    category_id: int | None = None,
) -> str:
    """Actualiza una suscripción. account_uuid es obligatorio; el resto solo
    si cambia. frequency acepta: DAILY, WEEKLY, BIWEEKLY, MONTHLY, BIMONTHLY,
    QUARTERLY, SEMI_ANNUAL, ANNUAL."""
    if error := _validate_uuid(subscription_uuid, "subscription_uuid"):
        return error
    body = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "name": name,
            "amount": amount,
            "frequency": frequency,
            "start_date": start_date,
            "end_date": end_date,
            "billing_day": billing_day,
            "is_active": is_active,
            "description": description,
            "service_url": service_url,
            "category_id": category_id,
        }.items()
        if v is not None
    }
    return await request_api(
        "PATCH", f"/subscription/{subscription_uuid}/", get_api_key(ctx), json=body
    )


@mcp.tool()
async def toggle_subscription(ctx: Context, subscription_uuid: str) -> str:
    """Pausa o reactiva una suscripción (invierte su estado actual). Una
    suscripción pausada no genera cargos automáticos."""
    if error := _validate_uuid(subscription_uuid, "subscription_uuid"):
        return error
    return await request_api(
        "PATCH", f"/subscription/{subscription_uuid}/activate/", get_api_key(ctx)
    )


@mcp.tool()
async def delete_subscription(ctx: Context, subscription_uuid: str) -> str:
    """Elimina una suscripción por su UUID. Esta acción es permanente y borra
    su historial de cargos (las transacciones ya generadas se conservan). Pide confirmación explícita
    del usuario antes de ejecutar.
    """
    if error := _validate_uuid(subscription_uuid, "subscription_uuid"):
        return error
    return await request_api(
        "DELETE", f"/subscription/{subscription_uuid}/", get_api_key(ctx)
    )


# ── Recurring incomes ─────────────────────────────────────────


@mcp.tool()
async def update_income(
    ctx: Context,
    income_uuid: str,
    account_uuid: str | None = None,
    name: str | None = None,
    amount: float | None = None,
    frequency: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    next_payment_date: str | None = None,
    is_active: bool | None = None,
    description: str | None = None,
    category_id: int | None = None,
) -> str:
    """Actualiza un ingreso recurrente. Solo envía los campos a cambiar.
    frequency acepta: DAILY, WEEKLY, BIWEEKLY, MONTHLY, BIMONTHLY, QUARTERLY,
    SEMI_ANNUAL, ANNUAL. Fechas en YYYY-MM-DD."""
    if error := _validate_uuid(income_uuid, "income_uuid"):
        return error
    body = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "name": name,
            "amount": amount,
            "frequency": frequency,
            "start_date": start_date,
            "end_date": end_date,
            "next_payment_date": next_payment_date,
            "is_active": is_active,
            "description": description,
            "category_id": category_id,
        }.items()
        if v is not None
    }
    return await request_api(
        "PATCH", f"/incomes/{income_uuid}/", get_api_key(ctx), json=body
    )


@mcp.tool()
async def toggle_income(ctx: Context, income_uuid: str) -> str:
    """Pausa o reactiva un ingreso recurrente (invierte su estado actual). Un
    ingreso pausado no genera depósitos automáticos."""
    if error := _validate_uuid(income_uuid, "income_uuid"):
        return error
    return await request_api(
        "PATCH", f"/incomes/{income_uuid}/activate/", get_api_key(ctx)
    )


@mcp.tool()
async def delete_income(ctx: Context, income_uuid: str) -> str:
    """Elimina un ingreso recurrente por su UUID. Esta acción es permanente y
    borra su historial de depósitos (las transacciones generadas se
    conservan). Pide confirmación explícita
    del usuario antes de ejecutar.
    """
    if error := _validate_uuid(income_uuid, "income_uuid"):
        return error
    return await request_api("DELETE", f"/incomes/{income_uuid}/", get_api_key(ctx))


# ── Installments ──────────────────────────────────────────────


@mcp.tool()
async def update_installment(
    ctx: Context,
    purchase_uuid: str,
    description: str | None = None,
    notes: str | None = None,
    category_id: int | None = None,
) -> str:
    """Actualiza la descripción, notas o categoría de una compra a meses."""
    if error := _validate_uuid(purchase_uuid, "purchase_uuid"):
        return error
    body = {
        k: v
        for k, v in {
            "description": description,
            "notes": notes,
            "category_id": category_id,
        }.items()
        if v is not None
    }
    return await request_api(
        "PATCH", f"/installments/{purchase_uuid}/", get_api_key(ctx), json=body
    )


@mcp.tool()
async def pay_installment_charge(
    ctx: Context, charge_uuid: str, source_account_uuid: str, payment_date: str
) -> str:
    """Paga una cuota moviendo dinero de la cuenta indicada hacia la TDC. Crea
    una transferencia enlazada entre ambas cuentas. payment_date en YYYY-MM-DD."""
    if error := _validate_uuid(charge_uuid, "charge_uuid"):
        return error
    if error := _validate_uuid(source_account_uuid, "source_account_uuid"):
        return error
    return await request_api(
        "POST",
        f"/installments/{charge_uuid}/pay/",
        get_api_key(ctx),
        json={"source_account_uuid": source_account_uuid, "payment_date": payment_date},
    )


@mcp.tool()
async def delete_installment(ctx: Context, purchase_uuid: str) -> str:
    """Elimina una compra a meses por su UUID. Esta acción es permanente. Pide confirmación explícita
    del usuario antes de ejecutar.
    """
    if error := _validate_uuid(purchase_uuid, "purchase_uuid"):
        return error
    return await request_api(
        "DELETE", f"/installments/{purchase_uuid}/", get_api_key(ctx)
    )


# ── Transfers ─────────────────────────────────────────────────


@mcp.tool()
async def delete_transfer(ctx: Context, transfer_uuid: str) -> str:
    """Elimina una transferencia por su UUID y revierte los balances de las
    cuentas involucradas. Esta acción es permanente. Pide confirmación explícita
    del usuario antes de ejecutar.
    """
    if error := _validate_uuid(transfer_uuid, "transfer_uuid"):
        return error
    return await request_api("DELETE", f"/transfers/{transfer_uuid}/", get_api_key(ctx))


# ── Investment positions (apartados) ──────────────────────────


@mcp.tool()
async def list_positions(
    ctx: Context, account_uuid: str, include_liquidated: bool = False
) -> str:
    """Lista los apartados de inversión de una cuenta con sus saldos y el
    resumen de la cuenta: saldo disponible, invertido y total. Úsala para
    responder cuánto tiene apartado/invertido el usuario y en qué."""
    if error := _validate_uuid(account_uuid, "account_uuid"):
        return error
    return await request_api(
        "GET",
        f"/positions/account/{account_uuid}/",
        get_api_key(ctx),
        params={"include_liquidated": include_liquidated},
    )


@mcp.tool()
async def get_position(ctx: Context, position_uuid: str) -> str:
    """Obtiene el detalle de un apartado de inversión por su UUID: capital,
    rendimiento acumulado, tasa, plazo y estado."""
    if error := _validate_uuid(position_uuid, "position_uuid"):
        return error
    return await request_api("GET", f"/positions/{position_uuid}/", get_api_key(ctx))


@mcp.tool()
async def create_position(
    ctx: Context,
    account_uuid: str,
    name: str,
    position_type: str,  # ON_DEMAND (a la vista) / FIXED_TERM (plazo fijo)
    amount: float,
    annual_rate: float,
    interest_type: str = "COMPOUND",  # SIMPLE / COMPOUND
    term_days: int | None = None,
    maturity_date: str | None = None,  # ISO: YYYY-MM-DD (alternativa a term_days)
    lock_period_end_date: str | None = None,  # ISO: YYYY-MM-DD
    early_withdrawal_penalty: float | None = None,  # % 0-100 sobre rendimientos
    on_maturity: str = "HOLD",  # AUTO_RENEW / LIQUIDATE / HOLD
    max_balance: float | None = None,  # tope de capital (solo ON_DEMAND)
    overflow_action: str | None = None,  # TO_AVAILABLE / TO_POSITION
    overflow_position_uuid: str | None = None,  # destino, con TO_POSITION
) -> str:
    """Crea un apartado de inversión dentro de una cuenta, moviendo 'amount'
    del saldo disponible al apartado. 'position_type' es ON_DEMAND (a la vista,
    admite depósitos/retiros) o FIXED_TERM (plazo fijo: requiere 'term_days' o
    'maturity_date' y no admite movimientos hasta vencer). 'on_maturity' define
    qué pasa al vencer un plazo: AUTO_RENEW (reinvierte), LIQUIDATE (regresa al
    disponible) o HOLD (espera decisión del usuario). El dinero apartado NO se
    puede gastar ni transferir hasta retirarlo al disponible.

    'max_balance' pone un tope al apartado (solo a la vista), como las SOFIPOs
    que solo pagan su mejor tasa hasta cierto monto. Lo que ya no cabe va a
    donde diga 'overflow_action': TO_AVAILABLE (al saldo disponible) o
    TO_POSITION con 'overflow_position_uuid' (a otro apartado, normalmente uno
    de menor tasa). El monto inicial no puede superar el tope. Para encadenar
    apartados que todavía no existen, créalos primero y usa update_position.

    IMPORTANTE: mueve dinero real — muestra un resumen y pide confirmación
    explícita antes de crear."""
    if error := _validate_uuid(account_uuid, "account_uuid"):
        return error
    body: dict = {
        k: v
        for k, v in {
            "account_uuid": account_uuid,
            "name": name,
            "position_type": position_type,
            "amount": amount,
            "annual_rate": annual_rate,
            "interest_type": interest_type,
            "term_days": term_days,
            "maturity_date": maturity_date,
            "lock_period_end_date": lock_period_end_date,
            "early_withdrawal_penalty": early_withdrawal_penalty,
            "on_maturity": on_maturity,
        }.items()
        if v is not None
    }

    cap = {
        k: v
        for k, v in {
            "max_balance": max_balance,
            "overflow_action": overflow_action,
            "overflow_position_uuid": overflow_position_uuid,
        }.items()
        if v is not None
    }
    if cap:
        body["cap"] = cap

    return await request_api("POST", "/positions", get_api_key(ctx), json=body)


@mcp.tool()
async def update_position(
    ctx: Context,
    position_uuid: str,
    name: str | None = None,
    max_balance: float | None = None,  # tope de capital
    overflow_action: str | None = None,  # TO_AVAILABLE / TO_POSITION
    overflow_position_uuid: str | None = None,  # destino, con TO_POSITION
    remove_cap: bool = False,  # quita el tope por completo
) -> str:
    """Cambia el nombre o la configuración de tope de un apartado.

    Es el único camino para encadenar apartados: el destino tiene que existir
    antes de que otro lo apunte, así que crea los dos y después conecta el
    primero con overflow_action=TO_POSITION y overflow_position_uuid.

    Ejemplo de tramos: 'Ahorro 10%' con tope 25000 desbordando a 'Excedente 5%'
    hace que los primeros 25,000 rindan 10% y el resto 5%.

    Bajar el tope por debajo del saldo actual saca el excedente en el momento,
    no espera al proceso diario. 'remove_cap' quita el tope y su destino.
    IMPORTANTE: puede mover dinero real — pide confirmación antes de ejecutar."""
    if error := _validate_uuid(position_uuid, "position_uuid"):
        return error

    body: dict = {}
    if name is not None:
        body["name"] = name

    if remove_cap:
        body["cap"] = None
    else:
        cap = {
            k: v
            for k, v in {
                "max_balance": max_balance,
                "overflow_action": overflow_action,
                "overflow_position_uuid": overflow_position_uuid,
            }.items()
            if v is not None
        }
        if cap:
            body["cap"] = cap

    return await request_api(
        "PATCH", f"/positions/{position_uuid}/", get_api_key(ctx), json=body
    )


@mcp.tool()
async def deposit_to_position(ctx: Context, position_uuid: str, amount: float) -> str:
    """Mueve dinero del saldo disponible de la cuenta hacia un apartado a la
    vista (los plazos fijos no admiten depósitos). IMPORTANTE: mueve dinero
    real — pide confirmación explícita del usuario antes de ejecutar."""
    if error := _validate_uuid(position_uuid, "position_uuid"):
        return error
    return await request_api(
        "POST",
        f"/positions/{position_uuid}/deposit/",
        get_api_key(ctx),
        json={"amount": amount},
    )


@mcp.tool()
async def withdraw_from_position(
    ctx: Context, position_uuid: str, amount: float
) -> str:
    """Regresa dinero de un apartado a la vista al saldo disponible de la
    cuenta. Es el único camino para poder gastar o transferir dinero apartado
    (los plazos fijos solo se liquidan por completo). IMPORTANTE: mueve dinero
    real — pide confirmación explícita del usuario antes de ejecutar."""
    if error := _validate_uuid(position_uuid, "position_uuid"):
        return error
    return await request_api(
        "POST",
        f"/positions/{position_uuid}/withdraw/",
        get_api_key(ctx),
        json={"amount": amount},
    )


@mcp.tool()
async def liquidate_position(ctx: Context, position_uuid: str) -> str:
    """Cierra un apartado por completo y regresa capital + rendimiento al saldo
    disponible. Liquidar un plazo fijo antes de su vencimiento aplica la
    penalización configurada sobre los rendimientos, y no se permite durante el
    periodo de permanencia. IMPORTANTE: acción permanente que mueve dinero
    real — muestra el detalle y pide confirmación explícita antes de ejecutar."""
    if error := _validate_uuid(position_uuid, "position_uuid"):
        return error
    return await request_api(
        "POST", f"/positions/{position_uuid}/liquidate/", get_api_key(ctx)
    )


@mcp.tool()
async def get_position_yields(
    ctx: Context, position_uuid: str, limit: int = 365, offset: int = 0
) -> str:
    """Lista los rendimientos diarios históricos de un apartado de inversión."""
    if error := _validate_uuid(position_uuid, "position_uuid"):
        return error
    return await request_api(
        "GET",
        f"/positions/{position_uuid}/yields/",
        get_api_key(ctx),
        params={"limit": limit, "offset": offset},
    )


@mcp.tool()
async def get_position_projections(
    ctx: Context, position_uuid: str, days: int | None = None
) -> str:
    """Proyección de rendimiento de un apartado: valor actual, tasa y balance
    proyectado día a día. 'days' son los días a proyectar; si se omite proyecta
    hasta el vencimiento (o 365 días para apartados a la vista)."""
    if error := _validate_uuid(position_uuid, "position_uuid"):
        return error
    params = {"days": days} if days is not None else {}
    return await request_api(
        "GET",
        f"/positions/{position_uuid}/projections/",
        get_api_key(ctx),
        params=params,
    )


# ── Acciones, ETFs y FIBRAs ───────────────────────────────────


def _range_params(from_date: str | None, to_date: str | None) -> dict[str, str]:
    return {
        k: v for k, v in {"from": from_date, "to": to_date}.items() if v is not None
    }


def _trade_fields(
    trade_date: str,
    quantity: float | None,
    price: float | None,
    fees: float | None,
    tax_withheld: float | None,
    gross_amount: float | None,
    split_from: int | None,
    split_to: int | None,
    notes: str | None,
) -> dict:
    fields = {
        "trade_date": trade_date,
        "quantity": quantity,
        "price": price,
        "fees": fees,
        "tax_withheld": tax_withheld,
        "gross_amount": gross_amount,
        "split_from": split_from,
        "split_to": split_to,
        "notes": notes,
    }
    return {k: v for k, v in fields.items() if v is not None}


@mcp.tool()
async def search_securities(
    ctx: Context, query: str, market: str | None = None, limit: int = 20
) -> str:
    """Busca acciones, ETFs y FIBRAs por símbolo o nombre. 'market' acepta BMV, SIC o
    US. Las FIBRAs se encuentran por símbolo (FUNO11), no por nombre. Devuelve el
    instrument_uuid que piden las operaciones."""
    params: dict = {"q": query, "limit": limit}
    if market:
        params["market"] = market
    return await request_api(
        "GET", "/securities/search", get_api_key(ctx), params=params
    )


@mcp.tool()
async def get_security_prices(
    ctx: Context,
    instrument_uuid: str,
    from_date: str | None = None,
    to_date: str | None = None,
) -> str:
    """Cierres diarios guardados de un valor (sin ajustar, en su moneda). Fechas en
    YYYY-MM-DD; por defecto, los últimos 30 días."""
    if error := _validate_uuid(instrument_uuid, "instrument_uuid"):
        return error
    return await request_api(
        "GET",
        f"/securities/instruments/{instrument_uuid}/prices",
        get_api_key(ctx),
        params=_range_params(from_date, to_date),
    )


@mcp.tool()
async def list_security_holdings(
    ctx: Context, account_uuid: str | None = None, include_closed: bool = False
) -> str:
    """Tenencias de acciones del usuario: cantidad, costo promedio, valor al último
    cierre (y en pesos), ganancia no realizada, ganancia realizada y dividendos."""
    params: dict = {"include_closed": include_closed}
    if account_uuid:
        if error := _validate_uuid(account_uuid, "account_uuid"):
            return error
        params["account_uuid"] = account_uuid
    return await request_api(
        "GET", "/securities/holdings/", get_api_key(ctx), params=params
    )


@mcp.tool()
async def get_security_holding(ctx: Context, holding_uuid: str) -> str:
    """Una tenencia con todas sus operaciones."""
    if error := _validate_uuid(holding_uuid, "holding_uuid"):
        return error
    return await request_api(
        "GET", f"/securities/holdings/{holding_uuid}", get_api_key(ctx)
    )


@mcp.tool()
async def get_security_holding_history(
    ctx: Context,
    holding_uuid: str,
    from_date: str | None = None,
    to_date: str | None = None,
) -> str:
    """Historia diaria de una tenencia: cantidad, cierre, valor, costo y ganancias de
    cada día. Fechas en YYYY-MM-DD; por defecto, los últimos 365 días."""
    if error := _validate_uuid(holding_uuid, "holding_uuid"):
        return error
    return await request_api(
        "GET",
        f"/securities/holdings/{holding_uuid}/history",
        get_api_key(ctx),
        params=_range_params(from_date, to_date),
    )


@mcp.tool()
async def list_security_trades(
    ctx: Context,
    account_uuid: str | None = None,
    instrument_uuid: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> str:
    """Compras, ventas, dividendos y splits registrados, los más recientes primero."""
    params: dict = {"limit": limit, "offset": offset}
    for field, value in (
        ("account_uuid", account_uuid),
        ("instrument_uuid", instrument_uuid),
    ):
        if value:
            if error := _validate_uuid(value, field):
                return error
            params[field] = value
    return await request_api(
        "GET", "/securities/trades/", get_api_key(ctx), params=params
    )


@mcp.tool()
async def record_security_trade(
    ctx: Context,
    account_uuid: str,
    instrument_uuid: str,
    trade_type: str,
    trade_date: str,
    quantity: float | None = None,
    price: float | None = None,
    fees: float | None = None,
    tax_withheld: float | None = None,
    gross_amount: float | None = None,
    split_from: int | None = None,
    split_to: int | None = None,
    notes: str | None = None,
) -> str:
    """Registra una operación con acciones. trade_type acepta BUY, SELL, DIVIDEND o
    SPLIT; fecha en YYYY-MM-DD. BUY/SELL usan quantity, price y fees (SELL también
    tax_withheld); DIVIDEND usa gross_amount y tax_withheld; SPLIT usa split_from y
    split_to. Compras, ventas y dividendos mueven el saldo disponible de la cuenta.
    IMPORTANTE: mueve dinero real — muestra el detalle y pide confirmación explícita
    del usuario antes de ejecutar."""
    for field, value in (
        ("account_uuid", account_uuid),
        ("instrument_uuid", instrument_uuid),
    ):
        if error := _validate_uuid(value, field):
            return error
    body = {
        "account_uuid": account_uuid,
        "instrument_uuid": instrument_uuid,
        "trade_type": trade_type,
        **_trade_fields(
            trade_date,
            quantity,
            price,
            fees,
            tax_withheld,
            gross_amount,
            split_from,
            split_to,
            notes,
        ),
    }
    return await request_api("POST", "/securities/trades/", get_api_key(ctx), json=body)


@mcp.tool()
async def update_security_trade(
    ctx: Context,
    trade_uuid: str,
    trade_date: str,
    quantity: float | None = None,
    price: float | None = None,
    fees: float | None = None,
    tax_withheld: float | None = None,
    gross_amount: float | None = None,
    split_from: int | None = None,
    split_to: int | None = None,
    notes: str | None = None,
) -> str:
    """Reemplaza los datos de una operación (manda todos los campos que aplican a su
    tipo, no solo los que cambian). El tipo, la cuenta y el valor no se cambian: para
    eso, bórrala y registra otra. Ajusta el saldo disponible por la diferencia.
    IMPORTANTE: pide confirmación explícita del usuario antes de ejecutar."""
    if error := _validate_uuid(trade_uuid, "trade_uuid"):
        return error
    body = _trade_fields(
        trade_date,
        quantity,
        price,
        fees,
        tax_withheld,
        gross_amount,
        split_from,
        split_to,
        notes,
    )
    return await request_api(
        "PUT", f"/securities/trades/{trade_uuid}", get_api_key(ctx), json=body
    )


@mcp.tool()
async def delete_security_trade(ctx: Context, trade_uuid: str) -> str:
    """Borra una operación y revierte su movimiento en el saldo disponible. No se puede
    borrar una compra si una venta posterior se quedaría sin títulos. IMPORTANTE:
    acción permanente — pide confirmación explícita del usuario antes de ejecutar."""
    if error := _validate_uuid(trade_uuid, "trade_uuid"):
        return error
    return await request_api(
        "DELETE", f"/securities/trades/{trade_uuid}", get_api_key(ctx)
    )


@mcp.tool()
async def get_portfolio(ctx: Context) -> str:
    """Patrimonio del usuario en pesos: disponible de las cuentas, saldo de tarjetas de
    crédito (negativo si hay deuda), apartados de inversión y acciones al último
    cierre. 'missing' lista lo que no se pudo sumar (sin precio o sin tipo de cambio)."""
    return await request_api("GET", "/securities/portfolio/", get_api_key(ctx))


@mcp.tool()
async def get_portfolio_history(
    ctx: Context, from_date: str | None = None, to_date: str | None = None
) -> str:
    """Lo invertido por día en pesos: apartados más acciones (no incluye el disponible
    de las cuentas). Un día con complete=false tiene datos pendientes. Fechas en
    YYYY-MM-DD; por defecto, los últimos 365 días."""
    return await request_api(
        "GET",
        "/securities/portfolio/history",
        get_api_key(ctx),
        params=_range_params(from_date, to_date),
    )


# ── Briefs de mercado ─────────────────────────────────────────

_BRIEF_ID_PATTERN = re.compile(r"^\.*[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}$")


def _validate_brief_id(value: str) -> str | None:
    """Mensaje de error si el id no es válido; evita ids con '/' o '..' en la ruta."""
    if _BRIEF_ID_PATTERN.fullmatch(value):
        return None
    return "El 'brief_id' no tiene un formato válido."


@mcp.tool()
async def get_latest_brief(ctx: Context) -> str:
    """Devuelve el brief de mercado más reciente: un resumen de noticias que generó una
    automatización del usuario, con su contenido completo en 'payload'. La estructura del
    payload la define quien lo genera (solo 'id', 'date', 'generated_at' y
    'schema_version' son fijos): lee primero sus claves y su 'schema_version' y no asumas
    campos. Para analizar, cruza los valores que menciona con las tenencias y el
    portafolio del usuario, y distingue lo confirmado de lo que es solo una expectativa si
    el brief lo indica. Es un análisis automático de noticias, no asesoría financiera."""
    return await request_api("GET", "/briefs/latest/", get_api_key(ctx))


@mcp.tool()
async def list_briefs(
    ctx: Context,
    from_date: str | None = None,
    to_date: str | None = None,
    limit: int = 10,
    offset: int = 0,
) -> str:
    """Lista los briefs de mercado guardados (más recientes primero) SIN su contenido:
    solo id, fecha, hora de generación, prioridad máxima y conteos por nivel. Úsala
    para ver qué hay o elegir cuáles leer con get_brief; para comparar días, lee solo
    2 o 3 (cada brief completo es grande). Fechas en YYYY-MM-DD."""
    params = {
        k: v
        for k, v in {
            "from_date": from_date,
            "to_date": to_date,
            "limit": limit,
            "offset": offset,
        }.items()
        if v is not None
    }
    return await request_api("GET", "/briefs/", get_api_key(ctx), params=params)


@mcp.tool()
async def get_brief(ctx: Context, brief_id: str) -> str:
    """Devuelve un brief de mercado por su id (el que muestra list_briefs, p. ej.
    N8N-BRIEF-STOCK-20261128-2224) con su contenido completo en 'payload'. Mismas
    reglas que get_latest_brief: la estructura la define quien lo generó."""
    if error := _validate_brief_id(brief_id):
        return error
    return await request_api("GET", f"/briefs/{brief_id}/", get_api_key(ctx))


@mcp.tool()
async def get_latest_brief_analysis(ctx: Context) -> str:
    """Devuelve el análisis del brief de mercado más reciente: Lunance cruza (sin IA) las
    noticias del brief con los precios guardados y las tenencias del usuario y estima la
    probabilidad de subida o baja de cada activo y del portafolio. Úsala en vez de
    calcular a mano cuando pregunten qué probabilidad hay de que suban o bajen sus
    acciones o qué del brief afecta a su portafolio. Requiere los scopes briefs:read e
    investments:read.

    Cada activo trae probability_up/probability_down (horizonte de 1 a 5 sesiones,
    acotadas entre 25 % y 75 %), confidence (alta/media/baja), news_score (N),
    technical_score (T; null sin historial de precios) y score (S = 0.6·N + 0.4·T), más
    main_reason, los indicadores técnicos y warnings. 'portfolio' da la probabilidad
    ponderada por peso, la exposición a activos con sesgo bajista y el factor macro que
    más pesa. Si brief_stale es true, avisa que el brief no es de hoy. Si status no es
    DONE, explica el motivo de 'error' en vez de inventar números. Presenta los activos en
    el orden recibido (mayor |score| primero), no des recomendaciones de comprar, vender o
    mantener ni precios objetivo, y cierra con el 'disclaimer'."""
    return await request_api("GET", "/briefs/latest/analysis/", get_api_key(ctx))


@mcp.tool()
async def get_brief_analysis(ctx: Context, brief_id: str) -> str:
    """Devuelve el análisis de un brief por su id (el que muestra list_briefs), con los
    mismos campos y reglas que get_latest_brief_analysis. Sirve para comparar con días
    anteriores."""
    if error := _validate_brief_id(brief_id):
        return error
    return await request_api("GET", f"/briefs/{brief_id}/analysis/", get_api_key(ctx))


@mcp.tool()
async def generate_brief(ctx: Context) -> str:
    """Pide a Lunance que genere ahora el brief de noticias del portafolio del usuario
    (con IA y búsqueda web, sobre sus tenencias). Úsala solo si el usuario lo pide: cada
    corrida cuesta dinero en la API del modelo y hay un límite diario. Devuelve la corrida
    en RUNNING con su 'uuid'; tarda varios minutos, así que consulta get_brief_run hasta
    que termine. Si responde BRIEF_GENERATION_DISABLED, el servidor no tiene la
    generación configurada. Requiere briefs:write."""
    return await request_api("POST", "/briefs/generate/", get_api_key(ctx))


@mcp.tool()
async def get_brief_run(ctx: Context, run_uuid: str) -> str:
    """Estado de una generación de brief: RUNNING, DONE (el brief quedó guardado en
    'brief_id'; su análisis sale con get_brief_analysis), SKIPPED (sin tenencias), FAILED
    o CONFIG_ERROR (ver 'error'). También trae tokens usados."""
    try:
        UUID(run_uuid)
    except ValueError:
        return "El 'run_uuid' no tiene un formato válido."
    return await request_api("GET", f"/briefs/runs/{run_uuid}/", get_api_key(ctx))


@mcp.tool()
async def list_brief_runs(ctx: Context, limit: int = 10, offset: int = 0) -> str:
    """Lista las generaciones de brief (programadas y a mano), las más recientes primero,
    con su estado, tokens y error."""
    return await request_api(
        "GET",
        "/briefs/runs/",
        get_api_key(ctx),
        params={"limit": limit, "offset": offset},
    )


@mcp.tool()
async def delete_brief(ctx: Context, brief_id: str) -> str:
    """Elimina un brief de mercado por su id. IMPORTANTE: acción permanente — pide
    confirmación explícita del usuario antes de ejecutar. Los briefs guardados sirven
    para comparar días, así que no borres ninguno por iniciativa propia."""
    if error := _validate_brief_id(brief_id):
        return error
    return await request_api("DELETE", f"/briefs/{brief_id}/", get_api_key(ctx))


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host=mcp_settings.MCP_HOST,
        port=mcp_settings.MCP_PORT,
        transport_security=transport_security,
    )
