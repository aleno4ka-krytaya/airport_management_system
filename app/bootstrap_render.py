"""Initialize a fresh Render database and create its first administrator."""

import os
from pathlib import Path

import psycopg

from app.config import settings
from app.security import hash_password


def main():
    if "DATABASE_URL" not in os.environ or not settings.database_url.startswith(
        ("postgresql://", "postgres://")
    ):
        raise RuntimeError("Set DATABASE_URL to the Render Postgres connection string.")

    password = os.environ.get("ADMIN_PASSWORD", "")
    if not 16 <= len(password) <= 128:
        raise RuntimeError("Set ADMIN_PASSWORD to a unique password of 16–128 characters.")
    if settings.jwt_secret == "development-secret-change-me" or len(settings.jwt_secret) < 32:
        raise RuntimeError("Set JWT_SECRET to a generated secret of at least 32 characters.")

    sql_dir = Path(__file__).resolve().parents[1] / "database"
    with psycopg.connect(settings.database_url, autocommit=True) as connection:
        with connection.transaction():
            connection.execute("SELECT pg_advisory_xact_lock(28460103)")
            for filename in ("01_schema.sql", "02_logic.sql", "03_sample_data.sql"):
                connection.execute((sql_dir / filename).read_text(encoding="utf-8"))
            connection.execute(
                """
                INSERT INTO system_users (login, password_hash, role)
                VALUES ('admin', %s, 'DB_ADMIN')
                ON CONFLICT (login) DO NOTHING
                """,
                (hash_password(password),),
            )
        if os.environ.get("LOAD_DEMO_DATA") == "1":
            connection.execute((sql_dir / "04_domestic_demo.sql").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
    os.execvp("uvicorn", [
        "uvicorn", "app.main:app", "--host", "0.0.0.0",
        "--port", os.environ.get("PORT", "10000"),
    ])
