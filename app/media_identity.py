"""Audio content identity survives changing queue positions and chat insertion."""
import hashlib

def for_bytes(main, reaction=None):
    if not main:return None
    h=hashlib.sha256()
    for data in (main,reaction or b""):
        h.update(len(data).to_bytes(8,"big"));h.update(data)
    return h.hexdigest()

def for_draft(draft):
    if not draft or not draft.mp3:return None
    if not draft.turn.media_id:
        draft.turn.media_id=for_bytes(draft.mp3,draft.reaction_mp3)
    return draft.turn.media_id
