import ipaddress
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import DefaultDict, Hashable
from fastapi import HTTPException, Request, status
MAX_SCHLUESSEL = 20_000

def ip_schluessel(host: str | None) -> str:
    if not host:
        return 'unknown'
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f'{ip}/64', strict=False))
    return str(ip)

class _Zaehler:

    def __init__(self, fenster: timedelta, max_schluessel: int) -> None:
        self.fenster = fenster
        self.max_schluessel = max_schluessel
        self._versuche: DefaultDict[Hashable, list[datetime]] = defaultdict(list)

    def aufraeumen(self, jetzt: datetime) -> None:
        grenze = jetzt - self.fenster
        for schluessel, zeiten in list(self._versuche.items()):
            uebrig = [t for t in zeiten if t >= grenze]
            if uebrig:
                self._versuche[schluessel] = uebrig
            else:
                self._versuche.pop(schluessel, None)
        zu_viel = len(self._versuche) - self.max_schluessel
        if zu_viel > 0:
            aelteste = sorted(self._versuche, key=lambda k: self._versuche[k][-1])[:zu_viel]
            for schluessel in aelteste:
                self._versuche.pop(schluessel, None)

    def anzahl(self, schluessel: Hashable, jetzt: datetime) -> int:
        zeiten = self._versuche.get(schluessel, [])
        return sum((1 for t in zeiten if t >= jetzt - self.fenster))

    def merken(self, schluessel: Hashable, jetzt: datetime) -> None:
        self._versuche[schluessel].append(jetzt)

    def vergessen(self, schluessel: Hashable) -> None:
        self._versuche.pop(schluessel, None)

    def leeren(self) -> None:
        self._versuche.clear()

    def __len__(self) -> int:
        return len(self._versuche)

def _meldung(fenster: timedelta) -> str:
    minuten = max(1, int(fenster.total_seconds() // 60))
    zeitraum = f'{minuten} Minuten' if minuten > 1 else 'einer Minute'
    return f'Zu viele Versuche. Bitte versuche es in {zeitraum} erneut.'

class RateLimit:
    _instanzen: list['RateLimit | FehlversuchLimit'] = []

    def __init__(self, name: str, max_versuche: int, fenster: timedelta, max_schluessel: int=MAX_SCHLUESSEL) -> None:
        self.name = name
        self.max_versuche = max_versuche
        self.fenster = fenster
        self._zaehler = _Zaehler(fenster, max_schluessel)
        RateLimit._instanzen.append(self)

    async def __call__(self, request: Request) -> None:
        schluessel = ip_schluessel(request.client.host if request.client else None)
        jetzt = datetime.now(timezone.utc)
        self._zaehler.aufraeumen(jetzt)
        if self._zaehler.anzahl(schluessel, jetzt) >= self.max_versuche:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=self.meldung)
        self._zaehler.merken(schluessel, jetzt)

    @property
    def meldung(self) -> str:
        return _meldung(self.fenster)

    def leeren(self) -> None:
        self._zaehler.leeren()

class FehlversuchLimit:

    def __init__(self, name: str, max_fehlversuche: int, fenster: timedelta, max_schluessel: int=MAX_SCHLUESSEL) -> None:
        self.name = name
        self.max_fehlversuche = max_fehlversuche
        self.fenster = fenster
        self._zaehler = _Zaehler(fenster, max_schluessel)
        RateLimit._instanzen.append(self)

    def reserviere(self, schluessel: Hashable) -> None:
        jetzt = datetime.now(timezone.utc)
        self._zaehler.aufraeumen(jetzt)
        if self._zaehler.anzahl(schluessel, jetzt) >= self.max_fehlversuche:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=self.meldung)
        self._zaehler.merken(schluessel, jetzt)

    def vergiss(self, schluessel: Hashable) -> None:
        self._zaehler.vergessen(schluessel)

    @property
    def meldung(self) -> str:
        return _meldung(self.fenster)

    def leeren(self) -> None:
        self._zaehler.leeren()
limit_login_rate = RateLimit('login', max_versuche=10, fenster=timedelta(minutes=1))
limit_login_konto = FehlversuchLimit('login_konto', max_fehlversuche=10, fenster=timedelta(minutes=15))
limit_register_rate = RateLimit('register', max_versuche=5, fenster=timedelta(hours=1))
