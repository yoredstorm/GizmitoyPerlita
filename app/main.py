from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from .director import Episode
from .models import EpisodeRequest, CommentRequest, Turn
from . import providers

app = FastAPI(title="Gizmito y Perlita · Podcast Lab", version="0.1.0")
episodes: dict[str, Episode] = {}

def get_episode(episode_id: str):
    if episode_id not in episodes:
        raise HTTPException(404, "Episodio no encontrado. Si reiniciaste el servidor, crea uno nuevo.")
    return episodes[episode_id]

@app.get("/api/config")
async def config():
    novita, jev = providers.credentials_ready()
    return {"novita_configured": novita, "jev_configured": jev, "novita_model": providers.NOVITA_MODEL,
            "jev_model": providers.JEV_MODEL, "live_available": novita and jev}

@app.get("/api/schema")
async def schema():
    return Turn.model_json_schema()

@app.post("/api/episodes", status_code=201)
async def create(req: EpisodeRequest):
    if req.mode == "live" and not all(providers.credentials_ready()):
        raise HTTPException(503, "Configura NOVITA_API_KEY y JEV_API_KEY en el servidor.")
    # Keep this single-process lab bounded.
    if len(episodes) >= 20:
        oldest = next((k for k, v in episodes.items() if v.complete and not v.lock.locked()), None)
        if oldest is None:
            raise HTTPException(409, "Límite de 20 episodios en memoria. Elimina uno antes de crear otro.")
        del episodes[oldest]
    episode = Episode(req)
    episodes[episode.id] = episode
    return episode.snapshot()

@app.get("/api/episodes/{episode_id}")
async def read(episode_id: str):
    return get_episode(episode_id).snapshot()

@app.post("/api/episodes/{episode_id}/comments", status_code=201)
async def add_comment(episode_id: str, req: CommentRequest):
    try:
        return get_episode(episode_id).add_comment(req)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None

@app.post("/api/episodes/{episode_id}/step")
async def step(episode_id: str):
    episode = get_episode(episode_id)
    if episode.lock.locked():
        raise HTTPException(409, "Ya hay un turno generándose.")
    try:
        await episode.step()
    except providers.ProviderError as e:
        raise HTTPException(502, str(e)) from None
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    return episode.snapshot()

@app.delete("/api/episodes/{episode_id}", status_code=204)
async def delete(episode_id: str):
    episode = get_episode(episode_id)
    if episode.lock.locked():
        raise HTTPException(409, "Espera a que termine el turno en curso.")
    del episodes[episode_id]

app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="lab")
