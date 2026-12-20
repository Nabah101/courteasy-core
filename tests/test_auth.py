from secrets import token_urlsafe

from sqlalchemy import select

from app.api.auth import passwords
from app.models import User


def credentials(label):
    return {"email": f"{label}@example.org", "password": token_urlsafe(24)}


async def test_approval_and_revocation(client, db):
    admin = credentials("admin")
    db.add(User(email=admin["email"], name="Admin", is_admin=True, is_active=True,
                hashed_password=passwords.hash(admin["password"])))
    await db.commit()
    member = credentials("player")
    login = "/auth/login"
    registration = {**member, "name": "Mitglied 01"}
    unknown = await client.post(login, json=member)
    first = await client.post("/auth/register", json=registration)
    repeat = await client.post("/auth/register", json=registration)
    assert first.status_code == repeat.status_code == 202
    assert first.json() == repeat.json()
    pending = await client.post(login, json=member)
    assert unknown.status_code == pending.status_code == 401
    assert unknown.json() == pending.json()
    user = await db.scalar(select(User).where(User.email == member["email"]))
    path = f"/admin/users/{user.id}/active"
    assert (await client.patch(path, json={"active": True})).status_code == 401
    auth = await client.post(login, json=admin)
    assert auth.status_code == 200
    assert "HttpOnly" in auth.headers["set-cookie"]
    assert "Secure" in auth.headers["set-cookie"]
    admin_token = client.cookies["core_session"]
    own = f"/admin/users/{auth.json()['id']}/active"
    assert (await client.patch(own, json={"active": False})).status_code == 403
    assert (await client.patch(path, json={"active": True})).status_code == 200
    assert (await client.post(login, json=member)).status_code == 200
    assert (await client.get("/admin/users")).status_code == 403
    assert (await client.patch(path, json={"active": False})).status_code == 403
    assert (await client.patch("/users/me", json={"name": "A", "is_admin": True})).status_code == 422
    assert (await client.patch("/users/me", json={"name": "B"})).json()["name"] == "B"
    member_token = client.cookies["core_session"]
    client.cookies.clear()
    client.cookies.set("core_session", admin_token)
    for active in (False, True):
        assert (await client.patch(path, json={"active": active})).status_code == 200
    client.cookies.clear()
    client.cookies.set("core_session", member_token)
    assert (await client.get("/users/me")).status_code == 401


async def test_password_change(client, db):
    member = credentials("account")
    db.add(User(email=member["email"], name="Test", is_active=True,
                hashed_password=passwords.hash(member["password"])))
    await db.commit()
    assert (await client.post("/auth/login", json=member)).status_code == 200
    token = client.cookies["core_session"]
    change = {"current_password": token_urlsafe(), "new_password": token_urlsafe()}
    path = "/users/me/password"
    assert (await client.post(path, json=change)).status_code == 403
    change["current_password"] = member["password"]
    assert (await client.post(path, json=change)).status_code == 204
    client.cookies.clear()
    client.cookies.set("core_session", token)
    assert (await client.get("/users/me")).status_code == 401
    client.cookies.clear()
    assert (await client.post("/auth/login", json=member)).status_code == 401
    member["password"] = change["new_password"]
    assert (await client.post("/auth/login", json=member)).status_code == 200
    assert (await client.delete("/auth/session")).status_code == 204
    assert (await client.get("/users/me")).status_code == 401


async def test_registration_validation(client):
    body = credentials("invalid")
    result = await client.post("/auth/register", json={**body, "name": "A", "is_admin": True})
    assert result.status_code == 422
    assert body["password"] not in result.text
    assert (await client.post("/auth/login", data=body)).status_code == 422
    body.update(name="A", password=token_urlsafe(2))
    assert (await client.post("/auth/register", json=body)).status_code == 422


async def test_login_limit(client):
    for _ in range(10):
        assert (await client.post("/auth/login", json={})).status_code == 422
    assert (await client.post("/auth/login", json={})).status_code == 429
