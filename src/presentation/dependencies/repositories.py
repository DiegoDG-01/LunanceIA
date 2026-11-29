from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from domain.repositories.auth.auth_event_repository import AuthEventRepository
from domain.repositories.auth.password_reset_token_repository import (
    PasswordResetTokenRepository,
)
from domain.repositories.auth.pending_signup_repository import PendingSignupRepository
from domain.repositories.auth.refresh_token_repository import RefreshTokenRepository
from domain.repositories.auth.session_repository import SessionRepository
from domain.repositories.unit_of_work import AbstractUnitOfWork
from infrastructure.database.connection import get_db
from infrastructure.database.repositories.sqlalchemy_account_repository import (
    SQLAlchemyAccountRepository,
)
from infrastructure.database.repositories.sqlalchemy_api_key_repository import (
    SQLAlchemyAPIKeyRepository,
)
from infrastructure.database.repositories.sqlalchemy_auth_event_repository import (
    SQLAlchemyAuthEventRepository,
)
from infrastructure.database.repositories.sqlalchemy_bank_repository import (
    SQLAlchemyBankRepository,
)
from infrastructure.database.repositories.sqlalchemy_budget_repository import (
    SQLAlchemyBudgetRepository,
)
from infrastructure.database.repositories.sqlalchemy_category_repository import (
    SQLAlchemyCategoryRepository,
)
from infrastructure.database.repositories.sqlalchemy_credit_card_repository import (
    SQLAlchemyCreditCardSettingsRepository,
)
from infrastructure.database.repositories.sqlalchemy_dashboard_repository import (
    SQLAlchemyDashboardRepository,
)
from infrastructure.database.repositories.sqlalchemy_idempotency_repository import (
    SQLAlchemyIdempotencyRepository,
)
from infrastructure.database.repositories.sqlalchemy_income_deposit_repository import (
    SQLAlchemyIncomeDepositRepository,
)
from infrastructure.database.repositories.sqlalchemy_installment_charge_repository import (
    SQLAlchemyInstallmentChargeRepository,
)
from infrastructure.database.repositories.sqlalchemy_installment_purchase_repository import (
    SQLAlchemyInstallmentPurchaseRepository,
)
from infrastructure.database.repositories.sqlalchemy_market_brief_repository import (
    SQLAlchemyMarketBriefRepository,
)
from infrastructure.database.repositories.sqlalchemy_notification_repository import (
    SQLAlchemyNotificationRepository,
)
from infrastructure.database.repositories.sqlalchemy_password_reset_token_repository import (
    SQLAlchemyPasswordResetTokenRepository,
)
from infrastructure.database.repositories.sqlalchemy_pending_signup_repository import (
    SQLAlchemyPendingSignupRepository,
)
from infrastructure.database.repositories.sqlalchemy_recurring_income_repository import (
    SQLAlchemyRecurringIncomeRepository,
)
from infrastructure.database.repositories.sqlalchemy_refresh_token_repository import (
    SQLAlchemyRefreshTokenRepository,
)
from infrastructure.database.repositories.sqlalchemy_saving_goal_repository import (
    SQLAlchemySavingGoalRepository,
)
from infrastructure.database.repositories.sqlalchemy_session_repository import (
    SQLAlchemySessionRepository,
)
from infrastructure.database.repositories.sqlalchemy_subscription_charge_repository import (
    SQLAlchemySubscriptionChargeRepository,
)
from infrastructure.database.repositories.sqlalchemy_subscription_repository import (
    SQLAlchemySubscriptionRepository,
)
from infrastructure.database.repositories.sqlalchemy_transaction_repository import (
    SQLAlchemyTransactionRepository,
)
from infrastructure.database.repositories.sqlalchemy_unit_of_work import (
    SQLAlchemyUnitOfWork,
)
from infrastructure.database.repositories.sqlalchemy_user_repository import (
    SQLAlchemyUserRepository,
)


def get_unit_of_work_repository(
    db: AsyncSession = Depends(get_db),
) -> AbstractUnitOfWork:
    return SQLAlchemyUnitOfWork(db)


def get_idempotency_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyIdempotencyRepository:
    return SQLAlchemyIdempotencyRepository(db)


def get_account_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyAccountRepository:
    return SQLAlchemyAccountRepository(db)


def get_user_repository(db: AsyncSession = Depends(get_db)) -> SQLAlchemyUserRepository:
    return SQLAlchemyUserRepository(db)


def get_transaction_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyTransactionRepository:
    return SQLAlchemyTransactionRepository(db)


def get_category_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyCategoryRepository:
    return SQLAlchemyCategoryRepository(db)


def get_subscription_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemySubscriptionRepository:
    return SQLAlchemySubscriptionRepository(db)


def get_subscription_charge_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemySubscriptionChargeRepository:
    return SQLAlchemySubscriptionChargeRepository(db)


def get_credit_card_settings_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyCreditCardSettingsRepository:
    return SQLAlchemyCreditCardSettingsRepository(db)


def get_session_repository(
    db: AsyncSession = Depends(get_db),
) -> SessionRepository:
    return SQLAlchemySessionRepository(db)


def get_refresh_token_repository(
    db: AsyncSession = Depends(get_db),
) -> RefreshTokenRepository:
    return SQLAlchemyRefreshTokenRepository(db)


def get_auth_event_repository(
    db: AsyncSession = Depends(get_db),
) -> AuthEventRepository:
    return SQLAlchemyAuthEventRepository(db)


def get_pending_signup_repository(
    db: AsyncSession = Depends(get_db),
) -> PendingSignupRepository:
    return SQLAlchemyPendingSignupRepository(db)


def get_password_reset_token_repository(
    db: AsyncSession = Depends(get_db),
) -> PasswordResetTokenRepository:
    return SQLAlchemyPasswordResetTokenRepository(db)


def get_dashboard_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyDashboardRepository:
    return SQLAlchemyDashboardRepository(db)


def get_bank_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyBankRepository:
    return SQLAlchemyBankRepository(db)


def get_notification_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyNotificationRepository:
    return SQLAlchemyNotificationRepository(db)


def get_installment_purchase_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyInstallmentPurchaseRepository:
    return SQLAlchemyInstallmentPurchaseRepository(db)


def get_installment_charge_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyInstallmentChargeRepository:
    return SQLAlchemyInstallmentChargeRepository(db)


def get_budget_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyBudgetRepository:
    return SQLAlchemyBudgetRepository(db)


def get_saving_goals_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemySavingGoalRepository:
    return SQLAlchemySavingGoalRepository(db)


def get_api_key_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyAPIKeyRepository:
    return SQLAlchemyAPIKeyRepository(db)


def get_recurring_income_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyRecurringIncomeRepository:
    return SQLAlchemyRecurringIncomeRepository(db)


def get_income_deposit_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyIncomeDepositRepository:
    return SQLAlchemyIncomeDepositRepository(db)


def get_market_brief_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLAlchemyMarketBriefRepository:
    return SQLAlchemyMarketBriefRepository(db)
