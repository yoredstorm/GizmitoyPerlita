"""Explicit billable test of the two configured ElevenLabs voices."""
import asyncio
import sys
from pathlib import Path
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
load_dotenv(ROOT/".env")

from app.models import VoicePlan
from app.profiles import default_profile,ELEVENLABS_MODEL
from app.speech import synthesize,configured

async def test_voice(character,text):
    settings=default_profile(character).settings
    base=settings.voice
    plan=VoicePlan(voice_id=settings.voice_id,model_id=ELEVENLABS_MODEL,stability=base.stability,
                   similarity_boost=base.similarity_boost,style=base.style,speed=base.speed,
                   use_speaker_boost=base.use_speaker_boost)
    result=await synthesize(text,plan)
    print(character, "MP3:",len(result.mp3),"bytes; duración:",round(result.duration,2),
          "s; caracteres con timing:",result.characters)

async def main():
    if not configured():
        raise SystemExit("Configura ELEVENLABS_API_KEY en .env.")
    await test_voice("gizmito","¡Hola! Soy Gizmito. Qué gusto tenerlos aquí.")
    await test_voice("perlita","¡Hola! Soy Perlita. Bienvenidos a nuestro podcast.")

if __name__=="__main__":
    asyncio.run(main())
