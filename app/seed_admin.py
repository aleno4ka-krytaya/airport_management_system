
from app.database import Base, engine, SessionLocal
from app.models import User
from app.security import hash_password
from app.config import settings

Base.metadata.create_all(bind=engine)

users = [
    {
        "login": "admin",
        "password": settings.admin_password,
        "role": "DB_ADMIN",
    },
    {
        "login": "dispatcher",
        "password": "Dispatch123!",
        "role": "DISPATCHER",
    },
    {
        "login": "checkin",
        "password": "Checkin123!",
        "role": "CHECKIN_AGENT",
    },
    {
        "login": "security",
        "password": "Security123!",
        "role": "SECURITY_INSPECTOR",
    },
    {
        "login": "passenger",
        "password": "Passenger123!",
        "role": "PASSENGER",
    },
]

with SessionLocal() as db:
    for item in users:
        existing_user = db.query(User).filter_by(
            login=item["login"]
        ).first()

        if not existing_user:
            user = User(
                login=item["login"],
                password_hash=hash_password(item["password"]),
                role=item["role"],
                is_active=True,
            )
            db.add(user)
            print(f"Создан пользователь: {item['login']} ({item['role']})")
        else:
            print(f"Уже существует: {item['login']}")

    db.commit()

print("Все тестовые учетные записи проверены.")
