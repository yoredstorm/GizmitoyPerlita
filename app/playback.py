"""Client playback pauses. The studio applies the same bounds in the browser."""

SHORT_ACTIONS={"banter","answer_comment","comment_followup"}


def turn_pause_ms(action="narrate", genre="casual", interaction_kind=None, pause_after_ms=450):
    pause=int(pause_after_ms or 450)
    if action in SHORT_ACTIONS:
        pause=min(pause,280)
    if genre=="horror" or interaction_kind=="suspense_pause" or action=="outro":
        pause=max(pause,650)
    return max(100,min(2000,pause))
