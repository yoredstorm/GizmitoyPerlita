"""Single-owner station: independent frames, paced neutral wait, retry and safe replay."""
import asyncio
import logging
import os
from datetime import datetime, timezone
from time import monotonic

from . import exporter, stream_audio, telemetry
from .live_buffer import ProgramBuffer
from .gateway import settings_int

log=logging.getLogger(__name__)
ACTIVE={"scheduled","warming","on_air","recovering"}
END=None
WAIT_DETAIL="Ronda de audiencia · esperando comentarios aprobados o siguiente tema."

def listener_limit():return settings_int("PODCAST_MAX_LISTENERS",25,1,500)

def recovery_window():
    try:return max(30,min(1800,int(os.getenv("PODCAST_BROADCAST_RECOVERY_SECONDS","300"))))
    except ValueError:return 300

class Broadcast:
    def __init__(self,episode,scheduled_at):
        self.ep=episode;self.scheduled_at=scheduled_at
        self.state="scheduled";self.detail="";self.task=None;self.subscribers=set()
        self.current_turn=None;self.stop_requested=False;self.shutdown_requested=False
        self.started_at=None;self.underruns=0;self.max_lag=0;self.next_clock=None
        self.quiet=None;self.wait_seconds=0.;self.recovery_seconds=0.;self.retries=0;self.disconnected_listeners=0
        self.packet_count=0

    def status(self):
        return {"state":self.state,"scheduled_at":self.scheduled_at.isoformat(),
                "detail":self.detail,"current_turn":self.current_turn,
                "listeners":len(self.subscribers),"listener_limit":listener_limit(),"started_at":self.started_at,
                "reserve":self.ep.buffer_status(),"underruns":self.underruns,"max_lag_ms":round(self.max_lag*1000),
                "stream_url":f"/api/episodes/{self.ep.id}/broadcast/stream",
                "completed_turns":sum(bool(t.airing_completed_at) for t in self.ep.turns),
                "wait_seconds":round(self.wait_seconds,2),"recovery_seconds":round(self.recovery_seconds,2),
                "retries":self.retries,"disconnected_listeners":self.disconnected_listeners,
                "sent_packets":self.packet_count}

    def transition(self,state,detail=""):
        if self.state==state and self.detail==detail and self.task:return
        self.state=state;self.detail=detail
        self.ep.store.save_broadcast(self.ep.id,self.scheduled_at.isoformat(),state,detail)

    def start(self):
        self.transition("scheduled");self.task=asyncio.create_task(self.run());return self.status()

    def _send(self,data):
        if data is not END:self.packet_count+=1
        for q in list(self.subscribers):
            try:q.put_nowait(data)
            except asyncio.QueueFull:
                self.subscribers.discard(q);self.disconnected_listeners+=1
                while not q.empty():q.get_nowait()
                q.put_nowait(END)

    def subscribe(self):
        if len(self.subscribers)>=listener_limit():return None
        q=asyncio.Queue(maxsize=30);self.subscribers.add(q);return q

    async def unsubscribe(self,q):self.subscribers.discard(q)

    async def stream(self,q=None):
        if q is None:q=self.subscribe()
        if q is None:return
        try:
            while self.state in ACTIVE or not q.empty():
                try:data=await asyncio.wait_for(q.get(),15)
                except asyncio.TimeoutError:
                    if self.state not in ACTIVE:return
                    continue
                if data is END:return
                yield data
        finally:self.subscribers.discard(q)

    async def _packet(self,data,duration):
        if self.stop_requested:raise asyncio.CancelledError
        now=monotonic()
        if self.next_clock is None:self.next_clock=now
        self.max_lag=max(self.max_lag,max(0,now-self.next_clock))
        # Do not send a burst to catch up after a slow disk or event loop.
        self.next_clock=max(now,self.next_clock)+duration
        self._send(data)
        await asyncio.sleep(max(0,self.next_clock-monotonic()))

    async def _idle(self,kind):
        if self.quiet is None:self.quiet=await asyncio.to_thread(stream_audio.quiet_packet)
        data,seconds=self.quiet
        await self._packet(data,seconds)
        if kind=="audience":self.wait_seconds+=seconds
        elif kind=="recovery":self.recovery_seconds+=seconds

    async def wait_ready(self,b,warm=False):
        deadline=monotonic()+recovery_window();next_retry=0.;failure_count=0;starved=False
        while not self.stop_requested:
            status=b.status()
            if status["head_ready"] and (not warm or status["warmup_ready"]):return
            if status["status"]=="waiting_audience":
                state=status.get("show",{})
                remaining=state.get("final_idle_remaining")
                detail=("Descanso del productor · audio neutro." if state.get("phase")=="break"
                        else f"Última ronda · despedida en {remaining}s si no llegan comentarios." if remaining is not None
                        else WAIT_DETAIL)
                self.transition("on_air",detail)
                deadline=monotonic()+recovery_window();failure_count=0;next_retry=0.;starved=False
                b.kick();await self._idle("audience");continue
            now=monotonic()
            error=status["generation_error"] or status["reserve_audio_error"] or status.get("audio_error")
            if not warm and not starved:
                self.underruns+=1;starved=True
            if error:
                if now>=deadline:
                    raise RuntimeError("Recuperación agotada. La reserva queda guardada; reanuda desde la cabina.")
                if now>=next_retry:
                    failure_count+=1;self.retries+=1
                    delay=min(30,2**min(failure_count,5))
                    next_retry=now+delay
                    self.transition("recovering",f"Reintentando reserva · intento {failure_count}; no se pierde audio preparado.")
                    telemetry.event(self.ep.store,self.ep.id,"broadcast_retry",attempt=failure_count,backoff_seconds=delay)
                    b.start(retry=True)
            else:
                if now>=deadline:raise RuntimeError("La reserva no alcanzó el umbral dentro de la ventana de recuperación.")
                if not warm:self.transition("recovering","Esperando la siguiente intervención; transporte neutro.")
                b.kick()
            await self._idle("recovery" if error or not warm else "warmup")
        raise asyncio.CancelledError

    async def _render(self,turn):
        """Keep the transport alive even during slow FFmpeg. Retry same cached turn."""
        for attempt in range(3):
            task=asyncio.create_task(asyncio.to_thread(exporter.render_broadcast_segment,self.ep,turn))
            try:
                while not task.done():await self._idle("render")
                data,_=await task
                result=list(stream_audio.packets(data))
                if not result:raise exporter.ExportError("Segmento MP3 vacío.")
                return result
            except asyncio.CancelledError:
                task.cancel();await asyncio.gather(task,return_exceptions=True);raise
            except exporter.ExportError:
                if attempt==2:raise
                self.retries+=1;self.transition("recovering","Reintentando mezcla del mismo turno guardado.")
                until=monotonic()+2**attempt
                while monotonic()<until:await self._idle("recovery")

    async def _emit(self,turn):
        frames=await self._render(turn)
        self.current_turn=turn.index
        self.ep.mark_playback(turn.index,"started",turn.media_id)
        self.transition("on_air")
        for data,duration in frames:await self._packet(data,duration)
        self.ep.mark_playback(turn.index,"ended",turn.media_id)
        self.current_turn=None

    async def run(self):
        b=None
        try:
            self.quiet=await asyncio.to_thread(stream_audio.quiet_packet)
            while (self.scheduled_at-datetime.now(timezone.utc)).total_seconds()>0:
                await self._idle("scheduled")
            if self.stop_requested:return
            self.ep.require_plan();self.transition("warming")
            if self.ep.program_buffer is None:self.ep.program_buffer=ProgramBuffer(self.ep)
            b=self.ep.program_buffer;self.started_at=datetime.now(timezone.utc).isoformat()
            last=self.ep.turns[-1] if self.ep.turns else None
            pending=last if last and last.audio and not last.airing_completed_at else None
            if not self.ep.complete:b.start(retry=True)
            if pending:await self._emit(pending)
            if not self.ep.complete:await self.wait_ready(b,warm=not bool(pending))
            misses=0
            while not self.ep.complete and not self.stop_requested:
                await self.wait_ready(b)
                try:turn=await b.consume(expected_index=len(self.ep.turns)+1)
                except ValueError:
                    # The reserve can be pruned between readiness and commit.
                    # Never advance the cursor or fabricate a replacement.
                    misses+=1
                    if misses>=5:raise
                    b.kick();await self._idle("recovery");continue
                if turn:misses=0;await self._emit(turn)
                else:await self._idle("audience")
            if not self.stop_requested:self.transition("finished")
        except asyncio.CancelledError:
            if not self.shutdown_requested:self.transition("paused","La emisión se pausó; el turno sin confirmar se retomará.")
        except Exception as e:
            log.exception("Error de emisión de audio")
            self.transition("error",str(e)[:300] if isinstance(e,(RuntimeError,exporter.ExportError)) else "No se pudo continuar la emisión.")
        finally:
            if b:b.pause()
            telemetry.event(self.ep.store,self.ep.id,"broadcast_summary",wait_seconds=round(self.wait_seconds,2),
                            recovery_seconds=round(self.recovery_seconds,2),retries=self.retries,underruns=self.underruns,
                            max_lag_ms=round(self.max_lag*1000),disconnected_listeners=self.disconnected_listeners)
            self._send(END)

    async def stop(self,shutdown=False):
        self.shutdown_requested=shutdown;self.stop_requested=True
        if self.task and not self.task.done():
            self.task.cancel();await asyncio.gather(self.task,return_exceptions=True)
        if not shutdown and self.state in ACTIVE:self.transition("paused")
        return self.status()
