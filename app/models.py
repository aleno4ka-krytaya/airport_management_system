from datetime import datetime, timezone
from sqlalchemy import String, Integer, DateTime, ForeignKey, Boolean, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "system_users"
    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(30), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

class Airport(Base):
    __tablename__ = "airports"
    id: Mapped[int] = mapped_column(primary_key=True)
    iata_code: Mapped[str] = mapped_column(String(3), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80))
    timezone: Mapped[str] = mapped_column(String(60), default="Europe/Moscow")

class Terminal(Base):
    __tablename__ = "terminals"
    id: Mapped[int] = mapped_column(primary_key=True)
    airport_id: Mapped[int] = mapped_column(ForeignKey("airports.id"))
    code: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(80))
    __table_args__ = (UniqueConstraint("airport_id", "code"),)

class Gate(Base):
    __tablename__ = "gates"
    id: Mapped[int] = mapped_column(primary_key=True)
    terminal_id: Mapped[int] = mapped_column(ForeignKey("terminals.id"))
    code: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="AVAILABLE")

class Airline(Base):
    __tablename__ = "airlines"
    id: Mapped[int] = mapped_column(primary_key=True)
    iata_code: Mapped[str] = mapped_column(String(2), unique=True)
    name: Mapped[str] = mapped_column(String(120))

class Aircraft(Base):
    __tablename__ = "aircraft"
    id: Mapped[int] = mapped_column(primary_key=True)
    airline_id: Mapped[int] = mapped_column(ForeignKey("airlines.id"))
    registration_no: Mapped[str] = mapped_column(String(20), unique=True)
    model: Mapped[str] = mapped_column(String(80))
    seat_capacity: Mapped[int] = mapped_column(Integer)
    max_takeoff_mass_kg: Mapped[float] = mapped_column(Numeric(12, 2))

class Passenger(Base):
    __tablename__ = "passengers"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160))
    passport_no: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)

class PassengerAccount(Base):
    __tablename__ = "passenger_accounts"
    user_id: Mapped[int] = mapped_column(ForeignKey("system_users.id", ondelete="CASCADE"), primary_key=True)
    passenger_id: Mapped[int] = mapped_column(ForeignKey("passengers.id"), unique=True)


class Flight(Base):
    __tablename__ = "flights"
    id: Mapped[int] = mapped_column(primary_key=True)
    airline_id: Mapped[int] = mapped_column(ForeignKey("airlines.id"))
    aircraft_id: Mapped[int] = mapped_column(ForeignKey("aircraft.id"))
    departure_airport_id: Mapped[int] = mapped_column(ForeignKey("airports.id"))
    arrival_airport_id: Mapped[int] = mapped_column(ForeignKey("airports.id"))
    gate_id: Mapped[int | None] = mapped_column(ForeignKey("gates.id"), nullable=True)
    flight_no: Mapped[str] = mapped_column(String(10), index=True)
    origin: Mapped[str] = mapped_column(String(80), default="Москва")
    destination: Mapped[str] = mapped_column(String(80))
    scheduled_departure: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    scheduled_arrival: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actual_departure: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(25), default="PLANNED", index=True)

class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    passenger_id: Mapped[int] = mapped_column(ForeignKey("passengers.id"))
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))
    ticket_no: Mapped[str] = mapped_column(String(30), unique=True)
    travel_class: Mapped[str] = mapped_column(String(15), default="ECONOMY")
    seat_no: Mapped[str | None] = mapped_column(String(5), nullable=True)
    booking_status: Mapped[str] = mapped_column(String(20), default="BOOKED")

class BoardingPass(Base):
    __tablename__ = "boarding_passes"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), unique=True)
    pass_code: Mapped[str] = mapped_column(String(50), unique=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    boarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class Baggage(Base):
    __tablename__ = "baggage"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"))
    tag_no: Mapped[str] = mapped_column(String(30), unique=True)
    weight_kg: Mapped[float] = mapped_column(Numeric(6, 2))
    status: Mapped[str] = mapped_column(String(20), default="ACCEPTED")

class Inspection(Base):
    __tablename__ = "security_inspections"
    id: Mapped[int] = mapped_column(primary_key=True)
    passenger_id: Mapped[int] = mapped_column(ForeignKey("passengers.id"))
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))
    inspector_user_id: Mapped[int] = mapped_column(ForeignKey("system_users.id"))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    result: Mapped[str] = mapped_column(String(20))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

class Claim(Base):
    __tablename__ = "baggage_claims"
    id: Mapped[int] = mapped_column(primary_key=True)
    baggage_id: Mapped[int] = mapped_column(ForeignKey("baggage.id"))
    claim_type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="NEW")
    compensation: Mapped[float] = mapped_column(Numeric(12, 2), default=0)

class FlightStatusHistory(Base):
    __tablename__ = "flight_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))
    changed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("system_users.id"), nullable=True)
    old_status: Mapped[str | None] = mapped_column(String(25), nullable=True)
    new_status: Mapped[str] = mapped_column(String(25))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("system_users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(80))
    record_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DatabaseRevision(Base):
    __tablename__ = "database_revision"
    id: Mapped[int] = mapped_column(primary_key=True)
    revision: Mapped[str] = mapped_column(String(32))
