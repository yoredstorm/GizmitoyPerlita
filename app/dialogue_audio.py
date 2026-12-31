"""Joint ElevenLabs takes with strict speaker attribution and local clip timing.

Only split at verified non-overlapping speaker boundaries. If alignment is not
exact, do not risk wrong subtitles, voices or anchors: fall back at the caller.
No synthetic gap is inserted between the resulting clips.
"""
import asyncio
import base64
import math
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import httpx
from . import speech

MODELS={"eleven_v3","eleven_v4"}
RATE=44100
LIMIT=2000
FIELDS=("characters","character_start_times_seconds","character_end_times_seconds")

@dataclass
class Take:
    audio: bytes
    clips: list[speech.SpeechResult]

def eligible(turn):
    i=turn.interaction
    return bool(turn.conversational_audio and turn.voice_plan and turn.voice_plan.model_id in MODELS
                and not (i and i.kind!="nonverbal") and turn.script
                and turn.action not in {"answer_comment","comment_followup"}
                and (not turn.oral_delivery or turn.oral_delivery.kind not in {"suspense","reflection","closing"}))

def _ffmpeg(args,data=None):
    return subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error",*args],
                          input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=20).stdout

def _split(data,items,rendered,latency):
    if not shutil.which("ffmpeg"):raise ValueError("FFmpeg")
    mp3=base64.b64decode(data["audio_base64"],validate=True)
    if not mp3 or len(mp3)>20_000_000:raise ValueError("audio")
    segments=data["voice_segments"]
    if not isinstance(segments,list) or len(segments)!=len(items):raise ValueError("segments")
    segments=sorted(segments,key=lambda x:x["dialogue_input_index"])
    align=None
    # Alignment and segments use the same global character indices. Reject
    # normalized text that no longer matches rather than guessing anchors.
    for candidate in (data.get("alignment"),data.get("normalized_alignment")):
        if speech.valid_alignment(candidate):
            try:
                all_text="".join(candidate["characters"])
                mappings=[]
                last_char=0
                for i,((text,plan),(line,indices),seg) in enumerate(zip(items,rendered,segments)):
                    if seg["dialogue_input_index"]!=i or seg["voice_id"]!=plan.voice_id:raise ValueError("speaker")
                    a,b=seg["character_start_index"],seg["character_end_index"]
                    if type(a)!=int or type(b)!=int or not last_char<=a<b<=len(candidate["characters"]):raise ValueError("indices")
                    # Separators may appear between inputs, never hidden words.
                    if all_text[last_char:a].strip():raise ValueError("unexpected text")
                    chars=candidate["characters"][a:b]
                    if any(len(c)!=1 for c in chars):raise ValueError("characters")
                    joined="".join(chars)
                    leading=len(joined)-len(joined.lstrip())
                    if joined.strip()==text.strip():positions=list(range(a+leading,a+leading+len(text)))
                    elif joined.strip()==line.strip():positions=[a+leading+j for j in indices]
                    else:raise ValueError("alignment text")
                    if "".join(candidate["characters"][j] for j in positions)!=text:raise ValueError("text")
                    mappings.append(positions);last_char=b
                if all_text[last_char:].strip():raise ValueError("trailing text")
                align=candidate;break
            except (IndexError,KeyError,TypeError,ValueError):continue
    if align is None:raise ValueError("alignment")
    pcm=_ffmpeg(["-i","pipe:0","-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"],mp3)
    count=len(pcm)//2
    duration=count/RATE
    if not count or duration>240:raise ValueError("duration")
    times=[];previous=0
    for seg in segments:
        a,b=seg["start_time_seconds"],seg["end_time_seconds"]
        if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (a,b)) or not previous<=a<b<=duration+.06:
            raise ValueError("overlapping or invalid speakers")
        times.append((a,b));previous=b
    cuts=[0]+[round((times[i-1][1]+times[i][0])/2*RATE) for i in range(1,len(times))]+[count]
    if any(a>=b for a,b in zip(cuts,cuts[1:])):raise ValueError("clip")
    loudness,gain=speech.measure_loudness(mp3)
    clips=[]
    with tempfile.TemporaryDirectory() as directory:
        for i,((text,_),positions,a,b) in enumerate(zip(items,mappings,cuts,cuts[1:])):
            offset=a/RATE;length=(b-a)/RATE
            local={k:[align[k][j] for j in positions] for k in FIELDS}
            for key in FIELDS[1:]:
                if any(x<offset-.06 or x>offset+length+.06 for x in local[key]):raise ValueError("outside speaker clip")
                local[key]=[round(min(length,max(0,x-offset)),6) for x in local[key]]
            path=Path(directory)/f"{i}.mp3"
            _ffmpeg(["-f","s16le","-ac","1","-ar",str(RATE),"-i","pipe:0","-c:a","libmp3lame","-b:a","128k",str(path)],pcm[a*2:b*2])
            clips.append(speech.SpeechResult(path.read_bytes(),{"alignment":local,"normalized_alignment":None},
                         length,len(text),latency,loudness,gain))
    return Take(mp3,clips)

from . import telemetry, gateway

@telemetry.provider_call("ElevenLabsJoint")
async def synthesize(items,*,split=True):
    key=os.getenv("ELEVENLABS_API_KEY")
    if not key:raise speech.SpeechError("Configura ELEVENLABS_API_KEY.",503)
    if not 2<=len(items)<=4 or not shutil.which("ffmpeg"):raise speech.SpeechError("Diálogo conjunto no disponible.")
    model=items[0][1].model_id
    if model not in MODELS or any(p.model_id!=model for _,p in items):raise speech.SpeechError("Modelo de diálogo no compatible.")
    rendered=[speech.render_text(t,p)[:2] for t,p in items]
    if sum(len(t) for t,_ in rendered)>LIMIT:raise speech.SpeechError("Diálogo demasiado extenso.")
    start=perf_counter()
    try:
        async with gateway.client(timeout=65,follow_redirects=False) as client:
            response=await client.post("https://api.elevenlabs.io/v1/text-to-dialogue/with-timestamps",
                params={"output_format":"mp3_44100_128"},headers={"xi-api-key":key},
                json={"model_id":model,"language_code":"es","inputs":[{"text":r[0],"voice_id":p.voice_id} for r,(_,p) in zip(rendered,items)]})
        telemetry.voice_usage(model,sum(len(r[0]) for r in rendered),response)
        if response.status_code!=200:raise speech.safe_error(response)
        data=response.json()
        if not split:
            # Audition plays the provider's original take, even if voices
            # overlap; no avatar sync or individual publication is claimed.
            mp3=base64.b64decode(data["audio_base64"],validate=True)
            if not mp3 or len(mp3)>20_000_000:raise ValueError("audio")
            return Take(mp3,[])
        return await asyncio.to_thread(_split,data,items,rendered,round((perf_counter()-start)*1000))
    except speech.SpeechError:raise
    except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError,AttributeError,OSError,subprocess.SubprocessError):
        raise speech.SpeechError("No se pudo validar la toma conjunta de ElevenLabs.") from None

def join_separate(clips):
    """Baseline audition: isolated requests, ordinary 350 ms gaps."""
    try:
        pcm=b"\0\0"*round(RATE*.35)
        pieces=[_ffmpeg(["-i","pipe:0","-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"],c.mp3) for c in clips]
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"separate.mp3"
            _ffmpeg(["-f","s16le","-ac","1","-ar",str(RATE),"-i","pipe:0","-c:a","libmp3lame","-b:a","128k",str(path)],pcm.join(pieces))
            return path.read_bytes()
    except (OSError,subprocess.SubprocessError):
        raise speech.SpeechError("No se pudo unir la muestra de voces separadas.") from None
