from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

def tagesgrenzen(datum: date, zeitzone: str) -> tuple[datetime, datetime]:
    tz = ZoneInfo(zeitzone)
    beginn = datetime.combine(datum, time.min, tzinfo=tz)
    ende = datetime.combine(datum + timedelta(days=1), time.min, tzinfo=tz)
    return (beginn.astimezone(timezone.utc), ende.astimezone(timezone.utc))
