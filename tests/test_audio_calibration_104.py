import array
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock,patch
import httpx
from app import dynamics,exporter,providers,soundstage
from app.director import Episode
from app.models import EpisodeRequest,SoundCue,SoundDirection,SoundReport
from test_live_buffer import result

class Calibration104(unittest.IsolatedAsyncioTestCase):
    def test_catalog_and_peak_bounds(self):
        self.assertEqual(len(soundstage.catalog()),160)
        for a in soundstage.catalog().values():
            offset=a["playback_start_ms"]
            self.assertGreaterEqual(offset,0)
            self.assertLess(offset,a["duration_ms"])
            self.assertEqual(len(a["clip_levels_dbfs"]),14 if a.get("scene_loop") else 13)
            for overlap in [True,False]:
                c=SoundCue(asset_id=a["id"],category=a["category"],bed=a["category"] in soundstage.AMBIENT,
                           duration_ms=500,gain=1,source_start_ms=offset,calibration_level=1)
                soundstage.clip_calibration(a,c,500,overlap)
                self.assertLessEqual(c.estimated_peak_dbfs,(-10 if c.bed else -8 if overlap else -5)+.1)
                self.assertGreater(c.gain,0)

    def test_rustle_gain_increases_with_voice_priority(self):
        for asset in [a for a in soundstage.catalog().values() if a["category"]=="rustle"]:
            cue=SoundCue(asset_id=asset["id"],category="rustle",duration_ms=500,gain=1,
                          source_start_ms=asset["playback_start_ms"],calibration_level=1)
            old=soundstage.calibrated_gain(asset,"normal",1)*.5
            soundstage.clip_calibration(asset,cue,500,True)
            self.assertGreater(cue.gain,old)
            mixed=cue.gain
            soundstage.clip_calibration(asset,cue,500,False)
            self.assertGreaterEqual(cue.gain,mixed)

    @unittest.skipUnless(exporter.available(),"FFmpeg requerido")
    async def test_real_ffmpeg_offset_and_effect_report(self):
        ep=Episode(EpisodeRequest(title="La puerta",guide="Gizmito oyó un golpe en la puerta.",mode="demo",genre="horror",source_kind="story",sound_enabled=True))
        t=(await ep._build()).turn
        t.action="narrate";t.dialogue.text="Gizmito oyó un golpe en la puerta."
        t.sound_report=SoundReport(source="hybrid",status="planned")
        t.sound_cues=soundstage.choose(t,[],"ep",design=[SoundDirection(category="knock",anchor=t.dialogue.text,placement="during")],source_kind="story")
        self.assertEqual(t.sound_report.requested,1);self.assertEqual(t.sound_report.selected,1)
        # Force a real library variant with a delayed attack.
        a=soundstage.catalog()["knock_01"]
        self.assertGreater(a["playback_start_ms"],0)
        cue=t.sound_cues[0];cue.asset_id=a["id"];cue.source_start_ms=a["playback_start_ms"]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);voice=root/"voice.mp3";pcm=root/"live.pcm"
            subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","4","-c:a","libmp3lame",str(voice)],check=True)
            r=result(t.dialogue.text,4);r.mp3=voice.read_bytes()
            dynamics.attach_scene("ep",t,dynamics.SceneAudio(r))
            self.assertEqual(t.sound_report.placed,1)
            c=t.sound_cues[0];self.assertIsNotNone(c.estimated_rms_dbfs)
            exporter._render_scene(t,voice,None,pcm,"live")
            rendered=array.array("h");rendered.frombytes(pcm.read_bytes())
            start=round(c.start_ms*44100/1000);end=start+round(c.duration_ms*44100/1000)
            correct=rendered[start:end]
            c.source_start_ms=0
            exporter._render_scene(t,voice,None,pcm,"live")
            wrong=array.array("h");wrong.frombytes(pcm.read_bytes());wrong=wrong[start:end]
            self.assertGreater(max(map(abs,correct[:11025])),500)
            self.assertGreater(sum(x*x for x in correct[:11025]),4*sum(x*x for x in wrong[:11025]))
            self.assertLessEqual(max(map(abs,rendered)),32767)

    def test_editorial_timeout_config(self):
        for value,expected in [("240",240),("420",420),("5",60),("900",600),("bad",240)]:
            with patch.dict(os.environ,{"NOVITA_EDITORIAL_TIMEOUT_SECONDS":value}):
                self.assertEqual(providers.editorial_timeout(),expected)

    async def test_read_timeout_message_and_no_duplicate_request(self):
        with patch.dict(os.environ,{"NOVITA_API_KEY":"fixture"}),patch.object(httpx,"AsyncClient") as client:
            post=AsyncMock(side_effect=httpx.ReadTimeout("test"))
            client.return_value.__aenter__.return_value.post=post
            with self.assertRaisesRegex(providers.ProviderError,"240 s"):
                await providers.post("Novita",providers.NOVITA_URL,"NOVITA_API_KEY",{},240)
            self.assertEqual(post.await_count,1)
            timeout=client.call_args.kwargs["timeout"]
            self.assertEqual(timeout.read,240);self.assertEqual(timeout.connect,15)
