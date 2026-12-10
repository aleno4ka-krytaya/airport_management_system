from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, EmailStr, field_validator

class LoginInput(BaseModel):
    login: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=8, max_length=128)

class UserCreate(BaseModel):
    login: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=8, max_length=128)
    role: str
    passenger_id: int | None = Field(default=None, gt=0)

class PassengerCreate(BaseModel):
    full_name: str = Field(min_length=3, max_length=160)
    passport_no: str = Field(min_length=5, max_length=30)
    email: EmailStr | None = None
    phone: str | None = None


class PassengerProfileInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(min_length=3, max_length=160)
    email: EmailStr = Field(max_length=120)
    phone: str = Field(min_length=7, max_length=30, pattern=r"^\+?[0-9() .-]+$")
    passport_no: str = Field(min_length=5, max_length=30)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        if not 7 <= sum(char.isdigit() for char in value) <= 15:
            raise ValueError("Укажите телефон с 7–15 цифрами")
        return value

class FlightCreate(BaseModel):
    airline_id: int
    aircraft_id: int
    departure_airport_id: int
    arrival_airport_id: int
    flight_no: str = Field(min_length=2, max_length=10)
    origin: str = Field(min_length=2, max_length=80)
    destination: str = Field(min_length=2, max_length=80)
    scheduled_departure: datetime
    scheduled_arrival: datetime

class TicketBooking(BaseModel):
    flight_id: int = Field(gt=0)
    travel_class: str = "ECONOMY"


class CheckInInput(BaseModel):
    ticket_id: int
    seat_no: str = Field(min_length=1, max_length=5)

class BaggageCreate(BaseModel):
    ticket_id: int
    tag_no: str = Field(min_length=3, max_length=30)
    weight_kg: float = Field(gt=0, le=100)

class InspectionCreate(BaseModel):
    passenger_id: int
    flight_id: int
    result: str
    notes: str | None = None

class ClaimCreate(BaseModel):
    baggage_id: int
    claim_type: str
    description: str = Field(min_length=5, max_length=2000)

class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)
