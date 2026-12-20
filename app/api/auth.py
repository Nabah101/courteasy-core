from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from fastapi_users.password import PasswordHelper
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.passwort_rules import PasswortRegelError, validiere_passwort
from app.core.security import limit_login_konto, limit_login_rate, limit_register_rate
from app.db.session import session, settings
from app.models import User

router = APIRouter()
DB = Annotated[AsyncSession, Depends(session)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Password = Annotated[str, Field(min_length=1, max_length=128)]
passwords = PasswordHelper()
dummy_hash = passwords.hash(passwords.generate())
lifetime = timedelta(hours=8)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    email: EmailStr
    password: Password


class Registration(Credentials):
    name: Name


class Profile(Input):
    name: Name


class PasswordChange(Input):
    current_password: Password
    new_password: Password


class Account(BaseModel):
    id: int
    name: str
    email: str
    is_admin: bool
    is_active: bool


def validate(password: str, email: str):
    try:
        validiere_passwort(password, email=email)
    except PasswortRegelError as exc:
        raise HTTPException(422, str(exc)) from exc


async def current_user(db: DB, core_session: Annotated[str | None, Cookie()] = None):
    denied = HTTPException(401, "Bitte erneut anmelden.")
    if not core_session:
        raise denied
    try:
        data = jwt.decode(core_session, settings.secret_key, algorithms=["HS256"],
                          options={"require": ["sub", "exp", "version"]})
        user_id = int(data["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise denied from None
    user = await db.get(User, user_id)
    if not user or not user.is_active or user.token_version != data["version"]:
        raise denied
    return user


Member = Annotated[User, Depends(current_user)]


async def require_admin(user: Member):
    if not user.is_admin:
        raise HTTPException(403, "Keine Berechtigung.")
    return user


Admin = Annotated[User, Depends(require_admin)]


@router.post("/auth/register", status_code=202, dependencies=[Depends(limit_register_rate)])
async def register(body: Registration, db: DB):
    """Public registration. An administrator must activate each new account."""
    email = body.email.lower()
    validate(body.password, email)
    hashed = await run_in_threadpool(passwords.hash, body.password)
    await db.execute(insert(User).values(
        email=email, hashed_password=hashed, name=body.name
    ).on_conflict_do_nothing())
    await db.commit()
    return {"message": "Neue Konten benötigen eine Freigabe."}


@router.post("/auth/login", response_model=Account, dependencies=[Depends(limit_login_rate)])
async def login(body: Credentials, db: DB, response: Response):
    """Public JSON login with the same error for all invalid credentials."""
    email = body.email.lower()
    limit_login_konto.reserviere(email)
    user = await db.scalar(select(User).where(func.lower(User.email) == email))
    valid, _ = await run_in_threadpool(
        passwords.verify_and_update, body.password, user.hashed_password if user else dummy_hash
    )
    if not valid or not user or not user.is_active:
        raise HTTPException(401, "Anmeldung fehlgeschlagen.")
    limit_login_konto.vergiss(email)
    token = jwt.encode({
        "sub": str(user.id), "version": user.token_version,
        "exp": datetime.now(UTC) + lifetime,
    }, settings.secret_key, algorithm="HS256")
    response.set_cookie("core_session", token, httponly=True, secure=settings.cookie_secure,
                        samesite="lax", max_age=int(lifetime.total_seconds()))
    return user


@router.delete("/auth/session", status_code=204)
async def logout(response: Response):
    """Public and idempotent so expired cookies can also be cleared."""
    response.delete_cookie("core_session", secure=settings.cookie_secure, httponly=True)


@router.get("/users/me", response_model=Account)
async def me(user: Member):
    return user


@router.patch("/users/me", response_model=Account)
async def update_profile(body: Profile, user: Member, db: DB):
    user.name = body.name
    await db.commit()
    return user


@router.post("/users/me/password", status_code=204, dependencies=[Depends(limit_login_rate)])
async def change_password(body: PasswordChange, user: Member, db: DB, response: Response):
    await db.refresh(user, with_for_update=True)
    valid, _ = await run_in_threadpool(
        passwords.verify_and_update, body.current_password, user.hashed_password
    )
    if not valid or not user.is_active:
        raise HTTPException(403, "Passwort ungültig.")
    validate(body.new_password, user.email)
    user.hashed_password = await run_in_threadpool(passwords.hash, body.new_password)
    user.token_version += 1
    await db.commit()
    response.delete_cookie("core_session", secure=settings.cookie_secure, httponly=True)


class Activation(Input):
    active: bool = Field(strict=True)


@router.get("/admin/users", response_model=list[Account])
async def accounts(admin: Admin, db: DB):
    return (await db.scalars(select(User).order_by(User.is_active, User.name))).all()


@router.patch("/admin/users/{user_id}/active", response_model=Account)
async def activate(user_id: int, body: Activation, admin: Admin, db: DB):
    target = await db.get(User, user_id, with_for_update=True)
    if not target:
        raise HTTPException(404, "Konto nicht gefunden.")
    if target.is_admin:
        raise HTTPException(403, "Administratorkonten sind geschützt.")
    if target.is_active != body.active:
        target.is_active = body.active
        target.token_version += 1
        await db.commit()
    return target
