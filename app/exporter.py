"""Finished-episode transcript and offline mix of already cached speech."""
import shutil
import subprocess
from pathlib import Path

from .dynamics import YIELD_LEAD_MS, YIELD_TAIL_MS
from .playback import effective_turn_pause
from . import soundstage, soundmix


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
    if listener and all(e.kind in {"backchannel","cut_in"} for e in listener):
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
    gain=(turn.voice_plan.output_gain if turn.voice_plan else 1)*getattr(getattr(turn,"audio",None),"normalization_gain",1)
    # Use the original assigned main gain, not the reduced ducking gain.
    before=main[0].model_copy(update={"start_ms":0,"end_ms":at,"source_start_ms":0,"gain":gain})
    after=main[-1].model_copy(update={"kind":"resume","start_ms":resume,"end_ms":resume+length-at,
                                     "source_start_ms":at,"gain":gain})
    cue=cue.model_copy(update={"start_ms":at+lead,"end_ms":at+lead+duration,
                                "gain":(turn.interaction.voice_plan.output_gain if turn.interaction and turn.interaction.voice_plan else 1)*getattr(getattr(turn.interaction,"audio",None),"normalization_gain",1)})
    return [before,cue,after],after.end_ms


def _render_scene(turn,main,reaction,pcm,mix="clean"):
    # Regular turns play the complete MP3; dynamic scenes use the original
    # timeline or a serialized variant for the clean export.
    if (not turn.interaction or len(turn.timeline)<=1) and not (mix=="live" and turn.sound_cues and turn.timeline):
        gain=(turn.voice_plan.output_gain if turn.voice_plan else 1)*getattr(getattr(turn,"audio",None),"normalization_gain",1)
        _ffmpeg(["-i",str(main),"-af",f"volume={gain}","-ac","1","-ar",str(RATE),"-f","s16le",str(pcm)])
        return
    events,duration=clean_timeline(turn) if mix=="clean" else ([e for e in turn.timeline if e.channel and e.end_ms>e.start_ms],turn.timeline_duration_ms)
    if mix=="live":duration=(duration or 0)+getattr(turn,"sound_tail_ms",0)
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
            # Brief edge fades only on modern cut-ins, identical source
            # ranges and schedule in both exports. Legacy renders unchanged.
            fade=""
            span=end-start
            cut=next((c for c in events if c.kind=="cut_in"),None)
            if cut:
                fi=min(span//2,_samples(50 if event.kind=="cut_in" else 120 if event.kind=="resume" else 12))
                fo=min(span//2,_samples(70 if event.kind=="cut_in" else 40 if channel=="main" and event.start_ms<cut.start_ms<event.end_ms else 12))
                if fi>0:fade+=f",afade=t=in:ss=0:ns={fi}"
                if fo>0:fade+=f",afade=t=out:ss={span-fo}:ns={fo}"
            graph.append(f"[{name}]atrim=start_sample={source_start}:end_sample={source_start+end-start},"
                         f"asetpts=N/SR/TB,volume={event.gain}{fade},adelay={start}S,asetpts=N/SR/TB,"
                         f"apad=whole_len={total},atrim=end_sample={total},asetpts=N/SR/TB[{out}]")
            parts.append(f"[{out}]")
    if mix=="live":
        for j,cue in enumerate(turn.sound_cues):
            path=soundstage.asset_path(cue.asset_id)
            if not path or not cue.duration_ms or cue.start_ms>=duration:continue
            source=len(inputs)//2
            inputs.extend(["-i",str(path)])
            start=_samples(cue.start_ms);span=min(_samples(cue.duration_ms),_samples(duration)-start)
            total=_samples(duration)
            offset=_samples(cue.source_start_ms)
            fade_in=min(span//3,_samples(cue.fade_in_ms if cue.fade_in_ms is not None else 120 if cue.bed else 25))
            fade_out=min(span//3,_samples(cue.fade_out_ms if cue.fade_out_ms is not None else 120 if cue.bed else 65))
            duck_filter=""
            if cue.production in {"opening","closing"}:
                d0=max(fade_in,min(span,_samples(cue.duck_start_ms))) if cue.duck_gain<1 else fade_in
                d1=max(d0,min(span,_samples(cue.duck_end_ms))) if cue.duck_gain<1 else d0
                fade_out=min(max(0,span-d1),_samples(cue.fade_out_ms if cue.fade_out_ms is not None else 65))
                if d1>d0 and cue.duck_gain<1:
                    a,b=d0/RATE,d1/RATE
                    duck_filter=f",volume='if(lt(t,{a}),1,if(lt(t,{b}),1-({1-cue.duck_gain})*(t-{a})/({b-a}),{cue.duck_gain}))':eval=frame"
            if cue.loop_length_ms:
                loop=max(1,_samples(cue.loop_length_ms));phase=_samples(cue.loop_phase_ms)%loop
                clip=(f"atrim=start_sample={offset}:end_sample={offset+loop},asetpts=N/SR/TB,"
                      f"apad=whole_len={loop},aloop=loop=-1:size={loop},atrim=start_sample={phase}:end_sample={phase+span}")
            else:clip=f"atrim=start_sample={offset}:end_sample={offset+span}"
            # v2 stores the complete envelope (fades + speech ducking).
            # Legacy cues preserve the exact earlier production fade.
            envelope_filter=(",asetnsamples=n=256:p=0"+soundmix.ffmpeg_volume(cue.gain_envelope)) if cue.gain_envelope else (
                f"{duck_filter},afade=t=in:ss=0:ns={fade_in},afade=t=out:ss={span-fade_out}:ns={fade_out}")
            graph.append(f"[{source}:a]aformat=sample_fmts=fltp:sample_rates={RATE}:channel_layouts=mono,"
                         f"{clip},asetpts=N/SR/TB,volume={cue.gain}{envelope_filter},adelay={start}S,apad=whole_len={total},"
                         f"atrim=end_sample={total},asetpts=N/SR/TB[sfx{j}]")
            parts.append(f"[sfx{j}]")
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
                pause=effective_turn_pause(turn) if turn.oral_delivery or episode.request.track_playback or turn.studio_mix else turn.dialogue.voice.pause_after_ms
                samples=round(RATE*max(0,pause-(getattr(turn,"sound_tail_ms",0) if mix=="live" else 0))/1000)
                output.write(b"\x00\x00"*samples)
    if not joined.stat().st_size:raise ExportError("El episodio no tiene audio para exportar.")
    _ffmpeg(["-f","s16le","-ar",str(RATE),"-ac","1","-i",str(joined),
             "-c:a","libmp3lame","-b:a","128k",str(target)],limit=180)
    for f in (main,side,pcm,joined):f.unlink(missing_ok=True)
    return target

def render_broadcast_segment(episode,turn):
    """Render the already stored scene once into a streamable MP3 segment.
    No provider requests. Keep audio/voice mix in the same order as export.
    """
    import tempfile
    asset=episode.store.get_audio(episode.id,turn.index)
    if not asset or not turn.audio:raise ExportError("Falta el audio para transmitir.")
    with tempfile.TemporaryDirectory(prefix="gp-air-") as root:
        root=Path(root);main=root/"main.mp3";main.write_bytes(asset[0]);reaction=None
        voice=episode.store.get_reaction(episode.id,turn.index)
        if voice:reaction=root/"reply.mp3";reaction.write_bytes(voice[0])
        pcm=root/"scene.pcm";_render_scene(turn,main,reaction,pcm,"live")
        pause=effective_turn_pause(turn)
        with pcm.open("ab") as f:
            f.write(b"\0\0"*round(RATE*max(0,pause-getattr(turn,"sound_tail_ms",0))/1000))
        target=root/"stream.mp3"
        _ffmpeg(["-f","s16le","-ar",str(RATE),"-ac","1","-i",str(pcm),"-c:a","libmp3lame","-b:a","128k",
                 "-reservoir","0","-write_xing","0","-id3v2_version","0",str(target)])
        return target.read_bytes(),pcm.stat().st_size/(2*RATE)
