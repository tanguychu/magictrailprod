from typing import Any, Dict
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

from .config import settings
from .storage import storage
from .strava_client import strava
from .token_service import ensure_fresh_token

logger = logging.getLogger("myapp")

router = APIRouter(prefix="/strava", tags=["Strava"])


# -------------------------------
# OAuth2
# -------------------------------
@router.get("/authorize")
def authorize() -> RedirectResponse:
    """
    Redirige l'utilisateur vers Strava pour autoriser l'accès OAuth2.
    C'est ce lien qu'on partage aux athlètes pour l'appareillage.
    """
    return RedirectResponse(strava.get_authorization_url())


@router.get("/callback")
async def callback(request: Request) -> Dict[str, Any]:
    """
    Callback de redirection OAuth2 de Strava.
    Échange le `code` contre des tokens et les stocke dans Supabase.
    """
    error = request.query_params.get("error")
    if error:
        raise HTTPException(status_code=400, detail=f"Autorisation refusée: {error}")

    code = request.query_params.get("code")
    if not code:
        raise HTTPException(status_code=400, detail="Missing code in callback")

    try:
        result = await strava.exchange_code(code)
        athlete = result.pop("athlete")
        athlete_id = str(athlete.get("id"))

        user_id = storage.get_or_create_user(athlete)
        storage.upsert_integration(user_id, athlete_id, result)

        logger.info("Compte Strava appareillé pour l'athlète %s", athlete_id)
        return {
            "message": "Strava account linked successfully",
            "athlete": f"{athlete.get('firstname', '')} {athlete.get('lastname', '')}".strip(),
        }
    except Exception as e:
        logger.exception("Erreur lors du callback OAuth")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/athletes")
def list_athletes() -> Dict[str, Any]:
    """Liste les athlètes appareillés (vérification rapide de l'état)."""
    integrations = storage.list_integrations()
    return {
        "count": len(integrations),
        "athlete_ids": [i.get("external_user_id") for i in integrations],
    }


# -------------------------------
# Webhook
# -------------------------------
@router.get("/webhook")
async def verify_subscription(request: Request):
    """
    Validation de l'abonnement envoyée par Strava lors de la souscription.
    """
    hub_mode = request.query_params.get("hub.mode")
    hub_challenge = request.query_params.get("hub.challenge")
    hub_verify_token = request.query_params.get("hub.verify_token")

    if hub_mode == "subscribe" and hub_verify_token == settings.STRAVA_VERIFY_TOKEN:
        logger.info("Souscription webhook validée")
        return JSONResponse(content={"hub.challenge": hub_challenge})
    return JSONResponse(content={"error": "Vérification échouée"}, status_code=403)


@router.post("/webhook")
async def webhook(payload: Dict[str, Any], background_tasks: BackgroundTasks) -> Dict[str, str]:
    """
    Réception des événements webhook envoyés par Strava.
    Répond immédiatement 200 OK puis traite l'événement en background :
    le traitement rappelle l'API Strava pour récupérer les données concernées.
    """
    logger.info("Webhook reçu: %s", payload)
    background_tasks.add_task(process_event, payload)
    return {"status": "ok"}


async def process_event(payload: Dict[str, Any]) -> None:
    """
    Traitement d'un événement webhook : on rappelle l'API Strava pour
    récupérer la donnée concernée, on logue, et on ne stocke rien.
    """
    object_type = payload.get("object_type")
    aspect_type = payload.get("aspect_type")
    object_id = payload.get("object_id")
    owner_id = str(payload.get("owner_id"))

    try:
        # Désautorisation : l'athlète a révoqué l'accès depuis Strava
        if object_type == "athlete" and payload.get("updates", {}).get("authorized") == "false":
            storage.delete_integration(owner_id)
            return

        integration = storage.get_integration_by_athlete(owner_id)
        if not integration:
            logger.warning("Aucune intégration trouvée pour l'athlète %s", owner_id)
            return

        if object_type == "activity":
            if aspect_type == "delete":
                logger.info("Activité %s supprimée pour l'athlète %s", object_id, owner_id)
                return

            # create / update : on récupère le détail de l'activité auprès de l'API
            access_token = await ensure_fresh_token(integration)
            activity = await strava.get_activity(access_token, str(object_id))
            logger.info(
                "Activité %s récupérée pour l'athlète %s: %s (%s, %.1f km)",
                object_id,
                owner_id,
                activity.get("name"),
                activity.get("type"),
                (activity.get("distance") or 0) / 1000,
            )

        elif object_type == "athlete":
            access_token = await ensure_fresh_token(integration)
            profile = await strava.get_athlete(access_token)
            logger.info(
                "Profil récupéré pour l'athlète %s: %s %s",
                owner_id,
                profile.get("firstname"),
                profile.get("lastname"),
            )

    except Exception as e:
        logger.error("Erreur traitement webhook pour l'athlète %s: %s", owner_id, str(e))


# -------------------------------
# Gestion de la souscription webhook
# -------------------------------
@router.get("/subscription")
async def view_subscription() -> Any:
    """Liste les souscriptions webhook actives pour cette application."""
    try:
        return await strava.view_subscription()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/subscription")
async def create_subscription() -> Any:
    """
    Crée la souscription webhook auprès de Strava, pointant sur ce service.
    Strava valide immédiatement en appelant GET /strava/webhook.
    """
    try:
        return await strava.create_subscription(
            settings.webhook_callback_url, settings.STRAVA_VERIFY_TOKEN
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/subscription/{subscription_id}")
async def delete_subscription(subscription_id: str) -> Dict[str, Any]:
    """Supprime une souscription webhook."""
    try:
        deleted = await strava.delete_subscription(subscription_id)
        return {"deleted": deleted}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
