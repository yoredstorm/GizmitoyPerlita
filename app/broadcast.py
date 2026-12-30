"""Audio-only station. A single server clock consumes the reserve independently
of the control page, streams cached speech/effects, and checkpoints delivery.
No OBS, images, or platform credentials are needed.
"""
import asyncio
import logging
from datetime import datetime, timezone
from time import monotonic

from . import exporter
from .live_buffer import ProgramBuffer

log=logging.getLogger(__name__)
ACTIVE={"scheduled","warming","on_air","recovering"}
END=None

class Broadcast:
    def __init__(self,episode,scheduled_at):
        self.ep=episode
        self.scheduled_at=scheduled_at
        self.state="scheduled"
        self.detail=""
        self.task=None
        self.subscribers=set()
        self.current_turn=None
        self.stop_requested=False
        self.shutdown_requested=False
        self.started_at=None
        self.underruns=0
        self.max_lag=0
        self.next_clock=None

    def status(self):
        return {"state":self.state,"scheduled_at":self.scheduled_at.isoformat(),
                "detail":self.detail,"current_turn":self.current_turn,
                "listeners":len(self.subscribers),"started_at":self.started_at,
                "reserve":self.ep.buffer_status(),"underruns":self.underruns,"max_lag_ms":round(self.max_lag*1000),
                "stream_url":f"/api/episodes/{self.ep.id}/broadcast/stream",
                "completed_turns":sum(bool(t.airing_completed_at) for t in self.ep.turns)}

    def transition(self,state,detail=""):
        self.state=state;self.detail=detail
        self.ep.store.save_broadcast(self.ep.id,self.scheduled_at.isoformat(),state,detail)

    def start(self):
        self.transition("scheduled")
        self.task=asyncio.create_task(self.run())
        return self.status()

    def _send(self,data):
        for q in list(self.subscribers):
            try:q.put_nowait(data)
            except asyncio.QueueFull:
                self.subscribers.discard(q)
                # Terminate a lagging listener rather than increase live delay.
                while not q.empty():q.get_nowait()
                q.put_nowait(END)

    async def stream(self):
        q=asyncio.Queue(maxsize=30)
        self.subscribers.add(q)
        try:
            while self.state in ACTIVE or not q.empty():
                try:data=await asyncio.wait_for(q.get(),15)
                except asyncio.TimeoutError:
                    if self.state not in ACTIVE:return
                    continue
                if data is END:return
                yield data
        finally:self.subscribers.discard(q)

    async def wait_ready(self,b,warm=False):
        retries=0;deadline=monotonic()+150;retried_at=0
        while not self.stop_requested:
            status=b.status()
            if status["head_ready"] and (not warm or status["warmup_ready"]):return
            if status["status"]=="waiting_audience":
                # Deliberate audience break, not an underrun. Keep listener
                # connections alive; do not fabricate speech or end the stream.
                if self.detail!="Ronda de audiencia · esperando comentarios aprobados o siguiente tema.":self.transition("on_air","Ronda de audiencia · esperando comentarios aprobados o siguiente tema.")
                deadline=monotonic()+150
                b.kick()
                await asyncio.sleep(.5)
                continue
            error=status["generation_error"] or status["reserve_audio_error"]
            if error and monotonic()-retried_at>=5:
                if retries>=3:raise RuntimeError(error)
                retries+=1;retried_at=monotonic()
                self.transition("recovering","Reintentando la reserva sin perder audio preparado.")
                b.start(retry=True)
            if monotonic()>deadline:raise RuntimeError("La reserva no alcanzó el umbral a tiempo.")
            b.kick()
            await asyncio.sleep(.25)
        raise asyncio.CancelledError

    async def _emit(self,turn):
        # Mark only after building a real, decodable audio segment.
        data,duration=await asyncio.to_thread(exporter.render_broadcast_segment,self.ep,turn)
        self.current_turn=turn.index
        self.ep.mark_playback(turn.index,"started",turn.media_id)
        self.transition("on_air")
        start=monotonic()
        if self.next_clock is not None:self.max_lag=max(self.max_lag,max(0,start-self.next_clock))
        # Pace bytes using the stored PCM duration. MP3 frames remain a
        # continuous stream; late subscribers join at the next decodable frame.
        step=max(1024, min(8192,round(len(data)*.25/max(.25,duration))))
        for offset in range(0,len(data),step):
            if self.stop_requested:raise asyncio.CancelledError
            self._send(data[offset:offset+step])
            target=start+duration*min(1,(offset+step)/len(data))
            await asyncio.sleep(max(0,target-monotonic()))
        self.next_clock=start+duration
        self.ep.mark_playback(turn.index,"ended",turn.media_id)
        self.current_turn=None

    async def run(self):
        b=None
        try:
            delay=(self.scheduled_at-datetime.now(timezone.utc)).total_seconds()
            if delay>0:await asyncio.sleep(delay)
            if self.stop_requested:return
            self.ep.require_plan()
            self.transition("warming")
            if self.ep.program_buffer is None:self.ep.program_buffer=ProgramBuffer(self.ep)
            b=self.ep.program_buffer
            self.started_at=datetime.now(timezone.utc).isoformat()
            # The only unconfirmed turn allowed after a restart is the last;
            # start that exact cached scene again, never generate a second copy.
            last=self.ep.turns[-1] if self.ep.turns else None
            pending=last if last and last.audio and not last.airing_completed_at else None
            if not self.ep.complete:b.start(retry=True)
            if pending:await self._emit(pending)
            if not self.ep.complete:await self.wait_ready(b,warm=not bool(pending))
            while not self.ep.complete and not self.stop_requested:
                if not b.status()["head_ready"] and not (self.ep.request.continuous_show and self.ep.topic_done):
                    self.underruns+=1;self.transition("recovering","Esperando la siguiente intervención; no se inventa audio.")
                await self.wait_ready(b)
                turn=await b.consume(expected_index=len(self.ep.turns)+1)
                if turn:await self._emit(turn)
            if not self.stop_requested:self.transition("finished")
        except asyncio.CancelledError:
            if not self.shutdown_requested:self.transition("paused","La emisión se pausó; el turno sin confirmar se retomará.")
        except Exception as e:
            log.exception("Error de emisión de audio")
            self.transition("error",str(e)[:300] if isinstance(e,(RuntimeError,exporter.ExportError)) else "No se pudo continuar la emisión.")
        finally:
            if b:b.pause()
            self._send(END)

    async def stop(self,shutdown=False):
        self.shutdown_requested=shutdown;self.stop_requested=True
        if self.task and not self.task.done():
            self.task.cancel();await asyncio.gather(self.task,return_exceptions=True)
        if not shutdown and self.state in ACTIVE:self.transition("paused")
        return self.status()
