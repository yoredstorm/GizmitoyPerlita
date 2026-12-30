"""Inspect stored live mixes and scene timing without synthesis or model calls.

Decoded sample peaks are not true-peak measurements. Silence is evidence of
low amplitude, not proof of an awkward pause or naturalness.
"""
from array import array
import math
import subprocess
from . import exporter
from .playback import effective_turn_pause

def db(value):
    return round(20*math.log10(value/32768),2) if value else None

def analyze_pcm(raw,rate=44100):
    samples=array("h");samples.frombytes(raw[:len(raw)//2*2])
    if not samples:return {"status":"empty"}
    n=len(samples);peak=max(abs(x) for x in samples);rms=math.sqrt(sum(x*x for x in samples)/n)
    clipping=sum(abs(x)>=32760 for x in samples)
    window=max(1,rate//10);threshold=32768*10**(-45/20)
    silent=longest=run=0
    for start in range(0,n,window):
        part=samples[start:start+window]
        quiet=math.sqrt(sum(x*x for x in part)/len(part))<threshold
        if quiet:run+=len(part);silent+=len(part);longest=max(longest,run)
        else:run=0
    return {"status":"measured","duration_ms":round(n*1000/rate),"sample_peak_dbfs":db(peak),
            "rms_dbfs":db(rms),"near_clipped_samples":clipping,"near_clipped_fraction":round(clipping/n,7),
            "quiet_fraction":round(silent/n,3),"longest_quiet_ms":round(longest*1000/rate),
            "measurement":"Pico de muestras decodificadas y RMS; no true peak/LUFS ni naturalidad."}

def analyze_mp3(data):
    try:
        proc=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-i","pipe:0","-ac","1","-ar","44100","-f","s16le","pipe:1"],
                            input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=20,check=True)
        return analyze_pcm(proc.stdout)
    except (OSError,subprocess.SubprocessError):return {"status":"unavailable"}

def scene_clock(turn):
    if not turn.audio:return None
    voice=turn.timeline_duration_ms if turn.timeline_duration_ms is not None else round(turn.audio.duration_seconds*1000)
    tail=max(0,turn.sound_tail_ms)
    pause=effective_turn_pause(turn)
    return {"voice_ms":voice,"tail_ms":tail,"pause_ms":pause,"total_ms":voice+max(tail,pause)}

def timeline_checks(turn):
    if not turn.audio:return {"status":"missing_audio","warnings":[]}
    clock=scene_clock(turn);events=turn.timeline
    warnings=[];overlap=0
    main=[e for e in events if e.channel=="main" and e.end_ms>e.start_ms]
    listener=[e for e in events if e.channel=="listener" and e.end_ms>e.start_ms]
    if events and not main:warnings.append("Falta la pista principal de la línea temporal.")
    if listener and not (turn.interaction and turn.interaction.audio):warnings.append("Falta la pista de reacción.")
    for e in main+listener:
        if e.end_ms>clock["voice_ms"]+35:warnings.append("Evento de voz fuera de duración de escena.")
    # Compare contiguous source coverage and intended simultaneous speech.
    covered=0
    for e in sorted(main,key=lambda e:e.source_start_ms):
        if e.source_start_ms>covered+35:warnings.append("Hueco en las muestras de la voz principal.")
        if e.source_start_ms<covered-35:warnings.append("Repetición de muestras de voz principal.")
        covered=max(covered,e.source_start_ms+e.end_ms-e.start_ms)
    if main and abs(covered-round(turn.audio.duration_seconds*1000))>100:warnings.append("Cobertura principal difiere de duración de origen.")
    for a in main:
        for b in listener:
            span=max(0,min(a.end_ms,b.end_ms)-max(a.start_ms,b.start_ms))
            overlap+=span
            if span>35 and not (b.kind in {"cut_in","backchannel"} or turn.interaction and turn.interaction.kind=="overlap"):
                warnings.append("Solapamiento no identificado como actuación prevista.")
    return {"status":"checked","clock":clock,"overlap_ms":overlap,"warnings":list(dict.fromkeys(warnings))}

def report(episode,start=1,limit=12):
    rows=[];offset=0
    # Clock is derived from the same timeline/pause as export, not browser/network time.
    for t in list(episode.turns):
        c=scene_clock(t);begin=offset
        offset=offset+c["total_ms"] if c and offset is not None else None
        if t.index<start or len(rows)>=limit:continue
        result={"turn":t.index,"speaker":t.speaker,"planned_start_ms":begin,"planned_end_ms":offset,**timeline_checks(t)}
        if c:
            try:
                data,duration=exporter.render_broadcast_segment(episode,t)
                result["mix"]=analyze_mp3(data)
                result["rendered_pcm_ms"]=round(duration*1000)
                if abs(duration*1000-c["total_ms"])>100:result["warnings"].append("Duración renderizada difiere del reloj previsto.")
                if result["mix"].get("near_clipped_samples",0):result["warnings"].append("Pico de muestras cercano a saturación.")
            except exporter.ExportError:result["mix"]={"status":"unavailable"}
        rows.append(result)
    return {"version":1,"turns":rows,"next_start":rows[-1]["turn"]+1 if rows and rows[-1]["turn"]<len(episode.turns) else None,
            "total_planned_ms":offset,"measured":sum(r.get("mix",{}).get("status")=="measured" for r in rows),
            "note":"Render de medios guardados; no se generan voces ni se mide naturalidad percibida."}
