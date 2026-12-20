"""Smoke-test a fresh local Compose installation through the web proxy."""

import json
import os
from datetime import UTC, datetime, timedelta
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.request import HTTPCookieProcessor, Request, build_opener

config = dict(line.split("=", 1) for line in Path(".env").read_text().splitlines()
              if "=" in line and not line.startswith("#"))
port = int(os.getenv("WEB_PORT", config.get("WEB_PORT", "8095")))
origin = f"http://127.0.0.1:{port}"
client = build_opener(HTTPCookieProcessor(CookieJar()))


def api(path, body=None, method="GET"):
    data = json.dumps(body).encode() if body else None
    request = Request(origin + "/api" + path, data=data, method=method,
                      headers={"Content-Type": "application/json"})
    with client.open(request, timeout=10) as response:
        return json.load(response) if response.status != 204 else None


with client.open(origin, timeout=10) as page:
    assert b"Courteasy Core" in page.read()
assert api("/health") == {"status": "ok"}
member = api("/auth/login", {
    "email": "player@example.org",
    "password": config["SEED_MEMBER_PASSWORD"],
}, "POST")
assert not member["is_admin"]
print("Web, API and member login OK")
court = api("/courts")[0]
start = (datetime.now(UTC) + timedelta(days=1)).replace(
    hour=12, minute=0, second=0, microsecond=0
)
booking = api("/bookings", {
    "court_id": court["id"], "mode": "solo", "minutes": 30, "start": start.isoformat()
}, "POST")
try:
    assert any(row["id"] == booking["id"] for row in api("/bookings"))
    print("Booking created and retrieved")
finally:
    api(f"/bookings/{booking['id']}", method="DELETE")
assert all(row["id"] != booking["id"] for row in api("/bookings"))
print("Test slot released")
