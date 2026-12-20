from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    redis_url: str
    app_timezone: str = "Europe/Brussels"
    storage_dir: str = "/data/storage"

    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    tiktok_redirect_uri: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
