import asyncio
import logging

from .config import settings
from .storage import storage
from .strava_client import strava
from .token_service import ensure_fresh_token

logger = logging.getLogger("myapp")


async def poll_once() -> None:
    """
    Un tour de polling : pour chaque athlète appareillé, on rappelle l'API
    Strava (dernières activités). Génère un traffic API régulier même en
    l'absence de nouvelles activités, en restant loin des rate limits.
    """
    integrations = storage.list_integrations()
    logger.info("Polling: %d athlète(s) appareillé(s)", len(integrations))

    for integration in integrations:
        athlete_id = integration.get("external_user_id")
        try:
            access_token = await ensure_fresh_token(integration)
            activities = await strava.list_activities(access_token, per_page=5)
            logger.info(
                "Polling athlète %s: %d activité(s) récente(s)",
                athlete_id,
                len(activities),
            )
        except Exception as e:
            logger.error("Erreur polling pour l'athlète %s: %s", athlete_id, str(e))

        # On espace les appels pour rester doux avec l'API
        await asyncio.sleep(2)


async def polling_loop() -> None:
    """Boucle de polling démarrée au lancement de l'application."""
    interval = settings.POLL_INTERVAL_MINUTES
    if interval <= 0:
        logger.info("Polling désactivé (POLL_INTERVAL_MINUTES=0)")
        return

    logger.info("Polling activé, intervalle: %d minute(s)", interval)
    while True:
        try:
            await poll_once()
        except Exception as e:
            logger.error("Erreur dans la boucle de polling: %s", str(e))
        await asyncio.sleep(interval * 60)
