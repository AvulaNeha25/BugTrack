from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:///./bugtrack.db"
    jwt_secret: SecretStr | None = Field(default=None, min_length=32)
    jwt_expire_minutes: int = Field(default=30, gt=0)


settings = Settings()
