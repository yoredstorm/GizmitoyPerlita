import asyncio
import subprocess
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from app import exporter,stream_audio
from app.broadcast import Broadcast
from app.director import Episode
from app.models import EpisodeRequest
from app.storage import Store

class Stream1270(unittest.IsolatedAsyncioTestCase):
    def test_independent_mp3_frames_decodable_at_any_packet(self):
        data,dt=stream_audio.quiet_packet()
        frames=list(stream_audio.frames(data));self.assertEqual(len(frames),9)
        # MPEG1 mono side info starts directly after the 4-byte header.
        for frame in frames:self.assertEqual((frame[4]<<1)|(frame[5]>>7),0)
        self.assertAlmostEqual(dt,9*1152/44100)
        concat=b"".join(frames[3:]+frames+frames)
        result=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-i","pipe:0","-f","s16le","pipe:1"],input=concat,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
        self.assertGreater(len(result.stdout),10000)
        self.assertEqual(set(result.stdout),{0})
        with self.assertRaises(exporter.ExportError):list(stream_audio.frames(data[:-1]))

    async def test_long_wait_transmits_and_late_joiner_joins_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=Episode(EpisodeRequest(title="Prueba",guide="Fuente de ejemplo para la emisión.",continuous_show=True),store=Store(Path(tmp)))
            job=Broadcast(e,datetime.now(timezone.utc));job.state="on_air"
            a=job.stream()
            first=asyncio.create_task(anext(a));await asyncio.sleep(0)
            await job._idle("audience");d1=await first
            b=job.stream();late=asyncio.create_task(anext(b));early=asyncio.create_task(anext(a));await asyncio.sleep(0)
            await job._idle("audience")
            self.assertEqual(await early,await late)
            self.assertTrue(list(stream_audio.frames(d1)))
            self.assertGreater(job.wait_seconds,.4)
            self.assertEqual(job.status()["listeners"],2)
            job._send(None)
            for listener in (a,b):await listener.aclose()

    async def test_provider_failure_retries_same_reserve_without_speech_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=Episode(EpisodeRequest(title="Prueba",guide="Fuente de ejemplo para la emisión.",continuous_show=True),store=Store(Path(tmp)))
            job=Broadcast(e,datetime.now(timezone.utc))
            class Reserve:
                ready=False;starts=0
                def status(self):return {"head_ready":self.ready,"warmup_ready":self.ready,"status":"ready" if self.ready else "failed",
                                         "generation_error":None if self.ready else "temporarily unavailable","reserve_audio_error":None}
                def start(self,retry=False):
                    self.starts+=1;self.ready=retry
                def kick(self):pass
            b=Reserve()
            await job.wait_ready(b)
            self.assertEqual(b.starts,1);self.assertEqual(job.retries,1)
            self.assertGreater(job.recovery_seconds,0)
            self.assertEqual(e.turns,[])
            self.assertEqual(job.state,"recovering")
            self.assertEqual(e.store.broadcast_record(e.id)["state"],"recovering")

    async def test_listener_backpressure_only_disconnects_slow_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=Episode(EpisodeRequest(title="Prueba",guide="Fuente de ejemplo para la emisión."),store=Store(Path(tmp)))
            job=Broadcast(e,datetime.now(timezone.utc))
            fast=asyncio.Queue(30);slow=asyncio.Queue(1);job.subscribers.update([fast,slow])
            data,_=stream_audio.quiet_packet()
            job._send(data);job._send(data)
            self.assertEqual(job.disconnected_listeners,1);self.assertIn(fast,job.subscribers);self.assertNotIn(slow,job.subscribers)
            self.assertIsNone(await slow.get());self.assertEqual(await fast.get(),data)
