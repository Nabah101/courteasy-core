"""Single-club rules. All comparisons use instants except the local booking window."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Berlin")
MAX_MINUTES = {"solo": 60, "einzel": 90, "doppel": 120}
PLAYERS = {"solo": 1, "einzel": 2, "doppel": 4}
QUOTA = 120
DAYS = 14


def end_time(start: datetime, minutes: int, mode: str, players: list[int | None],
             now: datetime, admin: bool) -> datetime:
    if start <= now:
        raise ValueError("Die Startzeit muss in der Zukunft liegen.")
    if start.minute not in (0, 30) or start.second or start.microsecond:
        raise ValueError("Bitte eine volle oder halbe Stunde wählen.")
    days = (start.astimezone(ZONE).date() - now.astimezone(ZONE).date()).days
    if not admin and days >= DAYS:
        raise ValueError("Reservierungen sind für 14 Tage einschließlich heute möglich.")
    if minutes not in (30, 60, 90, 120) or minutes > MAX_MINUTES[mode]:
        raise ValueError("Ungültige Spieldauer.")
    members = [player for player in players if player is not None]
    if len(players) != PLAYERS[mode] or len(set(members)) != len(members):
        raise ValueError("Bitte die Mitspieler prüfen.")
    return start + timedelta(minutes=minutes)
