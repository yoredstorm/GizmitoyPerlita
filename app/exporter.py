"""Finished-episode transcript and offline mix of already cached speech."""
import shutil
import subprocess
from pathlib import Path


class ExportError(ValueError):
    pass


def available():
    return shutil.which("ffmpeg") is not None


def transcript(turns, labeled=True):
    """Export confirmed turns in order; include delivered spoken reactions.

    An overlapping reaction is placed at its textual anchor in the readable
    transcript. The MP3 preserves its actual overlap through the timeline.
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


def _seconds(ms):
    return f"{ms/1000:.6f}"


def _render_scene(turn,main,reaction,pcm):
    # Match browser behavior: regular turns play the complete MP3, while
    # dynamic scenes follow the stored timeline with cuts and mixed channels.
    if not turn.interaction or len(turn.timeline)<=1:
        gain=turn.voice_plan.output_gain if turn.voice_plan else 1
        _ffmpeg(["-i",str(main),"-af",f"volume={gain}","-ac","1","-ar",str(RATE),"-f","s16le",str(pcm)])
        return
    duration=turn.timeline_duration_ms
    events=[e for e in turn.timeline if e.channel and e.end_ms>e.start_ms]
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
            graph.append(f"[{name}]atrim=start={_seconds(event.source_start_ms)}:duration={_seconds(event.end_ms-event.start_ms)},"
                         f"asetpts=PTS-STARTPTS,volume={event.gain},adelay={event.start_ms},"
                         f"apad=whole_dur={_seconds(duration)},atrim=duration={_seconds(duration)}[{out}]")
            parts.append(f"[{out}]")
    joined="".join(parts)
    graph.append(f"{joined}amix=inputs={len(parts)}:normalize=0:dropout_transition=0,alimiter=limit=0.95:latency=1[out]")
    _ffmpeg([*inputs,"-filter_complex",";".join(graph),"-map","[out]","-ac","1","-ar",str(RATE),"-f","s16le",str(pcm)])


def render_mp3(episode,directory):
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
            try:_render_scene(turn,main,reaction,pcm)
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
