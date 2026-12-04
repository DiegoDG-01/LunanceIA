from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def start_of_local_day(now: datetime, timezone: str) -> datetime:
    """Medianoche de hoy en `timezone`, en UTC (para comparar con fechas guardadas)."""
    local = now.astimezone(ZoneInfo(timezone))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(UTC)
