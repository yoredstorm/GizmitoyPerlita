"""Local, reusable ElevenLabs effects. No network or inference during playback."""
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

from .models import SoundCue

ROOT = Path(__file__).parent / "assets" / "sfx"
LABELS = {"applause":"Aplausos","laughter":"Risas","rain":"Lluvia","wind":"Viento","creak":"Crujidos",
          "footsteps":"Pasos","thunder":"Truenos","heartbeat":"Latidos","knock":"Golpes en la puerta",
          "chime":"Campanilla","room_tone":"Ambiente de cabina","rustle":"Papel y tela"}
PATTERNS = {
    "thunder":r"\b(?:trueno[s]?|relámpago[s]?|tormenta[s]?)\b",
    "rain":r"\b(?:lluvia|llov[ií][a-z]*|gotera[s]?|aguacero)\b",
    "wind":r"\b(?:viento|ventarrón|ráfaga[s]?)\b",
    "creak":r"\b(?:cruji[a-zóí]*|crujido[s]?|rechin[a-zóí]*|chirrid[a-zóí]*)\b",
    "footsteps":r"\b(?:paso[s]?|pisada[s]?|uñas|patitas|tic[.… ]+tic)\b",
    "knock":r"\b(?:toc[.… ]+toc|golpea[a-z]* la puerta|golpe[s]? en la puerta)\b",
    "heartbeat":r"\b(?:latido[s]?|corazón (?:latía|acelerado|golpeaba))\b",
    "rustle":r"\b(?:papel|hoja[s]?|bolsa|frazada|edredón)\b",
}
GAINS = {"rain":.15,"wind":.14,"room_tone":.10,"thunder":.17,"heartbeat":.13,"creak":.20,
         "footsteps":.19,"knock":.19,"rustle":.17,"applause":.23,"laughter":.19,"chime":.16}
AMBIENT={"rain","wind","room_tone","heartbeat"}

@lru_cache(maxsize=1)
def catalog():
    try:
        raw=json.loads((ROOT/"manifest.json").read_text())
        return {a["id"]:a for a in raw["assets"] if a["category"] in LABELS
                and re.fullmatch(r"[a-z_]+_[0-9]{2}",a["id"])
                and a["file"]==a["id"]+".mp3" and (ROOT/a["file"]).is_file()}
    except (OSError,ValueError,KeyError,TypeError):
        return {}

def asset_path(asset_id):
    item=catalog().get(asset_id)
    return ROOT/item["file"] if item else None

def public_catalog():
    return {"provider":"ElevenLabs","categories":[{"id":k,"label":v,
        "assets":[{"id":a["id"],"duration_ms":a["duration_ms"],"url":"/assets/sfx/"+a["file"]}
                  for a in catalog().values() if a["category"]==k]} for k,v in LABELS.items()]}

def choose(turn,previous,episode_id,level=1,prior_ids=()):
    """Select from content actually scheduled to be spoken, never from future source.
    At most one sound per turn; no same-category repetition in immediate turns,
    and rotate distinct variants deterministically through each episode.
    """
    text=turn.dialogue.text
    last=[c for t in previous for c in getattr(t,"sound_cues",[])]
    category=None;anchor=0
    # Do not add crowds to horror reveals or personal audience replies.
    if turn.action=="outro" and turn.genre not in {"horror"}:
        category="applause"
    elif turn.action=="intro" and turn.genre in {"comedy","audience","casual"}:
        category="chime"
    elif turn.action=="intro" and turn.genre in {"horror","storytelling","debate"}:
        category="room_tone"
    elif turn.action in {"narrate","banter","resume_guide"}:
        for label,pattern in PATTERNS.items():
            match=re.search(pattern,text,re.I)
            if match and (turn.genre in {"horror","storytelling"} or label in {"rain","wind","thunder"}):
                category=label;anchor=match.start();break
        if not category and turn.genre=="comedy" and turn.dialogue.performance.emotion=="amused":
            category="laughter"
    if not category:return []
    if any(c.category==category for t in previous[-1:] for c in t.sound_cues):return []
    options=sorted([a for a in catalog().values() if a["category"]==category],key=lambda a:a["id"])
    if not options:return []
    used=[x for x in prior_ids if x.startswith(category+"_")]+[c.asset_id for c in last if c.category==category]
    # Exhaust every variant before repeating, no dependency on random global state.
    seed=int(hashlib.sha256((episode_id+category).encode()).hexdigest()[:8],16)
    rotated=options[seed%len(options):]+options[:seed%len(options)]
    unused=[a for a in rotated if a["id"] not in used[-(len(options)-1):]] if len(options)>1 else rotated
    a=(unused or rotated)[0]
    gain=round(GAINS[category]*level,3)
    return [SoundCue(asset_id=a["id"],category=category,anchor_char=anchor,
                     duration_ms=a["duration_ms"],gain=gain,bed=category in AMBIENT)]

def place(turn,alignment):
    if not turn.sound_cues:return
    length=turn.timeline_duration_ms or round(turn.audio.duration_seconds*1000)
    a=(alignment or {}).get("alignment") or (alignment or {}).get("normalized_alignment") or {}
    exact="".join(a.get("characters",[]))==turn.dialogue.text
    starts=a.get("character_start_times_seconds",[])
    for cue in turn.sound_cues:
        if cue.category=="applause":
            # Tail of closing; does not extend the scene or overlap the next voice.
            at=max(0,length-min(cue.duration_ms,2200))
        elif cue.anchor_char and exact and cue.anchor_char<len(starts):
            at=round(starts[cue.anchor_char]*1000)
            # Map source speech to the stored scene clock if it was interrupted.
            for event in turn.timeline:
                if event.channel=="main" and event.source_start_ms<=at<event.source_start_ms+event.end_ms-event.start_ms:
                    at=event.start_ms+at-event.source_start_ms;break
        else:at=120
        cue.start_ms=max(0,min(at,max(0,length-100)))
        cue.duration_ms=min(cue.duration_ms,max(0,length-cue.start_ms))
    turn.sound_cues=[c for c in turn.sound_cues if c.duration_ms>=100]
