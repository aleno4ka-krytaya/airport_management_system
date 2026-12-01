from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "sqlite:///./airport.db"
    jwt_secret: str = "development-secret-change-me"
    access_token_minutes: int = 60
    admin_password: str = "12345678"
    cors_origin: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
