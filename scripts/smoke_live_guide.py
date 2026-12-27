"""Optional billable integration test. Uses configured Novita/JEV/ElevenLabs.
Run from repository: python -m scripts.smoke_live_guide
The test prepares real voices before publishing anything, then consumes three.
No credentials are printed or saved. Requires the operator's API keys in env.
"""
import asyncio
import logging
import tempfile
import time
from pathlib import Path
from app.models import EpisodeRequest
from app.director import Episode
from app.live_buffer import ProgramBuffer
from app.storage import Store

async def main():
    logging.basicConfig(level=logging.INFO,format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    with tempfile.TemporaryDirectory() as directory:
        store=Store(Path(directory))
        e=Episode(EpisodeRequest(title="Perlita la berrinchuda",
            guide="Perlita tiene muchos juguetes y no quiere prestarle ninguno a gizmito pero en el fondo se quieren mucho gizmo se acomoda con lo que tiene y aveces juega solo pero ultimamente tiene mucha hambre esta pesando mas de 3 kilos mientras que perla a las justas llega a 3 kilos, perla tambien tiene su departamento sola que no le deja entrar a gizmito",
            mode="live",audio_enabled=True,source_mode="guide",dynamic_enabled=True,voice_direction="expressive",
            genre="casual"),store=store)
        store.save_episode(e)
        b=ProgramBuffer(e);e.program_buffer=b
        start=time.monotonic();b.start();snapshot=None
        try:
            async with asyncio.timeout(210):
                while not b.status()["warmup_ready"]:
                    s=b.status()
                    v=(s["ready_turns"],s["ready_seconds"],s["text_turns"],s["generation_error"],s["reserve_audio_error"])
                    if v!=snapshot:
                        print("RESERVA",round(time.monotonic()-start,1),v,flush=True);snapshot=v
                    if s["generation_error"] or s["reserve_audio_error"]:raise RuntimeError(str(v))
                    await asyncio.sleep(.5)
                s=b.status()
                print("WARMUP",round(time.monotonic()-start,1),s["ready_turns"],s["ready_seconds"],"published",len(e.turns),flush=True)
                assert len(e.turns)==0
                for i in range(min(3,s["ready_turns"])):
                    t=await b.consume(expected_index=i+1)
                    print("TURN",t.index,t.speaker,t.action,t.dialogue_attempts,t.dialogue_provider,
                          "audio",round(t.audio.duration_seconds,2),"bytes",len(store.get_audio(e.id,t.index)[0]),
                          "text",t.dialogue.text,flush=True)
                assert len({t.speaker for t in e.turns})==2
                print("REAL_WARMUP_OK",flush=True)
        finally:
            tasks=[t for t in [b.producer,b.chat_task,*b.audio_jobs.values()] if t and not t.done()]
            b.close();await asyncio.gather(*tasks,return_exceptions=True)

if __name__=="__main__":
    asyncio.run(main())
