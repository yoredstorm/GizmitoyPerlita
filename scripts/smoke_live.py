"""Explicit, billable integration check for both configured providers."""
import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from app.director import Episode
from app.models import EpisodeRequest, CommentRequest
from app.providers import credentials_ready

async def main():
    if not all(credentials_ready()):
        raise SystemExit("Configura ambas claves en .env.")
    e = Episode(EpisodeRequest(
        title="Una aventura en moto",
        guide="Gizmito disfruta viajar como copiloto en moto. Los hermanos imaginan una aventura y recuerdan que los animales necesitan viajar seguros.",
        mode="live", turns_per_beat=2,
    ))
    for _ in range(6):
        t = await e.step()
        print(f"{t.index} | {t.speaker} | {t.action} | {t.dialogue.performance.emotion} | {t.dialogue.voice.tone}")
        print(t.dialogue.text, flush=True)
        if t.index == 1:
            e.add_comment(CommentRequest(name="Carlos", text="Gizmito, ¿tienes licencia de conducir o solo vas de copiloto?"))
        if e.complete:
            break
    actions = [t.action for t in e.turns]
    assert e.complete and e.comments[0].status == "answered", (actions, e.comments[0].status)
    assert "answer_comment" in actions and "comment_followup" in actions and "resume_guide" in actions
    print("Integración correcta", e.snapshot()["metrics"])

if __name__ == "__main__":
    asyncio.run(main())
