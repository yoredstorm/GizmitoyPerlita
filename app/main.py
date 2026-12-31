from pathlib import Path
from datetime import datetime, timezone
import sqlite3
import base64
import asyncio
import os
import hmac
import re
import shutil
import tempfile
from typing import Literal
from starlette.background import BackgroundTask

from fastapi import FastAPI, HTTPException, Request, Header
from fastapi.responses import JSONResponse, Response, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .director import Episode
from .broadcast import Broadcast, ACTIVE
from .live_buffer import ProgramBuffer
from pydantic import Field
from .models import (EpisodeRequest, CommentRequest, CommentBatch, Turn, Character, ProfileUpdate, ProfileSettings,
                     CharacterProfile, AudioMetadata, VoicePlan, Mode, StrictModel, PlanDraft, Genre, Tone, Voice, Acting,
                     IdeaRequest, StoryRequest, SoundDirection, EditorialRating, ProducerPolicy, PromotionalSpot)
from . import dialogue_audio, providers, speech, dynamics, planner, exporter, story_idea, soundstage, media_identity, progress, persona, behavior, oral, studio, telemetry, gateway, audio_quality, costs, quality, access
from . import audience as audience_engine
from . import moderation, show
from .profiles import default_profiles, default_profile, voice_plan, ELEVENLABS_MODEL, ELEVENLABS_EXPRESSIVE_MODEL
from .storage import get_store, ConflictError

app = FastAPI(title="Gizmito y Perlita · Estudio", version="1.29.2")
app.add_middleware(progress.ProgressMiddleware)
app.add_middleware(access.StudioAccess)
episodes: dict[str, Episode] = {}
export_lock=asyncio.Semaphore(1)
broadcasts: dict[str,Broadcast]={}

def active_station_limit():return gateway.settings_int("PODCAST_MAX_ACTIVE_BROADCASTS",2,1,8)

class AudioMode(StrictModel):
    enabled: bool

class PrepareRequest(StrictModel):
    expected_index: int = Field(ge=1)

class BroadcastStart(StrictModel):
    scheduled_at: datetime | None = None

def station_owned(episode_id):
    job=broadcasts.get(episode_id)
    return bool(job and job.state in ACTIVE)

def require_local_transport(episode_id):
    if station_owned(episode_id):raise HTTPException(409,"La emisión del servidor controla este episodio. Páusala antes de usar el transporte local.")

@app.on_event("startup")
async def restore_broadcasts():
    await gateway.start()
    for row in get_store().pending_broadcasts():
        if sum(j.state in ACTIVE for j in broadcasts.values())>=active_station_limit():
            get_store().save_broadcast(row["episode_id"],row["scheduled_at"],"paused","Límite de estaciones activas. Reanuda manualmente.")
            continue
        try:
            ep=get_episode(row["episode_id"])
            job=Broadcast(ep,datetime.fromisoformat(row["scheduled_at"]))
            broadcasts[ep.id]=job;job.start()
        except (ValueError,HTTPException,TypeError):
            get_store().save_broadcast(row["episode_id"],row["scheduled_at"],"error","No se pudo restaurar la emisión.")

@app.on_event("shutdown")
async def shutdown_broadcasts():
    await asyncio.gather(*(job.stop(shutdown=True) for job in list(broadcasts.values())),return_exceptions=True)
    broadcasts.clear()
    tasks=[e.moderation_task for e in episodes.values() if e.moderation_task]
    for task in tasks:task.cancel()
    await asyncio.gather(*tasks,return_exceptions=True)
    await gateway.close()

@app.post("/api/episodes/{episode_id}/broadcast/start")
async def start_broadcast(episode_id:str,req:BroadcastStart|None=None):
    ep=get_episode(episode_id)
    if station_owned(episode_id):return broadcasts[episode_id].status()
    if sum(j.state in ACTIVE for j in broadcasts.values())>=active_station_limit():raise HTTPException(429,"Límite de estaciones activas; finaliza otra antes de iniciar.")
    if ep.lock.locked():raise HTTPException(409,"Espera la intervención en curso.")
    try:ep.require_plan()
    except ValueError as e:raise HTTPException(409,str(e)) from None
    if not ep.request.audio_enabled or not ep.request.prefetch_enabled:raise HTTPException(409,"Activa Voces y Anticipar para emitir desde el servidor.")
    if not exporter.available():raise HTTPException(503,"FFmpeg no está disponible.")
    if ep.complete and (not ep.turns or ep.turns[-1].airing_completed_at or not ep.request.track_playback):raise HTTPException(409,"El episodio ya terminó.")
    at=req.scheduled_at if req and req.scheduled_at else datetime.now(timezone.utc)
    if at.tzinfo is None:raise HTTPException(422,"Indica la zona horaria de la programación.")
    # Legacy turns lack playback receipts; never invent them. Resume the last cached turn.
    if not ep.request.track_playback:
        ep.request=ep.request.model_copy(update={"track_playback":True})
        ep.store.save_episode(ep)
    job=Broadcast(ep,at.astimezone(timezone.utc));broadcasts[ep.id]=job
    return job.start()

@app.get("/api/episodes/{episode_id}/broadcast")
async def broadcast_status(episode_id:str):
    ep=get_episode(episode_id);job=broadcasts.get(episode_id)
    if job:return job.status()
    row=ep.store.broadcast_record(ep.id)
    return {"state":row["state"] if row else "idle","detail":row["detail"] if row else "",
            "scheduled_at":row["scheduled_at"] if row else None,"listeners":0,
            "completed_turns":sum(bool(t.airing_completed_at) for t in ep.turns),
            "stream_url":f"/api/episodes/{episode_id}/broadcast/stream"}

@app.post("/api/episodes/{episode_id}/broadcast/pause")
async def pause_broadcast(episode_id:str):
    job=broadcasts.get(episode_id)
    if not job:raise HTTPException(404,"No hay emisión del servidor.")
    return await job.stop()

@app.get("/api/episodes/{episode_id}/broadcast/stream")
async def broadcast_stream(episode_id:str):
    job=broadcasts.get(episode_id)
    if not job or job.state not in ACTIVE:raise HTTPException(409,"No hay una emisión activa.")
    q=job.subscribe()
    if q is None:raise HTTPException(503,"La emisión alcanzó el límite de oyentes. Intenta de nuevo.",headers={"Retry-After":"5"})
    return StreamingResponse(job.stream(q),media_type="audio/mpeg",headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"},
                             background=BackgroundTask(job.unsubscribe,q))

class PlaybackReport(StrictModel):
    event: Literal["started","ended"]
    media_id: str | None = None

class SoundRating(StrictModel):
    asset_id: str
    rating: Literal["correct","too_quiet","too_loud","wrong_effect","wrong_timing"]

class EditorialFeedback(StrictModel):
    rating: EditorialRating | None

@app.post("/api/episodes/{episode_id}/turns/{index}/editorial-feedback")
async def rate_editorial_turn(episode_id:str,index:int,req:EditorialFeedback):
    ep=get_episode(episode_id)
    async with ep.lock:
        turn=get_turn(ep,index)
        if turn.comment_id or turn.action not in {"narrate","banter"}:
            raise HTTPException(422,"Valora una intervención del programa, no una respuesta al chat.")
        if ep.request.track_playback and ep.request.audio_enabled and not turn.airing_completed_at:
            raise HTTPException(409,"Espera a que esta intervención termine de emitirse.")
        previous=turn.editorial_feedback
        turn.editorial_feedback=req.rating
        try:ep.store.save_editorial_feedback(ep,turn,req.rating)
        except Exception:
            turn.editorial_feedback=previous;raise
    return {"index":index,"rating":req.rating}

@app.post("/api/episodes/{episode_id}/turns/{index}/sound-feedback")
async def rate_sound(episode_id:str,index:int,req:SoundRating):
    ep=get_episode(episode_id)
    async with ep.lock:
        turn=get_turn(ep,index)
        if not any(c.asset_id==req.asset_id for c in turn.sound_cues):raise HTTPException(404,"Efecto no encontrado en ese turno.")
        turn.sound_feedback[req.asset_id]=req.rating
        ep.store.save_episode(ep)
    return {"asset_id":req.asset_id,"rating":req.rating}


@app.post("/api/episodes/{episode_id}/turns/{index}/sound-missing")
async def rate_missing_sound(episode_id:str,index:int,req:SoundDirection):
    ep=get_episode(episode_id)
    async with ep.lock:
        turn=get_turn(ep,index)
        if turn.dialogue.text.count(req.anchor)!=1:raise HTTPException(422,"Selecciona una frase exacta que aparezca una sola vez en la intervención.")
        turn.sound_missing_feedback=req
        ep.store.save_episode(ep)
    return req

@app.get("/api/sounds")
async def sounds():
    return soundstage.public_catalog()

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
        moderation.kick(ep)
        return ep
    data=store.get_episode(episode_id)
    if data is None:
        raise HTTPException(404, "Episodio no encontrado.")
    ep=Episode.restore(data,store)
    episodes[episode_id]=ep
    moderation.kick(ep)
    return ep

def get_turn(ep, index):
    turn=next((t for t in ep.turns if t.index==index),None)
    if not turn:
        raise HTTPException(404,"Intervención no encontrada.")
    return turn

@app.get("/healthz",include_in_schema=False)
async def healthz():
    required,valid,_,_=access.settings()
    if required and not valid:raise HTTPException(503,"Configuración de acceso no válida.")
    with get_store().connect() as conn:conn.execute("SELECT 1").fetchone()
    return {"status":"ok"}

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

@app.get("/api/characters/traits")
async def character_traits():
    return persona.trait_catalog()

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

# An explicit, billable audition. Keep wording, voice IDs and model equal.
audition_lock=asyncio.Semaphore(1)
@app.post("/api/studio/dialogue-preview")
async def dialogue_preview(method: Literal["single","joint"]):
    if audition_lock.locked():raise HTTPException(409,"Ya hay una comparación en curso.")
    profiles=get_store().profiles()
    lines=[
        ("gizmito","A ver… ¿escuchaste ese ruido detrás de la puerta?"),
        ("perlita","Ajá. Era tu plato, pues. ¿Qué pensabas que era?"),
        ("gizmito","No, no… bueno, por un segundo pensé que había alguien."),
        ("perlita","¡Ay, Gizmito! Tú sí que tienes imaginación."),
    ]
    items=[]
    for character,text in lines:
        plan=voice_plan(profiles[character],Voice(tone="warm",pace=1,pitch="normal",energy=.60,pause_after_ms=350),
                        Acting(emotion="neutral",intensity=.45,gesture="idle",look_at="other_host",ears="neutral",tail="slow"),
                        "casual",True,natural=True,continuous=True)
        # This expressly requested preview uses the same compatible expressive
        # model for both approaches, even if a profile normally opts out.
        if ELEVENLABS_EXPRESSIVE_MODEL not in dialogue_audio.MODELS:
            raise HTTPException(422,"Configura eleven_v4 o eleven_v3 como modelo expresivo para la comparación.")
        plan=plan.model_copy(update={"model_id":ELEVENLABS_EXPRESSIVE_MODEL})
        items.append((text,plan))
    async with audition_lock:
        try:
            if method=="joint":
                result=await dialogue_audio.synthesize(items,split=False)
                mp3=result.audio
            else:
                clips=[]
                for text,plan in items:clips.append(await speech.synthesize(text,plan))
                mp3=await asyncio.to_thread(dialogue_audio.join_separate,clips)
        except speech.SpeechError as exc:raise HTTPException(exc.status,str(exc)) from None
    return Response(content=mp3,media_type="audio/mpeg",headers={"Cache-Control":"no-store"})

# Same situations for both hosts; use the draft settings without persisting them.
PERSONALITY_SCENARIOS={
    "threat":("horror","story","Se escuchó un golpe seco detrás de la puerta. No sabemos qué lo causó.",
              "Escuché el golpe y no alcancé a ver de dónde vino. Me inquieta que haya sido tan cerca.","worried"),
    "delay":("casual","topic","El otro presentador terminó una explicación extensa y propone revisar las dos opciones.",
             "Primero pensé que era mejor decidir rápido, pero después fui revisando cada detalle con calma, una opción a la vez, porque todavía estaba intentando entender cuál de las dos nos convenía más.","neutral"),
    "disagreement":("debate","topic","Ambos pueden elegir entre un camino tranquilo y otro desconocido; todavía no han decidido.",
                    "Yo prefiero tomar el camino conocido. Creo que es más prudente, aunque quizá tú tengas otra idea.","neutral"),
}

@app.post("/api/characters/{character}/behavior-preview")
async def behavior_preview(character: Character, settings: ProfileSettings | None = None,
                           scenario: Literal["threat","delay","disagreement"]="threat", audio: bool=True):
    profiles=get_store().profiles()
    saved=profiles[character]
    if settings is not None:
        profiles[character]=saved.model_copy(update={"settings":settings})
    profile=profiles[character]
    other="perlita" if character=="gizmito" else "gizmito"
    genre,kind,anchor,previous,emotion=PERSONALITY_SCENARIOS[scenario]
    situations=behavior.scene(genre,"banter",anchor,previous,emotion,kind)
    direction=behavior.refine_intent({"moment":"develop","recommended_intent":"interpret","intent_options":["interpret","advance","question","clarify","challenge","reassure"],"recent_intents":[],"reason":"Ensayo de la misma situación para ambas fichas."},profile,situations,prior_emotion=emotion)
    intent=direction["recommended_intent"]
    contract=behavior.contract(profile,situations,intent=intent)
    listener_contract=behavior.contract(profiles[other],situations,listener=True)
    context={"title":"Ensayo de personalidad","action":"banter","genre":genre,"genre_direction":dynamics.GENRES[genre],
             "source_kind":kind,"source_mode":"podcast","autonomous_turn":True,"phase":"body",
             "guide":anchor,"punto_aprobado":anchor,"current_section":anchor,"speaker":character,"listener":other,
             "previous_dialogue":[{"speaker":other,"action":"banter","text":previous,"emotion":emotion}],
             "character_profiles":persona.briefs(profiles),"conversation_style":"fluid","intention":intent,
             "interaction_kind":"none","sound_enabled":False,"behavior_contract":contract,"listener_contract":listener_contract,
             "oral_direction":oral.direction([],character,profile,profiles[other],genre=genre,action="banter",intent=intent,anchor=anchor)}
    try:
        generated=await providers.generate(character,context)
    except providers.ProviderError as e:
        raise HTTPException(502,str(e)) from None
    dialog=generated.dialogue.model_copy(deep=True)
    performance=behavior.apply_dialogue(dialog,contract,listener_contract)
    plan=voice_plan(profile,dialog.voice,dialog.performance,genre,expressive=True,natural=True,beats=dialog.vocal_beats)
    result={"scenario":scenario,"anchor":anchor,"previous":previous,"text":dialog.text,"intent":intent,
            "requirements":contract["requirements"],"performance":performance,"voice_speed":plan.speed,
            "draft":settings is not None,"profile_version":saved.version,"provider":"novita",
            "audio_base64":None,"audio_error":None}
    if audio:
        try:
            rendered=await speech.synthesize(dialog.text,plan)
            result["audio_base64"]=base64.b64encode(rendered.mp3).decode("ascii")
        except speech.SpeechError as e:
            result["audio_error"]=str(e)
    return JSONResponse(result,headers={"Cache-Control":"no-store"})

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

@app.get("/api/operations/{operation_id}")
async def operation_status(operation_id: str):
    state=progress.status(operation_id)
    if state is None:
        return JSONResponse({"detail":"Operación no encontrada."},404,headers={"Cache-Control":"no-store"})
    return JSONResponse(state,headers={"Cache-Control":"no-store"})

@app.post("/api/ideas")
async def propose_idea(req: IdeaRequest):
    if req.mode=="live" and not all(providers.credentials_ready()):
        raise HTTPException(503, "Configura NOVITA_API_KEY y JEV_API_KEY en el servidor.")
    try:
        return await story_idea.propose_idea(req,get_store().profiles())
    except providers.ProviderError as e:
        raise HTTPException(502,str(e)) from None

@app.post("/api/stories")
async def write_story(req: StoryRequest):
    if req.mode=="live" and not all(providers.credentials_ready()):
        raise HTTPException(503, "Configura NOVITA_API_KEY y JEV_API_KEY en el servidor.")
    try:
        return await story_idea.write_story(req,get_store().profiles())
    except providers.ProviderError as e:
        raise HTTPException(502,str(e)) from None

@app.get("/api/program-memory")
async def program_library(mode:Literal["demo","live"]="live",q:str=""):
    return get_store().program_library(mode,q[:500])

@app.get("/api/episodes/{episode_id}/evaluation")
async def episode_evaluation(episode_id:str):
    from . import program_memory
    ep=get_episode(episode_id)
    return {"evaluation":program_memory.evaluate(ep.checkpoint())}

@app.get("/api/episodes")
async def archive():
    return get_store().list_episodes()

@app.post("/api/episodes", status_code=201)
async def create(req: EpisodeRequest):
    if req.mode == "live" and not all(providers.credentials_ready()):
        raise HTTPException(503, "Configura NOVITA_API_KEY y JEV_API_KEY en el servidor.")
    if req.audio_enabled and not speech.configured():
        raise HTTPException(503,"Configura ELEVENLABS_API_KEY en el servidor o desactiva las voces.")
    progress.report("source","Preparando el material y la configuración")
    store=get_store()
    episode = Episode(req,store=store)
    if episode.is_podcast:
        try:
            episode.set_plan(await planner.create_plan(req,store.profiles(),sound_feedback=store.sound_examples(req.mode,req.genre) if req.sound_enabled else None,store=store,episode_id=episode.id))
        except providers.ProviderError as e:
            raise HTTPException(502,str(e)) from None
        except ValueError as e:
            raise HTTPException(422,str(e)) from None
    if studio.auto_approve(req,episode.plan):
        # Only validated editorial review (or explicitly offline rehearsal) can auto-approve.
        episode.plan.approved=True;episode.plan.approved_by_studio=True
    progress.report("save","Guardando el episodio")
    store.save_episode(episode)
    episodes[episode.id] = episode
    return episode.snapshot()

@app.get("/api/episodes/{episode_id}/audio-quality")
async def episode_audio_quality(episode_id:str,start:int=1,limit:int=12):
    ep=get_episode(episode_id)
    if not 1<=start or not 1<=limit<=12:raise HTTPException(422,"Rango de análisis inválido.")
    if not exporter.available():raise HTTPException(503,"FFmpeg no está disponible.")
    async with export_lock:
        return await asyncio.to_thread(audio_quality.report,ep,start,limit)

@app.get("/api/episodes/{episode_id}/diagnostics")
async def engine_diagnostics(episode_id:str):
    ep=get_episode(episode_id)
    rows=ep.store.engine_trace(ep.id)
    result=telemetry.report(rows,ep.turns)
    cost=costs.report(rows,ep.turns,mode=ep.request.mode)
    result.update(cost_usd=None if cost["partial"] else cost["known_cost_usd"],known_cost_usd=cost["known_cost_usd"],cost_note=cost["note"])
    result["publication_journal"]=ep.store.publication_journal(ep.id)[-20:]
    return result

@app.get("/api/episodes/{episode_id}/quality")
async def episode_quality(episode_id:str):
    ep=get_episode(episode_id)
    job=broadcasts.get(ep.id)
    return quality.report(ep,ep.store.engine_trace(ep.id),job.status() if job else None)

@app.get("/api/episodes/{episode_id}/costs")
async def episode_costs(episode_id:str):
    ep=get_episode(episode_id)
    return costs.report(ep.store.engine_trace(ep.id),ep.turns,mode=ep.request.mode)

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
    progress.report("save","Guardando el guion")
    previous=episode.plan
    if studio.auto_approve(episode.request,updated) and not updated.approved:
        updated=updated.model_copy(update={"approved":True,"approved_by_studio":True})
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
        try:
            with telemetry.episode_scope(episode,"editorial_review"):
                updated=await planner.update_plan(episode.request,episode.plan,req.draft)
        except ValueError as e:raise HTTPException(422,str(e)) from None
        persist_plan(episode,updated)
    return episode.snapshot()

@app.post("/api/episodes/{episode_id}/plan/review")
async def review_plan(episode_id:str,req:PlanApproval):
    episode=get_episode(episode_id)
    async with episode.lock:
        editable_plan(episode,req.expected_revision)
        try:
            with telemetry.episode_scope(episode,"editorial_review"):
                updated=await planner.recheck_plan(episode.request,episode.plan)
        except ValueError as e:raise HTTPException(422,str(e)) from None
        persist_plan(episode,updated)
    return episode.snapshot()

@app.post("/api/episodes/{episode_id}/plan/approve")
async def approve_plan(episode_id:str,req:PlanApproval):
    episode=get_episode(episode_id)
    async with episode.lock:
        editable_plan(episode,req.expected_revision)
        progress.report("validate","Comprobando la aprobación del guion")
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
        try:updated=await planner.create_plan(episode.request,episode.store.profiles(),episode.plan.revision+1,sound_feedback=episode.store.sound_examples(episode.request.mode,episode.request.genre) if episode.request.sound_enabled else None,store=episode.store,episode_id=episode.id)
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
        try:updated=await planner.create_plan(episode.request,episode.store.profiles(),episode.plan.revision+1,instruction,sound_feedback=episode.store.sound_examples(episode.request.mode,episode.request.genre) if episode.request.sound_enabled else None,store=episode.store,episode_id=episode.id)
        except providers.ProviderError as e:raise HTTPException(502,str(e)) from None
        except ValueError as e:raise HTTPException(422,str(e)) from None
        persist_plan(episode,updated)
    return episode.snapshot()

@app.patch("/api/episodes/{episode_id}/audio-mode")
async def audio_mode(episode_id: str, req: AudioMode):
    require_local_transport(episode_id)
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
    require_local_transport(episode_id)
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
    require_local_transport(episode_id)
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

@app.get("/api/episodes/{episode_id}/buffer/assets/{media_id}/{channel}")
async def immutable_buffer_audio(episode_id:str,media_id:str,channel:Literal["audio","reaction"]):
    if not re.fullmatch(r"[0-9a-f]{64}",media_id):raise HTTPException(404,"Audio no encontrado.")
    ep=get_episode(episode_id)
    audio=ep.program_buffer.audio_by_id(media_id,channel) if ep.program_buffer else None
    if not audio and ep.prepared and media_identity.for_draft(ep.prepared)==media_id:
        audio=ep.prepared.mp3 if channel=="audio" else ep.prepared.reaction_mp3
    # Publication can race a preload, but the immutable identifier survives.
    if not audio:
        turn=next((t for t in ep.turns if t.media_id==media_id),None)
        if turn:
            asset=ep.store.get_audio(ep.id,turn.index) if channel=="audio" else ep.store.get_reaction(ep.id,turn.index)
            audio=asset[0] if asset else None
    if not audio:raise HTTPException(404,"El audio anticipado ya no está disponible.")
    return Response(content=audio,media_type="audio/mpeg",headers={"Cache-Control":"private, max-age=86400","ETag":'"'+media_id+'-'+channel+'"'})

@app.post("/api/episodes/{episode_id}/turns/{index}/playback")
async def report_playback(episode_id:str,index:int,req:PlaybackReport):
    ep=get_episode(episode_id)
    require_local_transport(episode_id)
    async with ep.lock:
        try:turn=ep.mark_playback(index,req.event,req.media_id)
        except ValueError as e:raise HTTPException(409,str(e)) from None
        snapshot=ep.snapshot()
        return {"index":index,"started_at":turn.airing_started_at,"completed_at":turn.airing_completed_at,
                "relationship_state":snapshot.get("relationship_state"),"listening_state":snapshot.get("listening_state"),"narrative_progress":snapshot.get("narrative_progress"),
                "post_evaluation":snapshot.get("post_evaluation") if ep.complete else None}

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
    require_local_transport(episode_id)
    episode=get_episode(episode_id)
    if episode.program_buffer:return episode.program_buffer.pause()
    return episode.buffer_status()

@app.post("/api/episodes/{episode_id}/buffer/step")
async def buffered_step(episode_id:str,req:BufferStep):
    require_local_transport(episode_id)
    episode=get_episode(episode_id)
    buffer=program_buffer(episode)
    if req.expected_index!=len(episode.turns)+1:
        return episode.snapshot()
    try:await buffer.consume(expected_index=req.expected_index)
    except ValueError as exc:raise HTTPException(409,str(exc)) from None
    return episode.snapshot()

@app.post("/api/episodes/{episode_id}/prepare")
async def prepare(episode_id: str, req: PrepareRequest | None = None):
    require_local_transport(episode_id)
    episode=get_episode(episode_id)
    try:
        if episode.program_buffer and (episode.program_buffer.active or episode.program_buffer.main or episode.program_buffer.chat):
            return episode.program_buffer.status()
        return await episode.prepare(req.expected_index if req else None)
    except providers.ProviderError as exc:
        raise HTTPException(502,str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from None

@app.post("/api/episodes/{episode_id}/chat-ingress/batch",status_code=201)
async def ingest_chat_batch(episode_id:str,req:CommentBatch,authorization:str|None=Header(default=None)):
    token=os.getenv("PODCAST_CHAT_TOKEN","")
    if not token:raise HTTPException(503,"Configura PODCAST_CHAT_TOKEN para recibir chat externo.")
    if not authorization or not hmac.compare_digest(authorization,"Bearer "+token):raise HTTPException(401,"Credencial de chat inválida.")
    if any(r.platform=="sim" for r in req.messages):raise HTTPException(422,"Usa plataformas e identificadores externos.")
    ep=get_episode(episode_id)
    async with ep.lock:
        try:result=audience_engine.ingest_batch(ep,req.messages)
        except (ValueError,ConflictError) as exc:raise HTTPException(409,str(exc)) from None
    moderation.kick(ep)
    if ep.program_buffer:ep.program_buffer.kick_chat()
    return result

@app.post("/api/episodes/{episode_id}/chat-ingress",status_code=201)
async def ingest_chat(episode_id:str,req:CommentRequest,authorization:str|None=Header(default=None)):
    token=os.getenv("PODCAST_CHAT_TOKEN","")
    if not token:raise HTTPException(503,"Configura PODCAST_CHAT_TOKEN para recibir chat externo.")
    if not authorization or not hmac.compare_digest(authorization,"Bearer "+token):raise HTTPException(401,"Credencial de chat inválida.")
    if req.platform=="sim":raise HTTPException(422,"Usa plataforma e identificadores externos.")
    ep=get_episode(episode_id)
    try:
        if audience_engine.enabled(ep.request):
            async with ep.lock:
                result=audience_engine.ingest_batch(ep,[req])["results"][0]
                comment=next((c for c in ep.comments if c.id==result.get("comment_id")),None)
                if comment is None:raise ValueError("Comentario no incorporado: "+result["status"]+" ("+result.get("original_status",result["status"])+").")
        else:comment=ep.add_comment(req)
        moderation.kick(ep)
        if ep.program_buffer:ep.program_buffer.kick_chat()
        return comment
    except (ValueError,ConflictError) as e:raise HTTPException(409,str(e)) from None

@app.post("/api/episodes/{episode_id}/comments", status_code=201)
async def add_comment(episode_id: str, req: CommentRequest):
    if req.platform!="sim":raise HTTPException(422,"Para chat externo usa la entrada autenticada.")
    try:
        episode=get_episode(episode_id)
        comment=episode.add_comment(req)
        moderation.kick(episode)
        if episode.program_buffer:episode.program_buffer.kick_chat()
        return comment
    except ValueError as e:
        raise HTTPException(409, str(e)) from None

class ModerationReview(StrictModel):
    approve: bool

class TopicQueueRequest(StrictModel):
    title: str = Field(default="",max_length=140)
    guide: str = Field(default="",max_length=12000)
    source_kind: Literal["topic","story","factual"]="topic"
    source_episode_id: str | None=None
    priority: int=Field(default=0,ge=0,le=3)
    promotions: list[PromotionalSpot]=Field(default_factory=list,max_length=2)

class ProgramRequest(StrictModel):
    topics: list[TopicQueueRequest]=Field(default_factory=list,max_length=7)
    policy: ProducerPolicy | None=None

class ProgramEdit(StrictModel):
    order: list[str] | None=Field(default=None,max_length=7)
    policy: ProducerPolicy | None=None

@app.post("/api/episodes/{episode_id}/comments/{comment_id}/review")
async def review_comment(episode_id:str,comment_id:str,req:ModerationReview):
    ep=get_episode(episode_id)
    c=next((c for c in ep.comments if c.id==comment_id),None)
    if not c:raise HTTPException(404,"Comentario no encontrado.")
    old=c.model_copy(deep=True)
    try:
        moderation.manual(ep,c,req.approve);c.studio_attempts=0
        ep.store.save_episode(ep)
    except ValueError as exc:raise HTTPException(409,str(exc)) from None
    except Exception:
        for key in type(c).model_fields:setattr(c,key,getattr(old,key))
        raise
    if ep.program_buffer:ep.program_buffer.kick()
    return c

@app.get("/api/episodes/{episode_id}/show")
async def show_status(episode_id:str):
    ep=get_episode(episode_id)
    return {"show":show.state(ep),"comments":[c.model_dump() for c in ep.comments],
            "audience_queue":audience_engine.summary(ep),"turn_count":len(ep.turns)}

async def prepare_topic(ep,req):
    """Prepare approved editorial material without holding the live lock."""
    if req.source_episode_id:
        if req.source_episode_id==ep.id:raise ValueError("Elige un episodio diferente.")
        source=get_episode(req.source_episode_id)
        archived=source.topic_history[0] if source.topic_history else None
        cfg=dict(archived["config"]) if archived else source.request.model_dump()
        old_promos=cfg.get("promotions",[])
        cfg.update(mode=ep.request.mode,audio_enabled=ep.request.audio_enabled,prefetch_enabled=ep.request.prefetch_enabled,
                   track_playback=ep.request.track_playback,continuous_show=True,automatic_moderation=True,
                   promotions=[x.model_dump() for x in req.promotions])
        topic=EpisodeRequest.model_validate(cfg)
        from .models import EditorialPlan
        stored=EditorialPlan.model_validate(archived["plan"]) if archived and archived.get("plan") else source.plan if not archived else None
        # Past commercial authorization is not permission to rerun a campaign.
        plan=stored.model_copy(deep=True) if (old_promos==cfg["promotions"] and source.request.mode==topic.mode and stored
              and stored.approved and stored.review in {"grounded","demo"} and source.request.continuous_show) else None
    else:
        if not req.title.strip():raise ValueError("Escribe el título del siguiente tema.")
        if len(req.guide.strip())<10:raise ValueError("Añade el texto o pauta preparada (mínimo diez caracteres).")
        cfg=ep.request.model_dump()
        cfg.update(title=req.title,guide=req.guide,source_kind=req.source_kind,promotions=[x.model_dump() for x in req.promotions],extra_exchanges=0,target_minutes=None)
        topic=EpisodeRequest.model_validate(cfg);plan=None
    if topic.source_mode=="podcast" and plan is None:
        plan=await planner.create_plan(topic,ep.store.profiles(),store=ep.store,episode_id=ep.id)
        if plan.review not in {"grounded","demo"}:raise ValueError("JEV no validó el siguiente guion. No se incorporó; revisa el material.")
        plan.approved=True;plan.approved_by_studio=True
    return topic,plan,req.priority

@app.post("/api/episodes/{episode_id}/show/topics",status_code=201)
async def queue_topic(episode_id:str,req:TopicQueueRequest):
    ep=get_episode(episode_id)
    try:
        show.require_open(ep)
        if ep.topic_index+len(ep.topic_queue)>=show.MAX_TOPICS-1:raise ValueError("Límite de ocho temas por emisión.")
        prepared=await prepare_topic(ep,req)
        if episodes.get(ep.id) is not ep:raise ValueError("La emisión ya no existe.")
        async with ep.lock:identifier=show.enqueue(ep,*prepared)
        if ep.program_buffer:ep.program_buffer.kick()
        return {"id":identifier,"show":show.state(ep)}
    except providers.ProviderError as exc:raise HTTPException(502,str(exc)) from None
    except ValueError as exc:raise HTTPException(409,str(exc)) from None

@app.post("/api/episodes/{episode_id}/show/program",status_code=201)
async def prepare_program(episode_id:str,req:ProgramRequest):
    ep=get_episode(episode_id)
    try:
        show.require_open(ep)
        if ep.topic_index+len(ep.topic_queue)+len(req.topics)>=show.MAX_TOPICS:raise ValueError("Límite de ocho temas por emisión.")
        prepared=[]
        # Sequential preparation bounds model concurrency and preserves order;
        # the current programme keeps playing. Commit together only after all
        # content is valid; failed model work remains visible in cost telemetry.
        for i,topic in enumerate(req.topics,1):
            progress.report("producer",f"Preparando tema {i} de {len(req.topics)}",topic.title or "Episodio archivado")
            try:prepared.append(await prepare_topic(ep,topic))
            except (ValueError,providers.ProviderError) as exc:raise ValueError(f"Tema {i}: {exc}") from None
        if episodes.get(ep.id) is not ep:raise ValueError("La emisión ya no existe.")
        async with ep.lock:ids=show.enqueue_many(ep,prepared,req.policy)
        if ep.program_buffer:ep.program_buffer.kick()
        return {"ids":ids,"show":show.state(ep)}
    except ValueError as exc:raise HTTPException(409,str(exc)) from None

@app.patch("/api/episodes/{episode_id}/show/program")
async def edit_program(episode_id:str,req:ProgramEdit):
    ep=get_episode(episode_id)
    try:
        async with ep.lock:show.edit_queue(ep,order=req.order,new_policy=req.policy)
        if ep.program_buffer:ep.program_buffer.kick()
        return {"show":show.state(ep)}
    except ValueError as exc:raise HTTPException(409,str(exc)) from None

@app.delete("/api/episodes/{episode_id}/show/topics/{topic_id}")
async def drop_topic(episode_id:str,topic_id:str):
    ep=get_episode(episode_id)
    try:
        async with ep.lock:show.edit_queue(ep,remove=topic_id)
        if ep.program_buffer:ep.program_buffer.kick()
        return {"show":show.state(ep)}
    except ValueError as exc:raise HTTPException(409,str(exc)) from None

@app.post("/api/episodes/{episode_id}/show/finish")
async def finish_show(episode_id:str):
    ep=get_episode(episode_id)
    if not ep.request.continuous_show or ep.complete:raise HTTPException(409,"La emisión continua no está abierta.")
    async with ep.lock:
        old=(ep.finish_requested,ep.intermission_until);ep.finish_requested=True;ep.intermission_until=None
        try:ep.store.save_episode(ep)
        except Exception:ep.finish_requested,ep.intermission_until=old;raise
    if ep.program_buffer:ep.program_buffer.kick()
    return ep.snapshot()

@app.post("/api/episodes/{episode_id}/step")
async def step(episode_id: str):
    require_local_transport(episode_id)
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
            with telemetry.episode_scope(episode,"audio_manual"):
                scene=await dynamics.synthesize_scene(turn,episode.audio_slots)
            dynamics.attach_scene(episode.id,turn,scene,episode.turns[:index-1])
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
    require_local_transport(episode_id)
    episode = get_episode(episode_id)
    if episode.lock.locked() or episode.audio_busy:
        raise HTTPException(409, "Espera a que termine la generación en curso.")
    if episode.program_buffer:episode.program_buffer.close()
    if episode.moderation_task:episode.moderation_task.cancel()
    episode.store.delete_episode(episode_id)
    episodes.pop(episode_id,None)

app.mount("/assets", StaticFiles(directory=Path(__file__).parent / "assets"), name="portraits")
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="studio")
