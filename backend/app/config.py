from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    redis_url: str
    app_timezone: str = "Europe/Brussels"
    storage_dir: str = "/data/storage"

    # Sécurité de l'application
    app_password: str = ""          # mot de passe pour ouvrir AutoClip
    secret_key: str = ""            # vide = généré automatiquement et conservé dans le stockage
    public_base_url: str = "http://localhost:5180"  # adresse du site (utile pour le retour TikTok)

    # TikTok (https://developers.tiktok.com → ton application)
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    tiktok_redirect_uri: str = ""   # ex. https://xxxx.trycloudflare.com/api/tiktok/callback
    tiktok_scopes: str = "user.info.basic,video.publish,video.upload"
    tiktok_api_base: str = "https://open.tiktokapis.com"
    tiktok_auth_url: str = "https://www.tiktok.com/v2/auth/authorize/"

    @property
    def tiktok_configured(self) -> bool:
        return bool(self.tiktok_client_key and self.tiktok_client_secret and self.tiktok_redirect_uri)


@lru_cache
def get_settings() -> Settings:
    return Settings()
