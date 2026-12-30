import unittest
from array import array
from app.audio_quality import analyze_pcm,scene_clock,timeline_checks
from types import SimpleNamespace as NS

class AudioQuality1220(unittest.TestCase):
    def test_sample_clipping_and_quiet_are_real_measurements(self):
        raw=array("h",[32767,-32768]+[0]*44100).tobytes()
        result=analyze_pcm(raw)
        self.assertEqual(result["near_clipped_samples"],2)
        self.assertGreater(result["longest_quiet_ms"],800)
        self.assertAlmostEqual(result["sample_peak_dbfs"],0,places=1)
    def test_master_clock_and_missing_side_track(self):
        t=NS(audio=NS(duration_seconds=1),timeline_duration_ms=1000,sound_tail_ms=400,dialogue_join_next=False,
             oral_delivery=NS(pause_ms=250),interaction=None,
             timeline=[NS(channel="main",kind="speech",start_ms=0,end_ms=1000,source_start_ms=0),
                       NS(channel="listener",kind="reaction",start_ms=100,end_ms=500,source_start_ms=0)])
        self.assertEqual(scene_clock(t)["total_ms"],1400)
        r=timeline_checks(t);self.assertEqual(r["overlap_ms"],400)
        self.assertIn("Falta la pista de reacción.",r["warnings"])
        self.assertTrue(any("Solapamiento" in s for s in r["warnings"]))
