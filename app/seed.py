"""Bootstrap the fictional TC Wolkenraster on an empty local installation."""

import asyncio
import os

from fastapi_users.password import PasswordHelper
from sqlalchemy import select

from app.core.passwort_rules import validiere_passwort
from app.db.session import engine, sessions
from app.models import Court, User

CLUB = "TC Wolkenraster"
ACCOUNTS = (
    ("admin@example.org", "Verwaltung 01", True),
    ("player@example.org", "Mitglied 01", False),
    ("partner@example.org", "Mitglied 02", False),
)


async def bootstrap(db, admin_password: str, member_password: str) -> bool:
    # Never overwrite existing accounts, court names or password changes.
    if await db.scalar(select(User.id).limit(1)) or await db.scalar(select(Court.id).limit(1)):
        return False
    if admin_password == member_password:
        raise ValueError("Choose distinct passwords for administrators and members.")
    helper = PasswordHelper()
    for email, name, admin in ACCOUNTS:
        password = admin_password if admin else member_password
        validiere_passwort(password, email=email)
        db.add(User(email=email, name=name, is_admin=admin, is_active=True,
                    hashed_password=helper.hash(password)))
    db.add_all(Court(name=f"{CLUB} · {i}") for i in range(1, 4))
    await db.commit()
    return True


async def main():
    try:
        async with sessions() as db:
            created = await bootstrap(db, os.environ["SEED_ADMIN_PASSWORD"],
                                      os.environ["SEED_MEMBER_PASSWORD"])
            print("Created three demo accounts and courts." if created else "Data already present.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
