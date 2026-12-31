"""ElevenLabs TTS with character timing for later lip sync.

Requests happen server-side. No API key, provider response body, or base64
audio is returned by the episode metadata endpoint.
"""
import asyncio
import re
import shutil
import subprocess
import base64
import binascii
import math
import os
from dataclasses import dataclass
from time import perf_counter
import httpx

from .models import AudioMetadata, VoicePlan
from . import telemetry, gateway
from datetime import datetime, timezone
from .providers import ProviderError

class SpeechError(ProviderError):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status

@dataclass
class SpeechResult:
    mp3: bytes
    alignment: dict
    duration: float
    characters: int
    latency_ms: int
    loudness_lufs: float | None = None
    normalization_gain: float = 1

def configured():
    return bool(os.getenv("ELEVENLABS_API_KEY"))

def safe_error(response):
    try:
        detail=response.json().get("detail",{})
        code=detail.get("status") if isinstance(detail,dict) else None
    except (ValueError,AttributeError):
        code=None
    if code == "free_users_not_allowed" or response.status_code == 402 or code == "payment_required":
        return SpeechError("ElevenLabs rechazó esta voz por el plan de la cuenta. Las voces elegidas pueden requerir Creator o superior; conserva el diálogo y actualiza el plan para reintentar.",402)
    if response.status_code in (401,403):
        return SpeechError("ElevenLabs rechazó la clave o sus permisos. Revisa ELEVENLABS_API_KEY y el acceso a la voz.",502)
    if code in {"voice_not_found","invalid_voice_id"} or response.status_code == 404:
        return SpeechError("ElevenLabs no encontró la voz seleccionada. Revisa el identificador y el acceso en tu cuenta.",502)
    if response.status_code == 429:
        return SpeechError("ElevenLabs alcanzó un límite temporal. Espera antes de reintentar.",429)
    return SpeechError(f"ElevenLabs: HTTP {response.status_code}. Revisa saldo, permisos y disponibilidad.")

def valid_alignment(data):
    if not isinstance(data,dict):
        return False
    chars=data.get("characters")
    starts=data.get("character_start_times_seconds")
    ends=data.get("character_end_times_seconds")
    if not (isinstance(chars,list) and isinstance(starts,list) and isinstance(ends,list) and len(chars)==len(starts)==len(ends) and chars):
        return False
    return all(isinstance(c,str) and isinstance(s,(int,float)) and isinstance(e,(int,float))
               and math.isfinite(s) and math.isfinite(e) and 0<=s<=e
               for c,s,e in zip(chars,starts,ends))

def measure_loudness(mp3):
    # Attenuate loud voices towards -19 LUFS, but preserve intentional whispers.
    if not shutil.which("ffmpeg"):return None,1
    try:
        p=subprocess.run(["ffmpeg","-hide_banner","-nostats","-i","pipe:0","-af","ebur128=peak=true","-f","null","-"],input=mp3,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=12)
        if p.returncode:return None,1
        log=p.stderr.decode(errors="replace")
        levels=re.findall(r"I:\s*(-?[0-9.]+)\s+LUFS",log)
        peaks=re.findall(r"Peak:\s*(-?[0-9.]+)\s+dBFS",log)
        if not levels:return None,1
        level=float(levels[-1]);gain=min(1,10**((-19-level)/20))
        if peaks:gain=min(gain,10**((-1-float(peaks[-1]))/20))
        return round(level,2),round(max(.1,gain),4)
    except (OSError,ValueError,subprocess.TimeoutExpired):return None,1

def render_text(text,plan):
    prefix=f"[{plan.delivery_tag}] " if plan.delivery_tag and plan.model_id in {"eleven_v4","eleven_v4_turbo","eleven_v3"} else ""
    rendered=prefix+text
    # Inline direction tags add acting changes without another synthesis call.
    # Validate every offset/word here too; tags are never part of the transcript.
    selected=[]
    if plan.model_id in {"eleven_v4","eleven_v4_turbo","eleven_v3"}:
        for item in plan.phrase_tags[:2]:
            pos=item.get("start_char");tag=item.get("tag")
            if isinstance(pos,int) and 0<pos<len(text) and text[:pos].rstrip().endswith((".","!","?","…")) and tag in {"whispers","nervously","serious","curious","laughs","excited","softly"}:
                selected.append((pos,f"[{tag}] "))
    if selected:
        parts=[];pos=0;indices=[];offset=len(prefix)
        for at,tag in sorted(set(selected)):
            if at<=pos:continue
            piece=text[pos:at];parts.append(piece);indices.extend(range(offset,offset+len(piece)));offset+=len(piece)
            parts.append(tag);offset+=len(tag);pos=at
        piece=text[pos:];parts.append(piece);indices.extend(range(offset,offset+len(piece)))
        rendered=prefix+"".join(parts)
    else:indices=list(range(len(prefix),len(prefix)+len(text)))
    return rendered,indices,prefix,selected

@gateway.cache_voice
@telemetry.provider_call("ElevenLabs")
async def synthesize(text: str, plan: VoicePlan) -> SpeechResult:
    key=os.getenv("ELEVENLABS_API_KEY")
    if not key:
        raise SpeechError("Configura ELEVENLABS_API_KEY en el servidor.",503)
    start=perf_counter()
    url=f"https://api.elevenlabs.io/v1/text-to-speech/{plan.voice_id}/with-timestamps"
    rendered,indices,prefix,selected=render_text(text,plan)
    payload={"text":rendered,"model_id":plan.model_id,"voice_settings":plan.provider_settings()}
    try:
        async with gateway.client(timeout=60,follow_redirects=False) as client:
            response=await client.post(url,params={"output_format":"mp3_44100_128"},
                                       headers={"xi-api-key":key},json=payload)
    except (httpx.HTTPError,ImportError) as exc:
        raise SpeechError(f"ElevenLabs: conexión no disponible ({type(exc).__name__}).") from None
    telemetry.voice_usage(plan.model_id,len(rendered),response)
    if response.status_code!=200:
        raise safe_error(response)
    try:
        data=response.json()
        mp3=base64.b64decode(data["audio_base64"],validate=True)
        if not mp3 or len(mp3)>20_000_000:
            raise ValueError
        alignment=data.get("alignment")
        normalized=data.get("normalized_alignment")
        if not valid_alignment(alignment) and not valid_alignment(normalized):
            raise ValueError
        # Expressive models return timestamps for the audio tag as well.
        # Strip it from the character alignment (but retain the absolute times).
        # Lip sync and interruption anchors must refer to displayed dialogue.
        if prefix or selected:
            def strip_tag(a):
                if not valid_alignment(a):return None
                chars=a["characters"];joined="".join(chars)
                if joined==text:return a
                if joined==rendered and all(len(c)==1 for c in chars):
                    return {k:[a[k][i] for i in indices] for k in ("characters","character_start_times_seconds","character_end_times_seconds")}
                # Old provider behavior sometimes only exposes a leading tag.
                if prefix and joined.startswith(prefix) and not selected:
                    return {k:v[len(prefix):] for k,v in a.items() if k in {"characters","character_start_times_seconds","character_end_times_seconds"}}
                # Non-exact normalization is preserved for duration; the
                # timeline's anchor validator will decline unsafe speech cuts.
                return a
            alignment=strip_tag(alignment);normalized=strip_tag(normalized)
            if not valid_alignment(alignment) and not valid_alignment(normalized):raise ValueError
        timings=alignment if valid_alignment(alignment) else normalized
        loudness,gain=await asyncio.to_thread(measure_loudness,mp3)
        return SpeechResult(mp3,{"alignment":alignment if valid_alignment(alignment) else None,
                                 "normalized_alignment":normalized if valid_alignment(normalized) else None},
                            max(timings["character_end_times_seconds"]),len(timings["characters"]),
                            round((perf_counter()-start)*1000),loudness,gain)
    except (KeyError,TypeError,ValueError,AttributeError,binascii.Error):
        raise SpeechError("ElevenLabs devolvió audio o sincronización con formato inesperado.") from None


def metadata(episode_id,index,plan,result,channel="audio"):
    path=f"/api/episodes/{episode_id}/turns/{index}/{channel}"
    return AudioMetadata(audio_url=path,alignment_url=path+"/alignment",
        voice_id=plan.voice_id,model_id=plan.model_id,
        duration_seconds=result.duration,character_count=result.characters,latency_ms=result.latency_ms,
        bytes=len(result.mp3),created_at=datetime.now(timezone.utc).isoformat(),loudness_lufs=result.loudness_lufs,normalization_gain=result.normalization_gain)
