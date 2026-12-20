MIN_PASSWORT_LAENGE = 8
MAX_PASSWORT_LAENGE = 128
GESPERRTE_PASSWOERTER = frozenset({'passwort', 'password', 'passwort1', 'password1', '12345678', '123456789', '1234567890', 'qwertzuiop', 'qwertyuiop', 'admin1234', 'administrator', 'tennis123', 'geheim123', 'willkommen', 'letmein123'})

class PasswortRegelError(Exception):
    pass

def validiere_laenge(passwort: str) -> None:
    if len(passwort) < MIN_PASSWORT_LAENGE:
        raise PasswortRegelError(f'Das Passwort muss mindestens {MIN_PASSWORT_LAENGE} Zeichen lang sein.')
    if len(passwort) > MAX_PASSWORT_LAENGE:
        raise PasswortRegelError(f'Das Passwort darf höchstens {MAX_PASSWORT_LAENGE} Zeichen lang sein.')

def validiere_nicht_gesperrt(passwort: str) -> None:
    if passwort.strip().lower() in GESPERRTE_PASSWOERTER:
        raise PasswortRegelError('Dieses Passwort ist zu verbreitet. Bitte wähle ein anderes.')

def validiere_nicht_email(passwort: str, email: str | None) -> None:
    if not email:
        return
    passwort_klein = passwort.lower()
    email_klein = email.strip().lower()
    lokalteil = email_klein.split('@', 1)[0]
    if email_klein and email_klein in passwort_klein:
        raise PasswortRegelError('Das Passwort darf deine E-Mail-Adresse nicht enthalten.')
    if len(lokalteil) >= 4 and lokalteil in passwort_klein:
        raise PasswortRegelError('Das Passwort darf deinen E-Mail-Namen nicht enthalten.')

def validiere_passwort(passwort: str, *, email: str | None=None) -> None:
    validiere_laenge(passwort)
    validiere_nicht_gesperrt(passwort)
    validiere_nicht_email(passwort, email)
