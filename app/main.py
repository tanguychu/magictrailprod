import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .poller import polling_loop
from .routes import router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("myapp")

# httpx logue les URLs complètes en INFO, y compris le client_secret que
# Strava impose en query param sur push_subscriptions : on coupe ces logs.
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(polling_loop())
    yield
    task.cancel()


app = FastAPI(
    title="MagicTrail Strava Backend",
    description="Backend d'intégration Strava : OAuth, webhooks et synchronisation.",
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/")
def root():
    return {"service": "magictrail-strava-backend", "status": "running"}


@app.get("/health")
def health():
    return {"status": "ok"}
