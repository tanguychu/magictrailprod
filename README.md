# MagicTrail — Backend Strava (production)

Backend FastAPI minimal pour l'application Strava du compte de production :
il gère l'appareillage OAuth des athlètes, reçoit les webhooks Strava et
rappelle l'API Strava à chaque événement (+ un polling régulier). Les données
d'activité ne sont **pas** stockées — seuls les tokens OAuth le sont, dans
Supabase, pour pouvoir rappeler l'API.

## Architecture

```
Athlète enregistre une activité
    → Strava POST /strava/webhook (event)
    → réponse 200 immédiate (BackgroundTasks)
    → le back rappelle l'API Strava (GET /activities/{id})
      avec le token de l'athlète (refresh automatique si expiré)
    → log, rien n'est stocké
```

En parallèle, un poller appelle `GET /athlete/activities` pour chaque athlète
appareillé toutes les `POLL_INTERVAL_MINUTES` minutes (défaut : 6 h), pour un
traffic API régulier même sans nouvelle activité.

## Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/strava/authorize` | Redirige vers Strava — **lien à partager aux athlètes pour l'appareillage** |
| GET | `/strava/callback` | Retour OAuth : échange le code, stocke les tokens |
| GET | `/strava/athletes` | Liste les athlètes appareillés |
| GET | `/strava/webhook` | Validation de la souscription (challenge Strava) |
| POST | `/strava/webhook` | Réception des événements |
| GET | `/strava/subscription` | Voir la souscription webhook active |
| POST | `/strava/subscription` | Créer la souscription webhook |
| DELETE | `/strava/subscription/{id}` | Supprimer la souscription |
| GET | `/health` | Healthcheck Render |

## Mise en place

### 1. Supabase

Réutilise le projet existant (tables `users` / `integrations` déjà en place)
ou exécute `db/schema.sql` dans un projet neuf. Récupère l'URL du projet et la
clé `service_role`.

Note : Strava ne fournit pas l'email des athlètes, le back crée donc des users
avec un email de la forme `strava_{athlete_id}@placeholder.local`.

### 2. Application Strava

Dans [les paramètres de l'app Strava](https://www.strava.com/settings/api) du
compte de production, renseigner **Authorization Callback Domain** avec le
domaine Render (ex : `mon-service.onrender.com`, sans `https://`).

### 3. Déploiement Render

Créer un Web Service à partir de ce repo (le `render.yaml` est fourni), puis
définir les variables d'environnement (voir `.env.example`) :

- `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET` — depuis les paramètres de l'app Strava
- `STRAVA_VERIFY_TOKEN` — chaîne arbitraire de ton choix
- `BASE_URL` — l'URL publique Render (ex : `https://mon-service.onrender.com`)
- `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`
- `POLL_INTERVAL_MINUTES` — défaut 360 (6 h) ; `0` pour désactiver

⚠️ Sur le plan gratuit Render, le service s'endort après 15 min d'inactivité :
les webhooks le réveillent (Strava retente en cas d'échec), mais le poller ne
tourne que si le service est éveillé. Pour un traffic vraiment régulier,
utiliser un plan payant ou un ping externe (UptimeRobot, cron-job.org) sur
`/health`.

### 4. Souscription webhook

Une fois le service déployé :

```bash
curl -X POST https://mon-service.onrender.com/strava/subscription
```

Strava valide immédiatement en appelant `GET /strava/webhook` avec un
challenge. Vérifier avec :

```bash
curl https://mon-service.onrender.com/strava/subscription
```

### 5. Appareillage des athlètes

Partager le lien `https://mon-service.onrender.com/strava/authorize` aux
athlètes : ils autorisent l'app et leurs tokens sont stockés. Vérifier avec
`GET /strava/athletes`.

## Rate limits

Le tier par défaut autorise 100 requêtes / 15 min et 1000 / jour. Ordres de
grandeur avec 10 athlètes : le polling à 6 h ≈ 40 requêtes/jour, plus 1 à 2
requêtes par activité enregistrée — très en dessous des limites.

## Développement local

```bash
pip install -r requirements.txt
cp .env.example .env   # puis remplir
uvicorn app.main:app --reload
```
