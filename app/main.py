from pathlib import Path
import sqlite3
import asyncio
import shutil
import tempfile
from typing import Literal
from starlette.background import BackgroundTask

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles

from .director import Episode
from .live_buffer import ProgramBuffer
from pydantic import Field
from .models import (EpisodeRequest, CommentRequest, Turn, Character, ProfileUpdate, ProfileSettings,
                     CharacterProfile, AudioMetadata, VoicePlan, Mode, StrictModel, PlanDraft, Genre, Tone, Voice, Acting,
                     IdeaRequest, StoryRequest)
from . import providers, speech, dynamics, planner, exporter, story_idea
from .profiles import default_profiles, default_profile, voice_plan, ELEVENLABS_MODEL, ELEVENLABS_EXPRESSIVE_MODEL
from .storage import get_store, ConflictError

app = FastAPI(title="Gizmito y Perlita · Estudio", version="0.8.2")
episodes: dict[str, Episode] = {}
export_lock=asyncio.Semaphore(1)

class AudioMode(StrictModel):
    enabled: bool

class PrepareRequest(StrictModel):
    expected_index: int = Field(ge=1)

class BufferStart(StrictModel):
    retry: bool = False

class BufferStep(StrictModel):
    expected_index: int = Field(ge=1)

class PlanUpdate(StrictModel):
    expected_revision: int = Field(ge=1)
    draft: PlanDraft

class PlanApproval(StrictModel):
    expected_revision: int = Field(ge=1)
    acknowledge_warning: bool = False

class PlanRefine(StrictModel):
    expected_revision: int = Field(ge=1)
    instruction: str = Field(min_length=3, max_length=400)

@app.exception_handler(sqlite3.Error)
async def storage_error(request: Request, exc: sqlite3.Error):
    return JSONResponse(status_code=503, content={"detail":"No se pudo guardar en la base local. Comprueba espacio y permisos del volumen de datos."})

def get_episode(episode_id: str):
    store=get_store()
    ep=episodes.get(episode_id)
    if ep and ep.store is store:
        return ep
    data=store.get_episode(episode_id)
    if data is None:
        raise HTTPException(404, "Episodio no encontrado.")
    ep=Episode.restore(data,store)
    episodes[episode_id]=ep
    return ep

def get_turn(ep, index):
    turn=next((t for t in ep.turns if t.index==index),None)
    if not turn:
        raise HTTPException(404,"Intervención no encontrada.")
    return turn

@app.get("/api/config")
async def config():
    novita, jev = providers.credentials_ready()
    return {"novita_configured": novita, "jev_configured": jev, "novita_model": providers.NOVITA_MODEL,
            "jev_model": providers.JEV_MODEL, "live_available": novita and jev,
            "elevenlabs_configured":speech.configured(),"elevenlabs_model":ELEVENLABS_MODEL,
            "expressive_model":ELEVENLABS_EXPRESSIVE_MODEL,"storage":"sqlite","audio_export_available":exporter.available()}

@app.get("/api/schema")
async def schema():
    return Turn.model_json_schema()

@app.get("/api/characters")
async def characters():
    return get_store().profiles()

@app.get("/api/characters/defaults")
async def defaults():
    return default_profiles()

@app.put("/api/characters/{character}")
async def update_character(character: Character, req: ProfileUpdate):
    try:
        return get_store().update_profile(character,req.expected_version,req.settings)
    except ConflictError as e:
        raise HTTPException(409,str(e)) from None

@app.post("/api/characters/{character}/preview")
async def preview(character: Character, settings: ProfileSettings | None = None, genre: Genre="casual", tone: Tone="warm", expressive: bool=False):
    profile=get_store().profiles()[character]
    settings=settings or profile.settings
    base=settings.voice
    plan=VoicePlan(voice_id=settings.voice_id,model_id=ELEVENLABS_MODEL,stability=base.stability,
                   similarity_boost=base.similarity_boost,style=base.style,speed=base.speed,
                   use_speaker_boost=base.use_speaker_boost)
    text=("¡Hola, soy Gizmito! Me encanta conversar con mi hermanita y con todos ustedes. ¿Nos acompañan?"
          if character=="gizmito" else "¡Hola, soy Perlita! Tengo una historia divertida que contarles. ¿Listos para empezar?")
    if expressive or genre!="casual" or tone!="warm":
        emotion="afraid" if genre=="horror" else "happy" if tone=="excited" else "curious"
        voice=Voice(tone=tone,pace=.9 if genre=="horror" else 1,pitch="normal",energy=.4 if genre=="horror" else .65,pause_after_ms=650)
        acting=Acting(emotion=emotion,intensity=.85,gesture="look_around" if genre=="horror" else "nod",look_at="other_host",ears="back" if genre=="horror" else "up",tail="still" if genre=="horror" else "slow")
        plan=voice_plan(CharacterProfile(character=character,version=profile.version,settings=settings),voice,acting,genre,expressive)
        if genre=="horror":
            text=("Escucha, hermanita... ¿oíste ese ruido? Creo que hay algo al otro lado de la puerta." if character=="gizmito" else
                  "Gizmito... te juro que escuché algo. No te alejes de mí, por favor.")
    try:
        result=await speech.synthesize(text,plan)
    except speech.SpeechError as e:
        raise HTTPException(e.status,str(e)) from None
    return Response(content=result.mp3,media_type="audio/mpeg",headers={"Cache-Control":"no-store"})

@app.get("/api/audience")
async def audience(mode: Mode="live"):
    return get_store().list_viewers(mode)

@app.get("/api/audience/history")
async def audience_history(key: str, mode: Mode="live"):
    return get_store().viewer_history(mode,key)

@app.delete("/api/audience")
async def forget_audience(key: str, mode: Mode="live"):
    return {"deleted_replies":get_store().forget_viewer(mode,key)}

@app.delete("/api/audience/reply")
async def forget_audience_reply(key: str, episode_id: str, turn_index: int, mode: Mode="live"):
    deleted=get_store().forget_reply(mode,key,episode_id,turn_index)
    if not deleted:
        raise HTTPException(404,"No se encontró ese recuerdo.")
    return {"deleted_replies":deleted}

@app.post("/api/ideas")
async def propose_idea(req: IdeaRequest):
    if req.mode=="live" and not all(providers.credentials_ready()):
        raise HTTPException(503, "Configura NOVITA_API_KEY y JEV_API_KEY en el servidor.")
    try:
        return await story_idea.propose_idea(req)
    except providers.ProviderError as e:
        raise HTTPException(502,str(e)) from None

@app.post("/api/stories")
async def write_story(req: StoryRequest):
    if req.mode=="live" and not all(providers.credentials_ready()):
        raise HTTPException(503, "Configura NOVITA_API_KEY y JEV_API_KEY en el servidor.")
    try:
        return await story_idea.write_story(req)
    except providers.ProviderError as e:
        raise HTTPException(502,str(e)) from None

@app.get("/api/episodes")
async def archive():
    return get_store().list_episodes()

@app.post("/api/episodes", status_code=201)
async def create(req: EpisodeRequest):
    if req.mode == "live" and not all(providers.credentials_ready()):
        raise HTTPException(503, "Configura NOVITA_API_KEY y JEV_API_KEY en el servidor.")
    if req.audio_enabled and not speech.configured():
        raise HTTPException(503,"Configura ELEVENLABS_API_KEY en el servidor o desactiva las voces.")
    store=get_store()
    episode = Episode(req,store=store)
    if episode.is_podcast:
        try:
            episode.set_plan(await planner.create_plan(req,store.profiles()))
        except providers.ProviderError as e:
            raise HTTPException(502,str(e)) from None
        except ValueError as e:
            raise HTTPException(422,str(e)) from None
    store.save_episode(episode)
    episodes[episode.id] = episode
    return episode.snapshot()

@app.get("/api/episodes/{episode_id}")
async def read(episode_id: str):
    return get_episode(episode_id).snapshot()

def editable_plan(episode,expected_revision):
    if not episode.is_podcast or not episode.plan:
        raise HTTPException(404,"No hay un guion editorial para este episodio.")
    if episode.turns or episode.prepared or episode.plan.approved:
        raise HTTPException(409,"El guion ya está aprobado o en emisión; crea otro episodio para cambiarlo.")
    if episode.plan.revision!=expected_revision:
        raise HTTPException(409,"El guion cambió. Recarga antes de editar.")

def persist_plan(episode,updated):
    previous=episode.plan
    episode.set_plan(updated)
    try:episode.store.save_episode(episode)
    except Exception:
        episode.set_plan(previous)
        raise
    return episode.snapshot()

@app.put("/api/episodes/{episode_id}/plan")
async def edit_plan(episode_id:str,req:PlanUpdate):
    episode=get_episode(episode_id)
    async with episode.lock:
        editable_plan(episode,req.expected_revision)
        try:updated=await planner.update_plan(episode.request,episode.plan,req.draft)
        except ValueError as e:raise HTTPException(422,str(e)) from None
        persist_plan(episode,updated)
    return episode.snapshot()

@app.post("/api/episodes/{episode_id}/plan/approve")
async def approve_plan(episode_id:str,req:PlanApproval):
    episode=get_episode(episode_id)
    async with episode.lock:
        editable_plan(episode,req.expected_revision)
        # Old unapproved live drafts must also pass the deterministic guard;
        # approved episodes remain historical and are not retroactively altered.
        if episode.request.mode=="live":
            try:planner.validate_draft(episode.plan.draft,episode.request,episode.plan.source_blocks)
            except ValueError as e:raise HTTPException(422,str(e)) from None
        warning=episode.plan.review in {"needs_revision","unavailable"}
        if warning and not req.acknowledge_warning:
            raise HTTPException(409,"Revisa las advertencias del guion antes de aprobarlo manualmente.")
        updated=episode.plan.model_copy(update={"approved":True,"approved_with_warning":warning})
        result=persist_plan(episode,updated)
    # The operation is complete when the lock is released.
    return episode.snapshot()

@app.post("/api/episodes/{episode_id}/plan/regenerate")
async def regenerate_plan(episode_id:str,req:PlanApproval):
    episode=get_episode(episode_id)
    async with episode.lock:
        editable_plan(episode,req.expected_revision)
        try:updated=await planner.create_plan(episode.request,episode.store.profiles(),episode.plan.revision+1)
        except providers.ProviderError as e:raise HTTPException(502,str(e)) from None
        except ValueError as e:raise HTTPException(422,str(e)) from None
        persist_plan(episode,updated)
    return episode.snapshot()

@app.post("/api/episodes/{episode_id}/plan/refine")
async def refine_plan(episode_id:str,req:PlanRefine):
    episode=get_episode(episode_id)
    async with episode.lock:
        editable_plan(episode,req.expected_revision)
        instruction=req.instruction.strip()
        if len(instruction)<3:
            raise HTTPException(422,"Escribe una indicación de al menos tres caracteres para afinar el guion.")
        try:updated=await planner.create_plan(episode.request,episode.store.profiles(),episode.plan.revision+1,instruction)
        except providers.ProviderError as e:raise HTTPException(502,str(e)) from None
        except ValueError as e:raise HTTPException(422,str(e)) from None
        persist_plan(episode,updated)
    return episode.snapshot()

@app.patch("/api/episodes/{episode_id}/audio-mode")
async def audio_mode(episode_id: str, req: AudioMode):
    episode=get_episode(episode_id)
    if episode.lock.locked() or episode.audio_busy:
        raise HTTPException(409,"Espera a que termine la generación en curso.")
    if req.enabled and not speech.configured():
        raise HTTPException(503,"Configura ELEVENLABS_API_KEY en el servidor.")
    previous=episode.request
    episode.request=previous.model_copy(update={"audio_enabled":req.enabled})
    try:
        episode.store.save_episode(episode)
    except Exception:
        episode.request=previous
        raise
    return episode.snapshot()

@app.patch("/api/episodes/{episode_id}/prefetch-mode")
async def prefetch_mode(episode_id: str, req: AudioMode):
    episode=get_episode(episode_id)
    previous=episode.request
    episode.request=previous.model_copy(update={"prefetch_enabled":req.enabled})
    if not req.enabled and episode.program_buffer:episode.program_buffer.pause()
    try:
        episode.store.save_episode(episode)
    except Exception:
        episode.request=previous
        raise
    return episode.snapshot()

def program_buffer(episode):
    try:episode.require_plan()
    except ValueError as exc:raise HTTPException(409,str(exc)) from None
    if episode.program_buffer is None:episode.program_buffer=ProgramBuffer(episode)
    return episode.program_buffer

@app.post("/api/episodes/{episode_id}/buffer")
async def start_buffer(episode_id:str,req:BufferStart|None=None):
    episode=get_episode(episode_id)
    if episode.lock.locked():raise HTTPException(409,"Espera a que termine la intervención en curso.")
    return program_buffer(episode).start(retry=bool(req and req.retry))

@app.get("/api/episodes/{episode_id}/buffer")
async def read_buffer(episode_id:str):
    episode=get_episode(episode_id)
    buffer=program_buffer(episode)
    if buffer.active:buffer.kick()
    return buffer.status()

def buffered_head(episode):
    if episode.program_buffer:
        entry=episode.program_buffer.next_entry()
        return entry[1] if entry and episode.program_buffer.ready(entry[1]) else None
    draft=episode.prepared
    return draft if draft and (draft.mp3 or not episode.request.audio_enabled) else None

@app.get("/api/episodes/{episode_id}/buffer/audio")
async def read_buffer_audio(episode_id:str):
    draft=buffered_head(get_episode(episode_id))
    if not draft or not draft.mp3:
        raise HTTPException(404,"Todavía no hay audio anticipado.")
    return Response(content=draft.mp3,media_type="audio/mpeg",headers={"Cache-Control":"no-store"})

@app.get("/api/episodes/{episode_id}/buffer/reaction")
async def read_buffer_reaction(episode_id:str):
    draft=buffered_head(get_episode(episode_id))
    if not draft or not draft.reaction_mp3:
        raise HTTPException(404,"Todavía no hay reacción anticipada.")
    return Response(content=draft.reaction_mp3,media_type="audio/mpeg",headers={"Cache-Control":"no-store"})

@app.post("/api/episodes/{episode_id}/buffer/pause")
async def pause_buffer(episode_id:str):
    episode=get_episode(episode_id)
    if episode.program_buffer:return episode.program_buffer.pause()
    return episode.buffer_status()

@app.post("/api/episodes/{episode_id}/buffer/step")
async def buffered_step(episode_id:str,req:BufferStep):
    episode=get_episode(episode_id)
    buffer=program_buffer(episode)
    if req.expected_index!=len(episode.turns)+1:
        return episode.snapshot()
    try:await buffer.consume(expected_index=req.expected_index)
    except ValueError as exc:raise HTTPException(409,str(exc)) from None
    return episode.snapshot()

@app.post("/api/episodes/{episode_id}/prepare")
async def prepare(episode_id: str, req: PrepareRequest | None = None):
    episode=get_episode(episode_id)
    try:
        if episode.program_buffer and (episode.program_buffer.active or episode.program_buffer.main or episode.program_buffer.chat):
            return episode.program_buffer.status()
        return await episode.prepare(req.expected_index if req else None)
    except providers.ProviderError as exc:
        raise HTTPException(502,str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from None

@app.post("/api/episodes/{episode_id}/comments", status_code=201)
async def add_comment(episode_id: str, req: CommentRequest):
    try:
        episode=get_episode(episode_id)
        comment=episode.add_comment(req)
        if episode.program_buffer:episode.program_buffer.kick_chat()
        return comment
    except ValueError as e:
        raise HTTPException(409, str(e)) from None

@app.post("/api/episodes/{episode_id}/step")
async def step(episode_id: str):
    episode = get_episode(episode_id)
    if episode.lock.locked():
        raise HTTPException(409, "Ya hay una generación en curso.")
    try:
        buffer=episode.program_buffer
        if buffer and (buffer.next_entry() or buffer.active):
            await buffer.consume(allow_text=not episode.request.prefetch_enabled)
        else:
            await episode.step()
    except providers.ProviderError as e:
        raise HTTPException(502, str(e)) from None
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    return episode.snapshot()

@app.post("/api/episodes/{episode_id}/turns/{index}/audio")
async def generate_audio(episode_id: str,index: int):
    episode=get_episode(episode_id)
    turn=get_turn(episode,index)
    if turn.audio:
        return turn.audio
    # A separate lock per published turn allows the next dialogue and its audio
    # to be prepared while this turn is being synthesized or played.
    audio_lock=episode.audio_locks.setdefault(index,asyncio.Lock())
    async with audio_lock:
        # Prevent duplicate TTS charges from concurrent requests or replays.
        if turn.audio:
            return turn.audio
        old=turn.model_copy(deep=True)
        turn.voice_plan=turn.voice_plan or voice_plan(episode.store.profiles()[turn.speaker],turn.dialogue.voice,turn.dialogue.performance,episode.request.genre,episode.request.voice_direction=="expressive")
        try:
            scene=await dynamics.synthesize_scene(turn,episode.audio_slots)
            dynamics.attach_scene(episode.id,turn,scene)
            episode.store.save_audio(episode,turn,scene.main.mp3,scene.main.alignment,scene.reaction)
        except Exception as e:
            # Preserve the previous object identity for concurrent callers.
            for key in type(turn).model_fields:
                setattr(turn,key,getattr(old,key))
            if isinstance(e,speech.SpeechError):
                raise HTTPException(e.status,str(e)) from None
            raise
        return turn.audio

@app.get("/api/episodes/{episode_id}/turns/{index}/reaction")
async def read_reaction(episode_id: str,index: int):
    episode=get_episode(episode_id)
    get_turn(episode,index)
    result=episode.store.get_reaction(episode_id,index)
    if result is None:
        raise HTTPException(404,"No hay voz de reacción guardada.")
    return Response(content=result[0],media_type="audio/mpeg",headers={"Cache-Control":"private, max-age=3600"})

@app.get("/api/episodes/{episode_id}/turns/{index}/reaction/alignment")
async def read_reaction_alignment(episode_id: str,index: int):
    episode=get_episode(episode_id)
    get_turn(episode,index)
    result=episode.store.get_reaction(episode_id,index)
    if result is None:
        raise HTTPException(404,"No hay sincronización de reacción guardada.")
    return result[1]

@app.get("/api/episodes/{episode_id}/turns/{index}/scene")
async def read_scene(episode_id: str,index: int):
    turn=get_turn(get_episode(episode_id),index)
    return turn

@app.get("/api/episodes/{episode_id}/turns/{index}/audio")
async def read_audio(episode_id: str,index: int):
    episode=get_episode(episode_id)
    get_turn(episode,index)
    result=episode.store.get_audio(episode_id,index)
    if result is None:
        raise HTTPException(404,"Todavía no hay audio para esta intervención.")
    return Response(content=result[0],media_type="audio/mpeg",headers={"Cache-Control":"private, max-age=3600"})

@app.get("/api/episodes/{episode_id}/turns/{index}/audio/alignment")
async def read_alignment(episode_id: str,index: int):
    episode=get_episode(episode_id)
    get_turn(episode,index)
    result=episode.store.get_audio(episode_id,index)
    if result is None:
        raise HTTPException(404,"Todavía no hay sincronización para esta intervención.")
    return result[1]

@app.get("/api/episodes/{episode_id}/transcript")
async def export_transcript(episode_id:str,style:Literal["dialogue","plain"]="dialogue"):
    episode=get_episode(episode_id)
    if not episode.complete:raise HTTPException(409,"Termina el episodio antes de exportar la transcripción completa.")
    return Response(exporter.transcript(episode.turns,style=="dialogue"),media_type="text/plain",
                    headers={"Content-Disposition":f'attachment; filename="episodio-{episode.id}.txt"',"Cache-Control":"no-store"})


@app.get("/api/episodes/{episode_id}/audio-completo")
async def export_audio(episode_id:str,mix:Literal["clean","live"]="clean"):
    episode=get_episode(episode_id)
    if not episode.complete:raise HTTPException(409,"Termina el episodio antes de exportar el audio.")
    if episode.audio_busy:raise HTTPException(409,"Espera a que termine la generación de voces.")
    missing=[t.index for t in episode.turns if not t.audio]
    if missing:raise HTTPException(409,f"Faltan {len(missing)} audios. Genera las voces faltantes antes de exportar.")
    if not exporter.available():raise HTTPException(503,"FFmpeg no está instalado en el servidor.")
    if export_lock.locked():raise HTTPException(409,"Ya se está exportando un episodio. Intenta de nuevo al terminar.")
    directory=tempfile.mkdtemp(prefix="gp-export-")
    try:
        async with export_lock,episode.lock:
            path=await asyncio.to_thread(exporter.render_mp3,episode,directory,mix)
    except exporter.ExportError as e:
        shutil.rmtree(directory,ignore_errors=True)
        raise HTTPException(422,str(e)) from None
    except BaseException:
        shutil.rmtree(directory,ignore_errors=True)
        raise
    return FileResponse(path,media_type="audio/mpeg",filename=f"episodio-{episode.id}-{'limpio' if mix=='clean' else 'en-vivo'}.mp3",
                        headers={"Cache-Control":"no-store"},background=BackgroundTask(shutil.rmtree,directory,ignore_errors=True))

@app.delete("/api/episodes/{episode_id}", status_code=204)
async def delete(episode_id: str):
    episode = get_episode(episode_id)
    if episode.lock.locked() or episode.audio_busy:
        raise HTTPException(409, "Espera a que termine la generación en curso.")
    if episode.program_buffer:episode.program_buffer.close()
    episode.store.delete_episode(episode_id)
    episodes.pop(episode_id,None)

app.mount("/assets", StaticFiles(directory=Path(__file__).parent / "assets"), name="portraits")
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="studio")
