from datetime import datetime

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(100))
    hashed_password: Mapped[str]
    is_active: Mapped[bool] = mapped_column(default=False)
    is_admin: Mapped[bool] = mapped_column(default=False)
    token_version: Mapped[int] = mapped_column(default=0)
    __table_args__ = (Index("uq_email", func.lower(email), unique=True),)


class Court(Base):
    __tablename__ = "courts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    active: Mapped[bool] = mapped_column(default=True)


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    court_id: Mapped[int] = mapped_column(ForeignKey("courts.id"))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str]
    cancelled: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (
        CheckConstraint("mode IN ('solo', 'einzel', 'doppel')"),
        CheckConstraint("start < end_time"),
        ExcludeConstraint(
            (court_id, "="),
            (func.tstzrange(start, end_time, "[)"), "&&"),
            where="NOT cancelled", using="gist", name="no_overlap_confirmed",
        ),
    )


class Participant(Base):
    __tablename__ = "participants"

    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    # A guest occupies one position without storing personal information.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    __table_args__ = (
        CheckConstraint("position BETWEEN 1 AND 4"),
        CheckConstraint("position <> 1 OR user_id IS NOT NULL"),
        UniqueConstraint("booking_id", "user_id"),
    )
