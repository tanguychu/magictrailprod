from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import logging

import httpx

from .config import settings

logger = logging.getLogger("myapp")


class StravaClient:
    """Client minimal pour l'API Strava.

    Responsable :
    - des flux OAuth (URL d'autorisation, échange de code, refresh),
    - des appels API de lecture (athlète, activités),
    - de la gestion de la souscription webhook.
    """

    AUTH_URL = "https://www.strava.com/oauth/authorize"
    TOKEN_URL = "https://www.strava.com/oauth/token"
    API_BASE_URL = "https://www.strava.com/api/v3"
    SUBSCRIPTION_URL = "https://www.strava.com/api/v3/push_subscriptions"

    def __init__(self, client_id: str, client_secret: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret

    # -------------------------------------------------------------------------
    # Helpers HTTP
    # -------------------------------------------------------------------------
    def _get_headers(self, access_token: str) -> Dict[str, str]:
        return {"Authorization": f"Bearer {access_token}"}

    async def _http_get(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url, headers=headers, params=params)
        response.raise_for_status()
        return response.json()

    # -------------------------------------------------------------------------
    # Authentification
    # -------------------------------------------------------------------------
    def get_authorization_url(self) -> str:
        """Construit l'URL Strava où rediriger l'utilisateur pour l'appareillage."""
        scopes = "activity:read_all,profile:read_all"
        return (
            f"{self.AUTH_URL}?client_id={self.client_id}"
            f"&response_type=code&redirect_uri={settings.redirect_uri}"
            f"&approval_prompt=auto&scope={scopes}"
        )

    async def exchange_code(self, auth_code: str) -> Dict[str, Any]:
        """Échange le code d'autorisation contre des tokens.

        Returns:
            Dict avec access_token, refresh_token, expires_at (datetime UTC)
            et athlete (profil sommaire renvoyé par Strava).
        """
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                self.TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": auth_code,
                    "grant_type": "authorization_code",
                },
            )
        response.raise_for_status()
        data = response.json()

        return {
            "access_token": data.get("access_token"),
            "refresh_token": data.get("refresh_token"),
            "expires_at": datetime.fromtimestamp(data.get("expires_at"), tz=timezone.utc),
            "athlete": data.get("athlete") or {},
        }

    async def refresh_tokens(self, refresh_token: str) -> Dict[str, Any]:
        """Rafraîchit un access_token expiré à partir du refresh_token."""
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                self.TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
            )
        response.raise_for_status()
        data = response.json()

        return {
            "access_token": data.get("access_token"),
            "refresh_token": data.get("refresh_token"),
            "expires_at": datetime.fromtimestamp(data.get("expires_at"), tz=timezone.utc),
        }

    # -------------------------------------------------------------------------
    # Lecture de données (les appels qui comptent comme du traffic API)
    # -------------------------------------------------------------------------
    async def get_athlete(self, access_token: str) -> Dict[str, Any]:
        """Récupère le profil de l'athlète authentifié."""
        url = f"{self.API_BASE_URL}/athlete"
        return await self._http_get(url, headers=self._get_headers(access_token))

    async def get_activity(self, access_token: str, activity_id: str) -> Dict[str, Any]:
        """Récupère le détail d'une activité."""
        url = f"{self.API_BASE_URL}/activities/{activity_id}"
        return await self._http_get(
            url,
            headers=self._get_headers(access_token),
            params={"include_all_efforts": False},
        )

    async def list_activities(
        self, access_token: str, per_page: int = 5, page: int = 1
    ) -> List[Dict[str, Any]]:
        """Récupère les dernières activités de l'athlète."""
        url = f"{self.API_BASE_URL}/athlete/activities"
        return await self._http_get(
            url,
            headers=self._get_headers(access_token),
            params={"per_page": per_page, "page": page},
        )

    # -------------------------------------------------------------------------
    # Souscription webhook
    # -------------------------------------------------------------------------
    async def view_subscription(self) -> Any:
        """Liste les souscriptions webhook actives pour cette application."""
        return await self._http_get(
            self.SUBSCRIPTION_URL,
            params={"client_id": self.client_id, "client_secret": self.client_secret},
        )

    async def create_subscription(self, callback_url: str, verify_token: str) -> Any:
        """Crée la souscription webhook (Strava appelle GET callback_url pour valider)."""
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                self.SUBSCRIPTION_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "callback_url": callback_url,
                    "verify_token": verify_token,
                },
            )
        response.raise_for_status()
        return response.json()

    async def delete_subscription(self, subscription_id: str) -> bool:
        """Supprime une souscription webhook."""
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.delete(
                f"{self.SUBSCRIPTION_URL}/{subscription_id}",
                params={"client_id": self.client_id, "client_secret": self.client_secret},
            )
        return response.status_code == 204


strava = StravaClient(settings.STRAVA_CLIENT_ID, settings.STRAVA_CLIENT_SECRET)
