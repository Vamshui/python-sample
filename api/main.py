import os
import time
from contextlib import asynccontextmanager
from datetime import date, datetime

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    create_engine,
    select,
)
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://hotel:hotel@db:5432/hotel"
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


class Base(DeclarativeBase):
    pass


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(String(500))
    price_per_night: Mapped[float] = mapped_column(Float)
    capacity: Mapped[int] = mapped_column(Integer)
    image_url: Mapped[str] = mapped_column(String(300))


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    guest_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(200), index=True)
    check_in: Mapped[date] = mapped_column(Date)
    check_out: Mapped[date] = mapped_column(Date)
    guests: Mapped[int] = mapped_column(Integer)
    total_price: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="confirmed")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    room: Mapped[Room] = relationship()


SEED_ROOMS = [
    ("Standard Room", "Standard", "Cozy room with a queen bed, work desk and city view.", 80, 2,
     "https://images.unsplash.com/photo-1631049307264-da0ec9d70304?w=800"),
    ("Deluxe Room", "Deluxe", "Spacious room with king bed, balcony and complimentary breakfast.", 130, 3,
     "https://images.unsplash.com/photo-1590490360182-c33d57733427?w=800"),
    ("Family Suite", "Suite", "Two bedrooms, living area and kitchenette. Perfect for families.", 220, 5,
     "https://images.unsplash.com/photo-1578683010236-d716f9a3f461?w=800"),
    ("Executive Suite", "Suite", "Top-floor suite with lounge access, jacuzzi and panoramic views.", 320, 2,
     "https://images.unsplash.com/photo-1582719478250-c89cae4dc85b?w=800"),
    ("Budget Single", "Single", "Compact single room with all the essentials.", 55, 1,
     "https://images.unsplash.com/photo-1595576508898-0ad5c879a061?w=800"),
]


def init_db(retries: int = 30, delay: float = 2.0) -> None:
    for attempt in range(retries):
        try:
            Base.metadata.create_all(engine)
            break
        except OperationalError:
            if attempt == retries - 1:
                raise
            time.sleep(delay)

    with Session(engine) as session:
        if session.scalar(select(Room.id).limit(1)) is None:
            session.add_all(
                Room(name=n, type=t, description=d, price_per_night=p, capacity=c, image_url=i)
                for n, t, d, p, c, i in SEED_ROOMS
            )
            session.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Hotel Booking API", lifespan=lifespan)


def get_db():
    with Session(engine) as session:
        yield session


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: str
    description: str
    price_per_night: float
    capacity: int
    image_url: str


class BookingIn(BaseModel):
    room_id: int
    guest_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    check_in: date
    check_out: date
    guests: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.check_in < date.today():
            raise ValueError("check_in cannot be in the past")
        if self.check_out <= self.check_in:
            raise ValueError("check_out must be after check_in")
        return self


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    room_id: int
    guest_name: str
    email: str
    check_in: date
    check_out: date
    guests: int
    total_price: float
    status: str
    room: RoomOut


def booked_room_ids(db: Session, check_in: date, check_out: date) -> set[int]:
    stmt = select(Booking.room_id).where(
        Booking.status == "confirmed",
        Booking.check_in < check_out,
        Booking.check_out > check_in,
    )
    return set(db.scalars(stmt))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/rooms", response_model=list[RoomOut])
def list_rooms(
    check_in: date | None = None,
    check_out: date | None = None,
    guests: int = 1,
    db: Session = Depends(get_db),
):
    if (check_in is None) != (check_out is None):
        raise HTTPException(422, "Provide both check_in and check_out")
    if check_in and check_out and check_out <= check_in:
        raise HTTPException(422, "check_out must be after check_in")

    rooms = db.scalars(
        select(Room).where(Room.capacity >= guests).order_by(Room.price_per_night)
    ).all()
    if check_in and check_out:
        taken = booked_room_ids(db, check_in, check_out)
        rooms = [r for r in rooms if r.id not in taken]
    return rooms


@app.get("/rooms/{room_id}", response_model=RoomOut)
def get_room(room_id: int, db: Session = Depends(get_db)):
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(404, "Room not found")
    return room


@app.post("/bookings", response_model=BookingOut, status_code=201)
def create_booking(payload: BookingIn, db: Session = Depends(get_db)):
    room = db.get(Room, payload.room_id)
    if room is None:
        raise HTTPException(404, "Room not found")
    if payload.guests > room.capacity:
        raise HTTPException(422, f"Room sleeps at most {room.capacity} guests")
    if room.id in booked_room_ids(db, payload.check_in, payload.check_out):
        raise HTTPException(409, "Room is not available for the selected dates")

    nights = (payload.check_out - payload.check_in).days
    booking = Booking(
        room_id=room.id,
        guest_name=payload.guest_name,
        email=payload.email.lower(),
        check_in=payload.check_in,
        check_out=payload.check_out,
        guests=payload.guests,
        total_price=nights * room.price_per_night,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return booking


@app.get("/bookings", response_model=list[BookingOut])
def list_bookings(email: str, db: Session = Depends(get_db)):
    stmt = (
        select(Booking)
        .where(Booking.email == email.lower())
        .order_by(Booking.check_in.desc())
    )
    return db.scalars(stmt).all()


@app.get("/bookings/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: int, db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(404, "Booking not found")
    return booking


@app.post("/bookings/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: int, db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(404, "Booking not found")
    booking.status = "cancelled"
    db.commit()
    db.refresh(booking)
    return booking
