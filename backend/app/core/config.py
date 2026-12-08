from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./queueless.db"
    secret_key: str = "local-development-key-change-me"
    cors_origins: list[str] = ["http://localhost:5173"]
    environment: str = "development"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.environment == "production":
            if len(self.secret_key) < 32 or self.secret_key == "local-development-key-change-me":
                raise ValueError("Production SECRET_KEY must contain at least 32 characters")
            if self.database_url.startswith("sqlite"):
                raise ValueError("Production requires a persistent PostgreSQL DATABASE_URL")
        return self


settings = Settings()
