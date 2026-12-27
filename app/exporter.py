"""Finished-episode transcript and offline mix of already cached speech."""
import shutil
import subprocess
from pathlib import Path

from .dynamics import YIELD_LEAD_MS, YIELD_TAIL_MS


class ExportError(ValueError):
    pass


def available():
    return shutil.which("ffmpeg") is not None


def transcript(turns, labeled=True):
    """Export confirmed turns in order; include delivered spoken reactions.

    A spoken listener cue is placed at its textual anchor in the readable
    transcript. Live MP3 keeps the stored scene timing, including legacy overlaps.
    Planned or degraded non-audible cues are not promoted to spoken words.
    """
    entries=[]
    for turn in turns:
        i=turn.interaction
        if i and i.text and i.audio and any(e.channel=="listener" for e in turn.timeline):
            cut=min(len(turn.dialogue.text),max(0,i.after_char))
            entries.extend([(turn.speaker,turn.dialogue.text[:cut]),
                            (i.character,i.text),(turn.speaker,turn.dialogue.text[cut:])])
        else:entries.append((turn.speaker,turn.dialogue.text))
    parts=[]
    for who,txt in entries:
        txt=txt.strip()
        if txt:parts.append(f"{who.capitalize()}: {txt}" if labeled else txt)
    return "\n\n".join(parts)+"\n"


RATE=44100
def _ffmpeg(args,limit=90):
    try:
        subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",*args],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=limit,check=True)
    except (OSError,subprocess.SubprocessError):
        raise ExportError("No se pudo procesar el audio guardado con FFmpeg.") from None


def _samples(ms):
    return round(ms*RATE/1000)


def clean_timeline(turn):
    """Serialize audible overlaps at the original source anchor.

    Preserve the main track's uninterrupted source samples, insert the cached
    listener clip between them, and restore normal main-track gain. Never
    modify the stored live scene. Already sequential scenes remain untouched.
    """
    events=[e for e in turn.timeline if e.channel and e.end_ms>e.start_ms]
    main=[e for e in events if e.channel=="main"]
    listener=[e for e in events if e.channel=="listener"]
    if not any(a.start_ms<b.end_ms and b.start_ms<a.end_ms for a in main for b in listener):
        return events,turn.timeline_duration_ms
    if len(listener)!=1 or not main:
        raise ExportError("La escena superpuesta no tiene una reacción individual válida.")
    cue=listener[0]
    # All stored overlap scenes have contiguous source ranges; the listener
    # begins at a phrase boundary. Map its timeline position to the source.
    hit=next((e for e in main if e.start_ms<=cue.start_ms<e.end_ms),None)
    if hit is None:raise ExportError("No se pudo ubicar la reacción dentro de la voz principal.")
    at=hit.source_start_ms+cue.start_ms-hit.start_ms
    length=max(e.source_start_ms+e.end_ms-e.start_ms for e in main)
    if not 0<at<length:raise ExportError("El ancla de la reacción está fuera del audio.")
    duration=cue.end_ms-cue.start_ms
    lead,tail=YIELD_LEAD_MS,YIELD_TAIL_MS
    resume=at+lead+duration+tail
    gain=turn.voice_plan.output_gain if turn.voice_plan else 1
    # Use the original assigned main gain, not the reduced ducking gain.
    before=main[0].model_copy(update={"start_ms":0,"end_ms":at,"source_start_ms":0,"gain":gain})
    after=main[-1].model_copy(update={"kind":"resume","start_ms":resume,"end_ms":resume+length-at,
                                     "source_start_ms":at,"gain":gain})
    cue=cue.model_copy(update={"start_ms":at+lead,"end_ms":at+lead+duration,
                                "gain":turn.interaction.voice_plan.output_gain if turn.interaction and turn.interaction.voice_plan else cue.gain})
    return [before,cue,after],after.end_ms


def _render_scene(turn,main,reaction,pcm,mix="clean"):
    # Regular turns play the complete MP3; dynamic scenes use the original
    # timeline or a serialized variant for the clean export.
    if not turn.interaction or len(turn.timeline)<=1:
        gain=turn.voice_plan.output_gain if turn.voice_plan else 1
        _ffmpeg(["-i",str(main),"-af",f"volume={gain}","-ac","1","-ar",str(RATE),"-f","s16le",str(pcm)])
        return
    events,duration=clean_timeline(turn) if mix=="clean" else ([e for e in turn.timeline if e.channel and e.end_ms>e.start_ms],turn.timeline_duration_ms)
    if not duration or not events:raise ExportError("La escena no tiene una línea temporal de audio válida.")
    if not any(e.channel=="main" for e in events):raise ExportError("Falta la pista principal de la escena.")
    inputs=["-i",str(main)]
    if any(e.channel=="listener" for e in events):
        if reaction is None:raise ExportError("Falta la pista de reacción de la escena.")
        inputs+=["-i",str(reaction)]
    graph=[];parts=[]
    for channel,source in (("main",0),("listener",1)):
        track=[e for e in events if e.channel==channel]
        if not track:continue
        names=[f"{channel}{i}" for i in range(len(track))]
        prefix=f"[{source}:a]aformat=sample_fmts=fltp:sample_rates={RATE}:channel_layouts=mono"
        if len(track)>1:prefix+=f",asplit={len(track)}"
        graph.append(prefix+"".join(f"[{name}]" for name in names))
        for j,(event,name) in enumerate(zip(track,names)):
            if event.end_ms>duration:raise ExportError("La línea temporal contiene un intervalo inválido.")
            out=f"part_{channel}_{j}"
            # Use sample counts and rebase timestamps AFTER the delay as
            # well as before. FFmpeg can otherwise carry a trimmed MP3 branch's
            # old PTS into apad/atrim, moving resumed speech back to time zero.
            start,end=_samples(event.start_ms),_samples(event.end_ms)
            source_start=_samples(event.source_start_ms)
            total=_samples(duration)
            graph.append(f"[{name}]atrim=start_sample={source_start}:end_sample={source_start+end-start},"
                         f"asetpts=N/SR/TB,volume={event.gain},adelay={start}S,asetpts=N/SR/TB,"
                         f"apad=whole_len={total},atrim=end_sample={total},asetpts=N/SR/TB[{out}]")
            parts.append(f"[{out}]")
    joined="".join(parts)
    graph.append(f"{joined}amix=inputs={len(parts)}:normalize=0:dropout_transition=0,alimiter=limit=0.95:latency=1[out]")
    _ffmpeg([*inputs,"-filter_complex",";".join(graph),"-map","[out]","-ac","1","-ar",str(RATE),"-f","s16le",str(pcm)])


def render_mp3(episode,directory,mix="clean"):
    if not available():raise ExportError("FFmpeg no está instalado. Reconstruye el contenedor o instala FFmpeg.")
    directory=Path(directory)
    joined=directory/"episode.pcm";target=directory/"episode.mp3"
    main=directory/"main.mp3";side=directory/"side.mp3";pcm=directory/"turn.pcm"
    with joined.open("wb") as output:
        for index,turn in enumerate(episode.turns):
            asset=episode.store.get_audio(episode.id,turn.index)
            if not asset or not turn.audio:raise ExportError(f"Falta el audio del turno {turn.index}.")
            main.write_bytes(asset[0])
            reaction=None
            if any(e.channel=="listener" for e in turn.timeline):
                voice=episode.store.get_reaction(episode.id,turn.index)
                if not voice:raise ExportError(f"Falta la reacción de voz del turno {turn.index}.")
                side.write_bytes(voice[0]);reaction=side
            try:_render_scene(turn,main,reaction,pcm,mix)
            except ExportError as e:raise ExportError(f"Turno {turn.index}: {e}") from None
            with pcm.open("rb") as source:shutil.copyfileobj(source,output)
            if index<len(episode.turns)-1:
                # Preserve editorial pauses but not network or operator delays.
                samples=round(RATE*turn.dialogue.voice.pause_after_ms/1000)
                output.write(b"\x00\x00"*samples)
    if not joined.stat().st_size:raise ExportError("El episodio no tiene audio para exportar.")
    _ffmpeg(["-f","s16le","-ar",str(RATE),"-ac","1","-i",str(joined),
             "-c:a","libmp3lame","-b:a","128k",str(target)],limit=180)
    for f in (main,side,pcm,joined):f.unlink(missing_ok=True)
    return target
