from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import AwareDatetime, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.auth import Admin, DB, Input, Member
from app.core.booking_rules import QUOTA, ZONE, end_time
from app.core.zeit import tagesgrenzen
from app.models import Booking, Court, Participant, User

router = APIRouter()
PathID = Annotated[int, Path(gt=0, le=2147483647)]
ID = Annotated[int, Field(strict=True, gt=0, le=2147483647)]
CourtName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class CourtCreate(Input):
    name: CourtName


class CourtEdit(CourtCreate):
    active: bool = Field(strict=True)


class Reservation(Input):
    court_id: ID
    start: AwareDatetime
    minutes: int = Field(strict=True)
    mode: Literal["solo", "einzel", "doppel"]
    partners: list[ID | None] = Field(default_factory=list, max_length=3)


async def save_court(db, court):
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if exc.orig.sqlstate == "23505":
            raise HTTPException(409, "Dieser Platzname ist bereits vergeben.") from exc
        raise
    return court


@router.get("/courts")
async def courts(user: Member, db: DB):
    query = select(Court).order_by(Court.id)
    if not user.is_admin:
        query = query.where(Court.active)
    return (await db.scalars(query)).all()


@router.post("/courts", status_code=201)
async def add_court(body: CourtCreate, admin: Admin, db: DB):
    court = Court(name=body.name)
    db.add(court)
    return await save_court(db, court)


@router.patch("/courts/{court_id}")
async def edit_court(court_id: PathID, body: CourtEdit, admin: Admin, db: DB):
    court = await db.get(Court, court_id, with_for_update=True)
    if not court:
        raise HTTPException(404, "Platz nicht gefunden.")
    if not body.active and await db.scalar(select(Booking.id).where(
        Booking.court_id == court_id, ~Booking.cancelled, Booking.end_time > datetime.now(UTC)
    )):
        raise HTTPException(409, "Der Platz hat noch laufende oder kommende Buchungen.")
    court.name, court.active = body.name, body.active
    return await save_court(db, court)


@router.get("/members")
async def members(user: Member, db: DB, q: Annotated[str, Query(min_length=2, max_length=100)]):
    rows = await db.execute(select(User.id, User.name).where(
        User.is_active, User.id != user.id, User.name.icontains(q, autoescape=True)
    ).order_by(User.name).limit(10))
    return rows.mappings().all()


@router.get("/slots")
async def slots(day: date, user: Member, db: DB):
    if not 2000 <= day.year <= 2100:
        raise HTTPException(422, "Ungültiger Tag.")
    start, stop = tagesgrenzen(day, ZONE.key)
    busy = (await db.execute(select(Booking.court_id, Booking.start, Booking.end_time).where(
        ~Booking.cancelled, Booking.start < stop, Booking.end_time > start
    ))).all()
    result = []
    while start < stop:
        end = start + timedelta(minutes=30)
        result.append(dict(start=start, busy=[c for c, a, b in busy if a < end and b > start]))
        start = end
    return result


@router.post("/bookings", status_code=201)
async def reserve(body: Reservation, user: Member, db: DB):
    start = body.start.astimezone(UTC)
    players = [user.id, *body.partners]
    ids = {i for i in players if i is not None}
    # Serialize competing GiST inserts per court to prevent exclusion deadlocks.
    court = await db.get(Court, body.court_id, with_for_update=True)
    if not court or not court.active:
        raise HTTPException(404, "Platz nicht gefunden.")
    # Lock members in a stable order before checking cross-court participation.
    locked = (await db.scalars(select(User).where(
        User.id.in_(ids), User.is_active
    ).order_by(User.id).with_for_update())).all()
    if len(locked) != len(ids):
        raise HTTPException(400, "Mitglied nicht gefunden.")
    now = datetime.now(UTC)
    try:
        end = end_time(start, body.minutes, body.mode, players, now, user.is_admin)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    exempt = select(Participant.booking_id).join(User).where(User.is_admin)
    rows = await db.execute(select(
        Participant.user_id, Booking.start, Booking.end_time, Booking.id.in_(exempt)
    ).join(Booking).where(
        Participant.user_id.in_(ids), ~Booking.cancelled, Booking.end_time > now
    ))
    totals = dict.fromkeys(ids, body.minutes)
    for player, a, b, free in rows:
        if a < end and b > start:
            raise HTTPException(409, "Ein Teilnehmer spielt bereits zu dieser Zeit.")
        if not free and a > now:
            totals[player] += (b - a) // timedelta(minutes=1)
    if not any(person.is_admin for person in locked) and max(totals.values()) > QUOTA:
        raise HTTPException(400, "Das Kontingent von 120 Minuten ist überschritten.")

    booking = Booking(court_id=court.id, owner_id=user.id, mode=body.mode,
                      start=start, end_time=end)
    db.add(booking)
    try:
        await db.flush()
        db.add_all(Participant(booking_id=booking.id, position=n, user_id=player)
                   for n, player in enumerate(players, 1))
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if exc.orig.sqlstate == "23P01":
            raise HTTPException(409, "Dieser Platz ist bereits belegt.") from exc
        raise
    return {"id": booking.id}


@router.get("/bookings")
async def bookings(user: Member, db: DB, all_members: bool = False):
    query = select(Booking, Court.name).join(Court).where(
        ~Booking.cancelled, Booking.end_time > datetime.now(UTC)
    ).order_by(Booking.start)
    if all_members:
        if not user.is_admin:
            raise HTTPException(403, "Keine Berechtigung.")
    else:
        query = query.where(Booking.id.in_(
            select(Participant.booking_id).where(Participant.user_id == user.id)
        ))
    rows = (await db.execute(query)).all()
    names = {booking.id: [] for booking, _ in rows}
    for key, name in await db.execute(select(Participant.booking_id, User.name).outerjoin(
        User
    ).where(Participant.booking_id.in_(names)).order_by(Participant.position)):
        names[key].append(name or "Gast")
    return [dict(id=b.id, court=c, start=b.start, end=b.end_time,
                 mode=b.mode, players=names[b.id]) for b, c in rows]


@router.delete("/bookings/{booking_id}", status_code=204)
async def cancel(booking_id: PathID, user: Member, db: DB):
    booking = await db.get(Booking, booking_id, with_for_update=True)
    if not booking or booking.cancelled or not (user.is_admin or await db.scalar(
        select(Participant.position).where(
            Participant.booking_id == booking_id, Participant.user_id == user.id
        )
    )):
        raise HTTPException(404, "Buchung nicht gefunden.")
    if booking.start <= datetime.now(UTC):
        raise HTTPException(409, "Die Buchung hat bereits begonnen.")
    booking.cancelled = True
    await db.commit()
