import unittest

from app.playback import turn_pause_ms


class PlaybackPauseTests(unittest.TestCase):
    def test_short_reply_pause_and_long_horror_or_outro_pause(self):
        self.assertEqual(turn_pause_ms("banter","casual",None,450),280)
        self.assertEqual(turn_pause_ms("comment_followup","comedy",None,450),280)
        self.assertEqual(turn_pause_ms("narrate","horror",None,450),650)
        self.assertEqual(turn_pause_ms("narrate","casual","suspense_pause",450),650)
        self.assertEqual(turn_pause_ms("outro","casual",None,450),650)
        self.assertEqual(turn_pause_ms("narrate","casual",None,450),450)
        self.assertEqual(turn_pause_ms("banter","horror",None,450),650)
        self.assertEqual(turn_pause_ms("narrate","casual",None,40),100)
        self.assertEqual(turn_pause_ms("narrate","casual",None,4000),2000)


if __name__=="__main__":
    unittest.main()
