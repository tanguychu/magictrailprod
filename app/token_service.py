from datetime import datetime, timedelta, timezone
from typing import Any, Dict
import logging

from .storage import storage
from .strava_client import strava

logger = logging.getLogger("myapp")

# Marge avant expiration au-delà de laquelle on rafraîchit préventivement
REFRESH_MARGIN = timedelta(minutes=5)


def _parse_expires_at(value: Any) -> datetime:
    """Parse le expires_at renvoyé par Supabase (ISO 8601, éventuellement suffixé Z)."""
    if isinstance(value, datetime):
        return value
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


async def ensure_fresh_token(integration: Dict[str, Any]) -> str:
    """Retourne un access_token valide pour cette intégration.

    Rafraîchit et persiste les tokens si l'access_token expire bientôt.
    """
    expires_at = _parse_expires_at(integration.get("expires_at"))

    if expires_at - REFRESH_MARGIN > datetime.now(timezone.utc):
        return integration["access_token"]

    logger.info(
        "Refresh du token pour l'athlète %s", integration.get("external_user_id")
    )
    tokens = await strava.refresh_tokens(integration["refresh_token"])
    storage.update_tokens(integration["id"], tokens)
    return tokens["access_token"]
