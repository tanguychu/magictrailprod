import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Configuration centralisée, lue depuis les variables d'environnement."""

    STRAVA_CLIENT_ID: str = os.getenv("STRAVA_CLIENT_ID", "")
    STRAVA_CLIENT_SECRET: str = os.getenv("STRAVA_CLIENT_SECRET", "")
    STRAVA_VERIFY_TOKEN: str = os.getenv("STRAVA_VERIFY_TOKEN", "good")

    # URL publique du service (ex: https://mon-service.onrender.com), sans slash final
    BASE_URL: str = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")

    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "")

    # Intervalle du polling en minutes (0 = désactivé)
    POLL_INTERVAL_MINUTES: int = int(os.getenv("POLL_INTERVAL_MINUTES", "360"))

    @property
    def redirect_uri(self) -> str:
        return f"{self.BASE_URL}/strava/callback"

    @property
    def webhook_callback_url(self) -> str:
        return f"{self.BASE_URL}/strava/webhook"


settings = Settings()
