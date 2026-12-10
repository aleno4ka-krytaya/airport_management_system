import os
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi.responses import StreamingResponse

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, A5, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from fastapi import FastAPI, Depends, HTTPException, Request, Response, status
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import Base, engine, get_db
from app.models import User, Airport, Airline, Aircraft, Flight, Passenger, Ticket, BoardingPass, Baggage, Inspection, Claim, FlightStatusHistory, AuditLog, Gate, Terminal
from app.schemas import LoginInput, UserCreate, PassengerCreate, PassengerProfileInput, FlightCreate, CheckInInput, BaggageCreate, InspectionCreate, ClaimCreate, TicketBooking
from app.security import hash_password, verify_password, create_access_token, get_current_user, require_roles, session_revision, ROLES
from app.database_backups import MAX_BACKUP_SIZE, create_backup, restore_backup
from app.audit import record
from app.config import settings
from app.models import PassengerAccount

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Airport Management System", version="1.0.0", description="Система управления деятельностью аэропорта")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_origin.rstrip("/")] if settings.cors_origin else [],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

@app.get("/health")
def health():
    return {"status": "ok", "service": "airport-api"}

@app.post("/auth/login")
def login(data: LoginInput, db: Session = Depends(get_db)):
    revision = session_revision(db)
    user = db.scalar(select(User).where(User.login == data.login))
    if not user or not verify_password(data.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    return {"access_token": create_access_token(user, revision), "token_type": "bearer", "role": user.role, "login": user.login}

@app.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "login": user.login, "role": user.role}

@app.get("/flights")
def public_flights(db: Session = Depends(get_db), q: str | None = None, status_filter: str | None = None):
    stmt = select(Flight).order_by(Flight.scheduled_departure)
    if q:
        stmt = stmt.where((Flight.flight_no.ilike(f"%{q}%")) | (Flight.destination.ilike(f"%{q}%")))
    if status_filter:
        stmt = stmt.where(Flight.status == status_filter)
    rows = db.scalars(stmt).all()
    return [{"id": f.id, "flight_no": f.flight_no, "origin": f.origin, "destination": f.destination,
             "departure": f.scheduled_departure.isoformat(), "arrival": f.scheduled_arrival.isoformat(), "status": f.status} for f in rows]
# ============================================================
# СПРАВОЧНИКИ ДЛЯ СОЗДАНИЯ РЕЙСОВ
# ============================================================

@app.get("/airlines")
def list_airlines(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("DISPATCHER", "DB_ADMIN"))
):
    airlines = db.scalars(
        select(Airline).order_by(Airline.name)
    ).all()

    return [
        {
            "id": a.id,
            "iata_code": a.iata_code,
            "name": a.name
        }
        for a in airlines
    ]


@app.get("/airports")
def list_airports(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("DISPATCHER", "DB_ADMIN"))
):
    airports = db.scalars(
        select(Airport).order_by(Airport.city)
    ).all()

    return [
        {
            "id": a.id,
            "iata_code": a.iata_code,
            "name": a.name,
            "city": a.city,
            "timezone": a.timezone
        }
        for a in airports
    ]


@app.get("/aircraft")
def list_aircraft(
    airline_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("DISPATCHER", "DB_ADMIN"))
):
    stmt = select(Aircraft).order_by(Aircraft.model)

    if airline_id is not None:
        stmt = stmt.where(Aircraft.airline_id == airline_id)

    aircraft = db.scalars(stmt).all()

    return [
        {
            "id": a.id,
            "airline_id": a.airline_id,
            "registration_no": a.registration_no,
            "model": a.model,
            "seat_capacity": a.seat_capacity
        }
        for a in aircraft
    ]

@app.post("/flights", status_code=201)
def create_flight(
    data: FlightCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("DISPATCHER", "DB_ADMIN"))
):
    # Проверяем аэропорты
    if data.departure_airport_id == data.arrival_airport_id:
        raise HTTPException(
            status_code=422,
            detail="Аэропорты вылета и прибытия должны различаться"
        )

    departure_airport = db.get(
        Airport,
        data.departure_airport_id
    )

    arrival_airport = db.get(
        Airport,
        data.arrival_airport_id
    )

    if not departure_airport:
        raise HTTPException(404, "Аэропорт вылета не найден")

    if not arrival_airport:
        raise HTTPException(404, "Аэропорт прибытия не найден")

    # Проверяем авиакомпанию
    airline = db.get(Airline, data.airline_id)

    if not airline:
        raise HTTPException(404, "Авиакомпания не найдена")

    # Проверяем самолёт
    aircraft = db.get(Aircraft, data.aircraft_id)

    if not aircraft:
        raise HTTPException(404, "Самолёт не найден")

    # Проверяем принадлежность самолёта авиакомпании
    if aircraft.airline_id != airline.id:
        raise HTTPException(
            422,
            detail="Выбранный самолёт не принадлежит этой авиакомпании"
        )

    # Проверяем время
    if data.scheduled_arrival <= data.scheduled_departure:
        raise HTTPException(
            422,
            detail="Прибытие должно быть позже вылета"
        )

    flight = Flight(**data.model_dump())

    db.add(flight)
    db.flush()

    record(
        db,
        user.id,
        "CREATE",
        "flight",
        flight.id
    )

    db.commit()
    db.refresh(flight)

    return {
        "id": flight.id,
        "flight_no": flight.flight_no,
        "status": flight.status
    }

@app.patch("/flights/{flight_id}/status")
def update_flight_status(flight_id: int, new_status: str, db: Session = Depends(get_db), user: User = Depends(require_roles("DISPATCHER", "DB_ADMIN"))):
    allowed = {"PLANNED", "CHECKIN_OPEN", "BOARDING", "DEPARTED", "ARRIVED", "COMPLETED", "DELAYED", "CANCELLED"}
    if new_status not in allowed:
        raise HTTPException(422, "Недопустимый статус рейса")
    flight = db.get(Flight, flight_id)
    if not flight: raise HTTPException(404, "Рейс не найден")
    old = flight.status; flight.status = new_status
    db.add(FlightStatusHistory(flight_id=flight.id, changed_by_user_id=user.id, old_status=old, new_status=new_status))
    record(db, user.id, "UPDATE_STATUS", "flight", flight.id, f"{old}->{new_status}")
    db.commit()
    return {"id": flight.id, "old_status": old, "new_status": new_status}

@app.get("/passengers")
def list_passengers(db: Session = Depends(get_db), user: User = Depends(require_roles("DISPATCHER", "CHECKIN_AGENT", "SECURITY_INSPECTOR", "DB_ADMIN"))):
    return [{"id": p.id, "full_name": p.full_name, "passport_no": p.passport_no, "email": p.email, "phone": p.phone} for p in db.scalars(select(Passenger).order_by(Passenger.full_name)).all()]

@app.post("/passengers", status_code=201)
def create_passenger(data: PassengerCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("CHECKIN_AGENT", "DB_ADMIN"))):
    if db.scalar(select(Passenger).where(Passenger.passport_no == data.passport_no)):
        raise HTTPException(409, "Пассажир с таким паспортом уже существует")
    p = Passenger(**data.model_dump()); db.add(p); db.flush()
    record(db, user.id, "CREATE", "passenger", p.id); db.commit(); db.refresh(p)
    return {"id": p.id, "full_name": p.full_name}

def passenger_profile_view(passenger: Passenger | None):
    data = {
        field: getattr(passenger, field, None) or ""
        for field in PassengerProfileInput.model_fields
    }
    try:
        PassengerProfileInput.model_validate(data)
    except ValidationError:
        return {**data, "complete": False}
    return {**data, "complete": True}


@app.get("/passenger/profile")
def get_passenger_profile(response: Response, db: Session = Depends(get_db), user: User = Depends(require_roles("PASSENGER"))):
    link = db.get(PassengerAccount, user.id)
    passenger = db.get(Passenger, link.passenger_id) if link else None
    response.headers["Cache-Control"] = "no-store"
    return passenger_profile_view(passenger)


@app.put("/passenger/profile")
def save_passenger_profile(data: PassengerProfileInput, response: Response, db: Session = Depends(get_db), user: User = Depends(require_roles("PASSENGER"))):
    db.get(User, user.id, with_for_update=True)
    link = db.get(PassengerAccount, user.id)
    try:
        if link is None:
            passenger = Passenger(**data.model_dump())
            db.add(passenger)
            db.flush()
            db.add(PassengerAccount(user_id=user.id, passenger_id=passenger.id))
        else:
            passenger = db.get(Passenger, link.passenger_id, with_for_update=True)
            for field, value in data.model_dump().items():
                setattr(passenger, field, value)
        record(db, user.id, "SAVE_PASSENGER_PROFILE", "passenger", passenger.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Паспорт уже указан в другой записи. Если билет оформлен ранее, попросите администратора привязать ваш профиль.") from None
    response.headers["Cache-Control"] = "no-store"
    return passenger_profile_view(passenger)


@app.get("/tickets", summary="Список билетов с ФИО пассажира и номером рейса")
def list_tickets(db: Session = Depends(get_db), user: User = Depends(require_roles("CHECKIN_AGENT", "DB_ADMIN", "PASSENGER"))):
    stmt = (
        select(Ticket, BoardingPass.pass_code, Passenger.full_name, Flight.flight_no)
        .select_from(Ticket)
        .outerjoin(BoardingPass, BoardingPass.ticket_id == Ticket.id)
        .outerjoin(Passenger, Passenger.id == Ticket.passenger_id)
        .outerjoin(Flight, Flight.id == Ticket.flight_id)
        .order_by(Ticket.ticket_no)
    )
    if user.role == "PASSENGER":
        stmt = stmt.join(PassengerAccount, PassengerAccount.passenger_id == Ticket.passenger_id).where(PassengerAccount.user_id == user.id)
    return [{"id": t.id, "ticket_no": t.ticket_no, "passenger_id": t.passenger_id, "flight_id": t.flight_id, "seat_no": t.seat_no, "status": t.booking_status,
             "boarding_pass_code": code, "passenger_name": name, "flight_no": flight_no}
            for t, code, name, flight_no in db.execute(stmt)]


def has_departed(flight: Flight) -> bool:
    departure = flight.scheduled_departure
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)
    return departure <= datetime.now(timezone.utc)


@app.post("/tickets", status_code=201)
def book_ticket(data: TicketBooking, db: Session = Depends(get_db), user: User = Depends(require_roles("PASSENGER"))):
    profile = db.get(PassengerAccount, user.id)
    if profile is None:
        raise HTTPException(409, "Перед бронированием заполните личный кабинет")
    if data.travel_class not in {"ECONOMY", "BUSINESS"}:
        raise HTTPException(422, "Неизвестный класс обслуживания")
    flight = db.get(Flight, data.flight_id, with_for_update=True)
    if flight is None:
        raise HTTPException(404, "Рейс не найден")
    if flight.status not in {"PLANNED", "CHECKIN_OPEN"} or has_departed(flight):
        raise HTTPException(409, "Бронирование на этот рейс закрыто")
    existing = select(Ticket).where(Ticket.flight_id == flight.id, Ticket.booking_status != "CANCELLED")
    if db.scalar(existing.where(Ticket.passenger_id == profile.passenger_id)):
        raise HTTPException(409, "У вас уже есть билет на этот рейс")
    capacity = db.get(Aircraft, flight.aircraft_id).seat_capacity
    if db.scalar(select(func.count()).select_from(existing.subquery())) >= capacity:
        raise HTTPException(409, "Свободных мест нет")
    ticket = Ticket(passenger_id=profile.passenger_id, flight_id=flight.id,
                    ticket_no=f"TK-{uuid4().hex[:16].upper()}", travel_class=data.travel_class)
    db.add(ticket)
    db.flush()
    record(db, user.id, "BOOK_TICKET", "ticket", ticket.id)
    db.commit()
    return {"id": ticket.id, "ticket_no": ticket.ticket_no}

@app.get("/tickets/{ticket_id}/boarding-pass/pdf", summary="Скачать посадочный талон с QR-кодом")
def download_boarding_pass(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("PASSENGER"))):
    row = db.execute(
        select(Ticket, Passenger, Flight, BoardingPass, Airport.timezone)
        .select_from(Ticket)
        .join(Passenger, Passenger.id == Ticket.passenger_id)
        .join(PassengerAccount, PassengerAccount.passenger_id == Passenger.id)
        .join(Flight, Flight.id == Ticket.flight_id)
        .join(Airport, Airport.id == Flight.departure_airport_id)
        .join(BoardingPass, BoardingPass.ticket_id == Ticket.id)
        .where(
            PassengerAccount.user_id == user.id,
            Ticket.id == ticket_id,
            Ticket.booking_status.in_(("CHECKED_IN", "BOARDED")),
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Посадочный талон не найден")
    ticket, passenger, flight, boarding_pass, timezone_name = row
    departure = flight.scheduled_departure
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)
    try:
        departure = departure.astimezone(ZoneInfo(timezone_name))
    except ZoneInfoNotFoundError:
        departure = departure.astimezone(timezone.utc)
    offset = departure.strftime("%z")
    ensure_pdf_font()
    buffer = BytesIO()
    blue = colors.HexColor("#183653")
    normal = ParagraphStyle("PassText", fontName="AirportReport", fontSize=11, leading=16, textColor=blue)
    heading = ParagraphStyle("PassHeading", parent=normal, fontSize=22, leading=27, spaceAfter=12)
    fields = [
        ("Пассажир", passenger.full_name),
        ("Рейс", flight.flight_no),
        ("Маршрут", f"{flight.origin} → {flight.destination}"),
        ("Вылет", f"{departure:%d.%m.%Y %H:%M} (UTC{offset[:3]}:{offset[3:]})"),
        ("Место", ticket.seat_no or "—"),
        ("Билет", ticket.ticket_no),
        ("Код талона", boarding_pass.pass_code),
    ]
    details = Table(
        [[Paragraph(label, normal), Paragraph(escape(value), normal)] for label, value in fields],
        colWidths=[33 * mm, 86 * mm],
    )
    details.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.HexColor("#eef4fa"), colors.white]),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#dceaf7")),
    ]))
    qr_size = 34 * mm
    qr = Drawing(qr_size, qr_size)
    qr.hAlign = "CENTER"
    qr.add(QrCodeWidget(boarding_pass.pass_code, barWidth=qr_size, barHeight=qr_size, barBorder=4))
    SimpleDocTemplate(
        buffer, pagesize=A5, leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=16 * mm, bottomMargin=12 * mm,
    ).build([Paragraph("Посадочный талон", heading), details, Spacer(1, 5 * mm), qr])
    return Response(
        buffer.getvalue(), media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="boarding-pass-{ticket.id}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@app.post("/check-in")
def check_in(data: CheckInInput, db: Session = Depends(get_db), user: User = Depends(require_roles("CHECKIN_AGENT", "DB_ADMIN", "PASSENGER"))):
    ticket = db.get(Ticket, data.ticket_id, with_for_update=True)
    if not ticket: raise HTTPException(404, "Билет не найден")
    if user.role == "PASSENGER":
        profile = db.get(PassengerAccount, user.id)
        if profile is None or profile.passenger_id != ticket.passenger_id:
            raise HTTPException(404, "Билет не найден")
        if not passenger_profile_view(db.get(Passenger, profile.passenger_id))["complete"]:
            raise HTTPException(422, "Перед онлайн-регистрацией заполните ФИО, почту, телефон и паспорт в личном кабинете")
        flight = db.get(Flight, ticket.flight_id, with_for_update=True)
        if flight is None or flight.status != "CHECKIN_OPEN" or has_departed(flight):
            raise HTTPException(409, "Онлайн-регистрация на этот рейс закрыта")
    if ticket.booking_status != "BOOKED": raise HTTPException(409, "Билет уже обработан")
    seat = data.seat_no.strip().upper()
    if not seat:
        raise HTTPException(422, "Укажите место")
    if db.scalar(select(Ticket).where(Ticket.flight_id == ticket.flight_id, func.upper(Ticket.seat_no) == seat, Ticket.id != ticket.id)):
        raise HTTPException(409, "Место уже занято")
    ticket.seat_no = seat; ticket.booking_status = "CHECKED_IN"
    bp = BoardingPass(ticket_id=ticket.id, pass_code=f"BP-{ticket.id}-{int(datetime.now().timestamp())}")
    db.add(bp); record(db, user.id, "CHECK_IN", "ticket", ticket.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Место уже занято или билет уже обработан") from None
    db.refresh(bp)
    return {"ticket_id": ticket.id, "boarding_pass_code": bp.pass_code, "seat_no": ticket.seat_no}

@app.post("/baggage", status_code=201)
def add_baggage(data: BaggageCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("CHECKIN_AGENT", "DB_ADMIN"))):
    if not db.get(Ticket, data.ticket_id): raise HTTPException(404, "Билет не найден")
    if db.scalar(select(Baggage).where(Baggage.tag_no == data.tag_no)): raise HTTPException(409, "Бирка уже используется")
    b = Baggage(**data.model_dump()); db.add(b); db.flush()
    record(db, user.id, "CREATE", "baggage", b.id); db.commit()
    return {"id": b.id, "tag_no": b.tag_no, "status": b.status}

@app.get("/baggage", summary="Список багажа с номерами бирок и билетов")
def list_baggage(db: Session = Depends(get_db), user: User = Depends(require_roles("CHECKIN_AGENT", "PASSENGER", "DB_ADMIN"))):
    stmt = select(Baggage, Ticket.ticket_no).join(Ticket, Baggage.ticket_id == Ticket.id).order_by(Baggage.tag_no)
    if user.role == "PASSENGER":
        stmt = stmt.join(
            PassengerAccount, PassengerAccount.passenger_id == Ticket.passenger_id
        ).where(PassengerAccount.user_id == user.id)
    return [{"id": b.id, "ticket_id": b.ticket_id, "ticket_no": ticket_no, "tag_no": b.tag_no,
             "weight_kg": float(b.weight_kg), "status": b.status} for b, ticket_no in db.execute(stmt)]

@app.post("/inspections", status_code=201)
def create_inspection(data: InspectionCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("SECURITY_INSPECTOR", "DB_ADMIN"))):
    if data.result not in {"PASSED", "REJECTED", "SECONDARY_CHECK"}:
        raise HTTPException(422, "Недопустимый результат досмотра")
    if db.get(Passenger, data.passenger_id) is None:
        raise HTTPException(404, "Пассажир не найден")
    if db.get(Flight, data.flight_id) is None:
        raise HTTPException(404, "Рейс не найден")
    inspection = Inspection(**data.model_dump(), inspector_user_id=user.id)
    db.add(inspection); db.flush(); record(db, user.id, "INSPECTION", "passenger", data.passenger_id)
    db.commit(); db.refresh(inspection)
    return {"id": inspection.id, "result": inspection.result}

@app.get("/inspections")
def list_inspections(db: Session = Depends(get_db), user: User = Depends(require_roles("SECURITY_INSPECTOR", "DB_ADMIN"))):
    return [
        {
            "id": inspection.id,
            "passenger_id": inspection.passenger_id,
            "flight_id": inspection.flight_id,
            "result": inspection.result,
            "checked_at": inspection.checked_at.isoformat(),
            "notes": inspection.notes,
            "can_delete": user.role == "DB_ADMIN" or inspection.inspector_user_id == user.id,
        }
        for inspection in db.scalars(select(Inspection)).all()
    ]

@app.delete("/inspections/{inspection_id}", status_code=204)
def delete_inspection(inspection_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("SECURITY_INSPECTOR", "DB_ADMIN"))):
    inspection = db.get(Inspection, inspection_id, with_for_update=True)
    if inspection is None:
        raise HTTPException(404, "Запись досмотра не найдена")
    if user.role != "DB_ADMIN" and inspection.inspector_user_id != user.id:
        raise HTTPException(403, "Инспектор может удалять только свои записи")

    record(db, user.id, "DELETE", "inspection", inspection_id)
    db.delete(inspection)
    db.commit()

@app.post("/claims", status_code=201)
def create_claim(data: ClaimCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("CHECKIN_AGENT", "PASSENGER", "DB_ADMIN"))):
    if data.claim_type not in {"LOST", "DAMAGED", "DELAYED"}: raise HTTPException(422, "Недопустимый тип претензии")
    stmt = select(Baggage).where(Baggage.id == data.baggage_id)
    if user.role == "PASSENGER":
        stmt = stmt.join(Ticket, Baggage.ticket_id == Ticket.id).join(
            PassengerAccount, PassengerAccount.passenger_id == Ticket.passenger_id
        ).where(PassengerAccount.user_id == user.id)
    if db.scalar(stmt) is None:
        raise HTTPException(404, "Багаж не найден")
    claim = Claim(**data.model_dump()); db.add(claim); db.flush()
    record(db, user.id, "CREATE_CLAIM", "claim", claim.id); db.commit()
    return {"id": claim.id, "status": claim.status}

@app.get("/claims")
def list_claims(db: Session = Depends(get_db), user: User = Depends(require_roles("CHECKIN_AGENT", "PASSENGER", "DB_ADMIN"))):
    stmt = select(Claim)
    if user.role == "PASSENGER":
        stmt = stmt.join(Baggage, Claim.baggage_id == Baggage.id).join(
            Ticket, Baggage.ticket_id == Ticket.id
        ).join(PassengerAccount, PassengerAccount.passenger_id == Ticket.passenger_id).where(
            PassengerAccount.user_id == user.id
        )
    return [{"id": c.id, "baggage_id": c.baggage_id, "type": c.claim_type, "description": c.description, "status": c.status, "compensation": float(c.compensation)} for c in db.scalars(stmt).all()]

@app.patch("/claims/{claim_id}")
def update_claim(claim_id: int, new_status: str, compensation: float = 0, db: Session = Depends(get_db), user: User = Depends(require_roles("CHECKIN_AGENT", "DB_ADMIN"))):
    if new_status not in {"REVIEW", "APPROVED", "REJECTED", "PAID"} or compensation < 0: raise HTTPException(422, "Некорректные параметры претензии")
    c = db.get(Claim, claim_id)
    if not c: raise HTTPException(404, "Претензия не найдена")
    c.status = new_status; c.compensation = compensation
    record(db, user.id, "UPDATE_CLAIM", "claim", c.id); db.commit()
    return {"id": c.id, "status": c.status, "compensation": float(c.compensation)}

@app.get("/reports/summary")
def report_summary(db: Session = Depends(get_db), user: User = Depends(require_roles("DISPATCHER", "CHECKIN_AGENT", "SECURITY_INSPECTOR", "DB_ADMIN"))):
    return {"flights": db.scalar(select(func.count()).select_from(Flight)) or 0,
            "passengers": db.scalar(select(func.count()).select_from(Passenger)) or 0,
            "baggage": db.scalar(select(func.count()).select_from(Baggage)) or 0,
            "claims": db.scalar(select(func.count()).select_from(Claim)) or 0}

def ensure_pdf_font():
    if "AirportReport" not in pdfmetrics.getRegisteredFontNames():
        font_paths = [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf",
        ]
        font_path = next((path for path in font_paths if path.is_file()), None)
        if font_path is None:
            raise HTTPException(500, "Не найден кириллический шрифт для PDF")
        pdfmetrics.registerFont(TTFont("AirportReport", str(font_path)))


@app.get("/reports/pdf")
def download_report_pdf(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(
        "DISPATCHER",
        "CHECKIN_AGENT",
        "SECURITY_INSPECTOR",
        "DB_ADMIN"
    ))
):
    ensure_pdf_font()
    flight_status_labels = {
        "PLANNED": "По расписанию",
        "CHECKIN_OPEN": "Регистрация",
        "BOARDING": "Посадка",
        "DEPARTED": "Вылетел",
        "ARRIVED": "Прибыл",
        "COMPLETED": "Завершён",
        "DELAYED": "Задержан",
        "CANCELLED": "Отменён",
    }

    # Получаем общую статистику
    stats = {
        "Рейсы": db.scalar(
            select(func.count()).select_from(Flight)
        ) or 0,

        "Пассажиры": db.scalar(
            select(func.count()).select_from(Passenger)
        ) or 0,

        "Багаж": db.scalar(
            select(func.count()).select_from(Baggage)
        ) or 0,

        "Претензии": db.scalar(
            select(func.count()).select_from(Claim)
        ) or 0,

        "Авиакомпании": db.scalar(
            select(func.count()).select_from(Airline)
        ) or 0,

        "Самолёты": db.scalar(
            select(func.count()).select_from(Aircraft)
        ) or 0,
    }

    # Получаем количество рейсов по статусам
    status_rows = db.execute(
        select(Flight.status, func.count())
        .group_by(Flight.status)
        .order_by(Flight.status)
    ).all()

    # Получаем список рейсов
    flights = db.scalars(
        select(Flight).order_by(Flight.scheduled_departure)
    ).all()

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "RussianTitle",
        parent=styles["Title"],
        fontName="AirportReport",
        fontSize=18,
        alignment=TA_CENTER,
        spaceAfter=12,
        textColor=colors.HexColor("#122641"),
    )

    normal_style = ParagraphStyle(
        "RussianNormal",
        parent=styles["Normal"],
        fontName="AirportReport",
        fontSize=9,
        leading=13,
    )

    heading_style = ParagraphStyle(
        "RussianHeading",
        parent=styles["Heading2"],
        fontName="AirportReport",
        textColor=colors.HexColor("#122641"),
        keepWithNext=True,
    )

    cell_style = ParagraphStyle(
        "RussianCell",
        parent=normal_style,
        fontSize=7,
        leading=9,
    )

    elements = []

    elements.append(
        Paragraph("ОТЧЁТ О РАБОТЕ АЭРОПОРТА", title_style)
    )

    generated_at = datetime.now(timezone.utc).astimezone()

    elements.append(
        Paragraph(
            f"Дата формирования: "
            f"{generated_at.strftime('%d.%m.%Y %H:%M')}",
            normal_style
        )
    )

    elements.append(Spacer(1, 8 * mm))

    # Общая статистика
    stats_heading = Paragraph("1. Общая статистика", heading_style)

    stats_data = [["Показатель", "Количество"]]

    for name, value in stats.items():
        stats_data.append([name, str(value)])

    stats_table = Table(
        stats_data,
        colWidths=[77 * mm, 45 * mm],
        repeatRows=1,
        hAlign="LEFT",
    )

    stats_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "AirportReport"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#26364a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef4fa")]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#cfdeed")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    status_heading = Paragraph("2. Рейсы по статусам", heading_style)

    status_data = [["Статус", "Количество"]]

    for flight_status, count in status_rows:
        status_data.append([flight_status_labels.get(flight_status, flight_status), str(count)])

    if not status_rows:
        status_data.append(["Нет данных", "0"])

    status_table = Table(
        status_data, colWidths=[77 * mm, 45 * mm], repeatRows=1, hAlign="LEFT"
    )

    status_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "AirportReport"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#26364a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef4fa")]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#cfdeed")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    elements.append(Table(
        [[[stats_heading, stats_table], [status_heading, status_table]]],
        colWidths=[126 * mm, 126 * mm],
        hAlign="LEFT",
        style=[
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ],
    ))
    elements.append(Spacer(1, 6 * mm))

    # Список рейсов
    elements.append(
        Paragraph("3. Список рейсов", heading_style)
    )

    flight_data = [[
        "№",
        "Рейс",
        "Направление",
        "Вылет",
        "Прибытие",
        "Статус"
    ]]

    for flight in flights:
        departure = flight.scheduled_departure
        arrival = flight.scheduled_arrival

        flight_data.append([
            str(flight.id),
            Paragraph(escape(flight.flight_no or ""), cell_style),
            Paragraph(
                escape(
                    f"{flight.origin or ''} → "
                    f"{flight.destination or ''}"
                ),
                cell_style
            ),
            departure.strftime("%d.%m.%Y %H:%M"),
            arrival.strftime("%d.%m.%Y %H:%M"),
            Paragraph(escape(flight_status_labels.get(flight.status, flight.status or "")), cell_style),
        ])

    if not flights:
        flight_data.append(["—", "Нет рейсов", "—", "—", "—", "—"])

    flight_table = Table(
        flight_data,
        colWidths=[
            15 * mm,
            25 * mm,
            80 * mm,
            42 * mm,
            42 * mm,
            49 * mm,
        ],
        repeatRows=1,
        hAlign="LEFT",
    )

    flight_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "AirportReport"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#26364a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef4fa")]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#cfdeed")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    elements.append(flight_table)

    document.build(elements)

    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
                'attachment; filename="airport_report.pdf"'
        }
    )

@app.post("/admin/database/backup")
def download_backup(db: Session = Depends(get_db), user: User = Depends(require_roles("DB_ADMIN"))):
    archive, filename = create_backup(db, user)
    return Response(
        archive, media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@app.post("/admin/database/restore", status_code=204)
async def upload_backup(request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles("DB_ADMIN"))):
    archive = bytearray()
    async for chunk in request.stream():
        if len(archive) + len(chunk) > MAX_BACKUP_SIZE:
            raise HTTPException(413, "Размер копии превышает 12 МБ")
        archive.extend(chunk)
    await run_in_threadpool(restore_backup, db, user, bytes(archive))


@app.get("/admin/users")
def admin_users(db: Session = Depends(get_db), user: User = Depends(require_roles("DB_ADMIN"))):
    return [{"id": u.id, "login": u.login, "role": u.role, "is_active": u.is_active} for u in db.scalars(select(User)).all()]

@app.post("/admin/users", status_code=201)
def create_user(data: UserCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("DB_ADMIN"))):
    if data.role not in ROLES: raise HTTPException(422, "Неизвестная роль")
    if db.scalar(select(User).where(User.login == data.login)): raise HTTPException(409, "Логин уже занят")
    if data.passenger_id is not None:
        if data.role != "PASSENGER":
            raise HTTPException(422, "Профиль пассажира можно привязать только к роли «Пассажир»")
        if db.get(Passenger, data.passenger_id) is None:
            raise HTTPException(404, "Пассажир не найден")
    new_user = User(login=data.login, password_hash=hash_password(data.password), role=data.role)
    try:
        db.add(new_user)
        db.flush()
        if data.passenger_id is not None:
            db.add(PassengerAccount(user_id=new_user.id, passenger_id=data.passenger_id))
        record(db, user.id, "CREATE_USER", "user", new_user.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Логин или профиль пассажира уже занят") from None
    return {"id": new_user.id, "login": new_user.login, "role": new_user.role}

@app.delete("/admin/users/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("DB_ADMIN"))):
    if user_id == user.id:
        raise HTTPException(409, "Нельзя удалить собственную учётную запись")
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "Пользователь не найден")
    try:
        db.delete(target)
        db.flush()
        record(db, user.id, "DELETE", "user", user_id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "У пользователя есть связанные записи. Его можно отключить.") from None


@app.patch("/admin/users/{user_id}/passenger")
def link_passenger_account(
    user_id: int,
    passenger_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("DB_ADMIN")),
):
    target = db.get(User, user_id, with_for_update=True)
    if target is None or target.role != "PASSENGER":
        raise HTTPException(404, "Учётная запись пассажира не найдена")
    if db.get(Passenger, passenger_id) is None:
        raise HTTPException(404, "Пассажир не найден")
    link = db.get(PassengerAccount, user_id)
    if link is not None and link.passenger_id == passenger_id:
        return {"passenger_id": passenger_id}
    if link is None:
        db.add(PassengerAccount(user_id=user_id, passenger_id=passenger_id))
    else:
        link.passenger_id = passenger_id
    record(db, user.id, "LINK_PASSENGER", "user", user_id, f"passenger_id={passenger_id}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Профиль уже привязан к другой учётной записи") from None
    return {"passenger_id": passenger_id}


@app.patch("/admin/users/{user_id}/active")
def set_user_active(user_id: int, active: bool, db: Session = Depends(get_db), user: User = Depends(require_roles("DB_ADMIN"))):
    if user_id == user.id and not active:
        raise HTTPException(409, "Нельзя отключить собственную учётную запись")
    target = db.get(User, user_id)
    if not target: raise HTTPException(404, "Пользователь не найден")
    target.is_active = active; record(db, user.id, "SET_USER_ACTIVE", "user", target.id); db.commit()
    return {"id": target.id, "is_active": target.is_active}

@app.get("/admin/audit")
def audit(db: Session = Depends(get_db), user: User = Depends(require_roles("DB_ADMIN"))):
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "entity": a.entity, "record_id": a.record_id, "created_at": a.created_at.isoformat()} for a in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(500)).all()]
