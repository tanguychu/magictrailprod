import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
import logging

from supabase import Client, create_client

from .config import settings

logger = logging.getLogger("myapp")

PROVIDER = "strava"


class Storage:
    """Accès Supabase, calqué sur le schéma existant (tables users + integrations).

    On ne stocke aucune donnée d'activité : uniquement les tokens OAuth
    nécessaires pour rappeler l'API Strava.
    """

    def __init__(self) -> None:
        self._client: Optional[Client] = None

    @property
    def client(self) -> Client:
        if self._client is None:
            self._client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        return self._client

    # -------------------------------------------------------------------------
    # Users
    # -------------------------------------------------------------------------
    def get_or_create_user(self, athlete: Dict[str, Any]) -> str:
        """Retrouve (ou crée) le user associé à un athlète Strava.

        Strava ne fournit pas l'email via l'API : on utilise un email
        de la forme strava_{athlete_id}@placeholder.local, ce qui rend
        aussi la recherche idempotente.
        """
        athlete_id = str(athlete.get("id"))
        email = f"strava_{athlete_id}@placeholder.local"

        existing = (
            self.client.table("users").select("id").eq("email", email).execute()
        )
        if existing.data:
            return existing.data[0]["id"]

        user_id = str(uuid.uuid4())
        self.client.table("users").insert(
            {
                "id": user_id,
                "email": email,
                "first_name": athlete.get("firstname"),
                "last_name": athlete.get("lastname"),
            }
        ).execute()
        logger.info("User créé pour l'athlète Strava %s", athlete_id)
        return user_id

    # -------------------------------------------------------------------------
    # Integrations
    # -------------------------------------------------------------------------
    def upsert_integration(self, user_id: str, athlete_id: str, tokens: Dict[str, Any]) -> None:
        """Crée ou met à jour l'intégration Strava d'un user (unique user_id+provider)."""
        row = {
            "user_id": user_id,
            "provider": PROVIDER,
            "external_user_id": athlete_id,
            "access_token": tokens["access_token"],
            "refresh_token": tokens["refresh_token"],
            "expires_at": tokens["expires_at"].isoformat(),
            "connected_at": datetime.utcnow().isoformat() + "+00:00",
        }
        self.client.table("integrations").upsert(
            row, on_conflict="user_id,provider"
        ).execute()

    def update_tokens(self, integration_id: str, tokens: Dict[str, Any]) -> None:
        """Persiste un nouveau jeu de tokens après refresh."""
        self.client.table("integrations").update(
            {
                "access_token": tokens["access_token"],
                "refresh_token": tokens["refresh_token"],
                "expires_at": tokens["expires_at"].isoformat(),
            }
        ).eq("id", integration_id).execute()

    def get_integration_by_athlete(self, athlete_id: str) -> Optional[Dict[str, Any]]:
        """Retrouve une intégration à partir de l'id d'athlète Strava (owner_id des webhooks)."""
        result = (
            self.client.table("integrations")
            .select("*")
            .eq("provider", PROVIDER)
            .eq("external_user_id", athlete_id)
            .execute()
        )
        return result.data[0] if result.data else None

    def list_integrations(self) -> List[Dict[str, Any]]:
        """Liste toutes les intégrations Strava (pour le polling)."""
        result = (
            self.client.table("integrations")
            .select("*")
            .eq("provider", PROVIDER)
            .execute()
        )
        return result.data or []

    def delete_integration(self, athlete_id: str) -> None:
        """Supprime l'intégration d'un athlète (désautorisation côté Strava)."""
        self.client.table("integrations").delete().eq("provider", PROVIDER).eq(
            "external_user_id", athlete_id
        ).execute()
        logger.info("Intégration supprimée pour l'athlète %s", athlete_id)


storage = Storage()
