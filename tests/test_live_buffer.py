"""Rolling editorial reserve: real concurrency, delayed chat and restart safety."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import planner, providers, speech
from app.director import Episode
from app.live_buffer import ProgramBuffer, MAX_TURNS
from app.models import EpisodeRequest, CommentRequest
from app.profiles import default_profiles
from app.storage import Store


async def until(predicate, timeout=5):
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(.01)


def result(text,seconds=10):
    n=len(text)
    alignment={"characters":list(text),"character_start_times_seconds":[i*seconds/n for i in range(n)],
               "character_end_times_seconds":[(i+1)*seconds/n for i in range(n)]}
    return speech.SpeechResult(b"ID3-"+text.encode(),{"alignment":alignment,"normalized_alignment":None},seconds,n,10)


class RollingBufferTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name))
        self.buffers=[]

    async def asyncTearDown(self):
        tasks=[]
        for b in self.buffers:
            tasks.extend(t for t in [b.producer,b.chat_task,*b.audio_jobs.values()] if t and not t.done())
            b.close()
        if tasks:await asyncio.gather(*tasks,return_exceptions=True)

    async def episode(self, audio=True):
        req=EpisodeRequest(title="Un podcast de prueba",source_mode="podcast",source_kind="topic",
                           podcast_rhythm="dynamic",mode="demo",audio_enabled=audio)
        plan=await planner.create_plan(req,default_profiles());plan.approved=True
        e=Episode(req,store=self.store,plan=plan)
        self.store.save_episode(e)
        b=ProgramBuffer(e);e.program_buffer=b;self.buffers.append(b)
        return e,b

    async def test_multiple_texts_and_ready_head_do_not_wait_for_slow_future_audio(self):
        e,b=await self.episode()
        gate=asyncio.Event();started=[]
        async def synth(text,plan):
            started.append(text)
            if len(started)>3:await gate.wait()
            await asyncio.sleep(.015)
            return result(text)
        with patch.object(speech,"synthesize",side_effect=synth):
            b.start()
            await until(lambda:b.status()["warmup_ready"])
            self.assertGreaterEqual(b.status()["text_turns"],6)
            self.assertLessEqual(b.status()["text_turns"],MAX_TURNS)
            self.assertGreaterEqual(b.status()["ready_seconds"],25)
            self.assertEqual(len(e.turns),0)
            self.assertEqual(e.cursor,0)
            self.assertIsNone(self.store.get_audio(e.id,1))
            self.assertGreaterEqual(len(self.store.get_buffered(e.id)),6)
            head=b.next_entry()[1]
            self.assertTrue(head.mp3)
            self.assertEqual(b.head_audio(),head.mp3)
            self.assertEqual(len(e.turns),0)
            self.assertFalse(gate.is_set())
            # Even with the fourth TTS blocked, publish the first two.
            a=await asyncio.wait_for(b.consume(expected_index=1),.25)
            self.assertTrue(a.prefetched and a.audio)
            self.assertEqual(a.index,1)
            one,two=await asyncio.gather(b.consume(expected_index=2),b.consume(expected_index=2))
            self.assertEqual(sum(t is not None for t in (one,two)),1)
            self.assertEqual(len(e.turns),2)
            self.assertEqual(e.cursor,1)
            gate.set()
            await until(lambda:b.status()["ready_turns"]>=3)
            self.assertTrue(all(t.audio.audio_url.endswith(f"/turns/{t.index}/audio") for t in e.turns))

    async def test_slow_chat_never_blocks_program_and_pair_survives_restart(self):
        e,b=await self.episode()
        chat_gate=asyncio.Event();chat_started=asyncio.Event();calls=[]
        async def synth(text,plan):
            calls.append(text)
            if "Ana" in text:
                chat_started.set();await chat_gate.wait()
            await asyncio.sleep(.005)
            return result(text)
        with patch.object(speech,"synthesize",side_effect=synth):
            b.start()
            await until(lambda:b.status()["ready_turns"]>=4)
            await b.consume();await b.consume()
            self.assertEqual(e.cursor,1)
            comment=e.add_comment(CommentRequest(name="Ana",text="¿Qué opinan de esto?"))
            b.kick_chat()
            await asyncio.wait_for(chat_started.wait(),3)
            # Both chat audios must be ready; while blocked, a full main
            # exchange is aired instead, with no audience memory or progress loss.
            await until(lambda:b.status()["ready_turns"]>=2)
            a=await asyncio.wait_for(b.consume(),.2)
            z=await asyncio.wait_for(b.consume(),.2)
            self.assertTrue(a.script and z.script)
            self.assertEqual(e.turns_in_beat,2)
            self.assertEqual(comment.status,"pending")
            self.assertEqual(self.store.list_viewers("demo"),[])
            expected_text=b.main[0][1].turn.dialogue.text
            expected_key=b.main[0][0]
            chat_gate.set()
            await until(lambda:b.chat_ready() and b.status()["ready_turns"]>=1)
            b.pause()
            await until(lambda:not b.audio_jobs and b.producer is None)
            # Re-open the uncommitted reserve: all stored voices and both chat
            # lines can be used without any extra synthesis.
            reopened=Episode.restore(self.store.get_episode(e.id),self.store)
            restored=reopened.program_buffer;self.buffers.append(restored)
            self.assertTrue(restored.chat_ready())
            self.assertEqual(restored.main[0][0],expected_key)
            first=await restored.consume()
            self.assertEqual(first.action,"answer_comment")
            self.assertEqual(first.index,5)
            self.assertEqual(first.audio.audio_url,f"/api/episodes/{e.id}/turns/5/audio")
            self.assertEqual(reopened.turns_in_beat,2)
            # Restart after the first answer: second voice still comes first.
            reopened2=Episode.restore(self.store.get_episode(e.id),self.store)
            restored2=reopened2.program_buffer;self.buffers.append(restored2)
            second=await restored2.consume()
            self.assertEqual(second.action,"comment_followup")
            self.assertIn("volviendo",second.dialogue.text)
            self.assertEqual(second.index,6)
            self.assertEqual(reopened2.turns_in_beat,2)
            self.assertEqual(reopened2.comments[0].status,"answered")
            self.assertEqual(self.store.list_viewers("demo")[0]["replies"],2)
            resumed=await restored2.consume()
            self.assertEqual(resumed.dialogue.text,expected_text)
            self.assertEqual(resumed.index,7)
            self.assertEqual(resumed.audio.audio_url,f"/api/episodes/{e.id}/turns/7/audio")
            self.assertEqual(self.store.get_audio(e.id,7)[0],b"ID3-"+expected_text.encode())
            self.assertEqual(reopened2.turns_in_beat,3)
            self.assertEqual(len([t for t in reopened2.turns if t.script]),5)

    async def test_low_reserve_uses_reviewed_points_without_more_llm_calls(self):
        e,b=await self.episode()
        # Simulate an already-started autonomous episode with a depleted
        # reserve and a slow TTS backend. No new inference is needed to
        # rebuild editorial headroom.
        await e.step();await e.step()
        e.request=e.request.model_copy(update={"mode":"live","podcast_execution":"autonomous"})
        b.started=True
        gate=asyncio.Event()
        async def synth(text,plan):
            await gate.wait();return result(text)
        with patch.object(speech,"synthesize",side_effect=synth),patch.object(providers,"generate") as generate,patch.object(providers,"decide") as decide:
            b.start()
            await until(lambda:len(b.main)>=4)
            self.assertTrue(all(d.turn.script.delivery=="fallback" for _,d in b.main))
            self.assertTrue(all("Reserva" in d.turn.script.adaptation_note for _,d in b.main))
            self.assertEqual(generate.call_count,0)
            self.assertEqual(decide.call_count,0)
            # Pausing cannot start more remote work once the currently
            # scheduled (at most two) scenes finish.
            b.pause();gate.set()
            await until(lambda:not b.audio_jobs and b.producer is None)
            self.assertLessEqual(b.reserve()[0],2)
            self.assertFalse(b.active)

    async def test_text_reserve_finishes_in_order_without_charges_or_duplicate_slots(self):
        e,b=await self.episode(audio=False)
        expected=[(l.speaker,l.text) for s in e.plan.draft.segments for l in s.lines]
        b.start()
        while not e.complete:
            await until(lambda:b.status()["head_ready"])
            await b.consume()
        self.assertEqual([(t.speaker,t.dialogue.text) for t in e.turns],expected)
        self.assertEqual(self.store.get_buffered(e.id),[])
        self.assertEqual(e.buffer_status()["status"],"finished")

    async def test_guide_short_warmup_delayed_chat_and_resume(self):
        # Same settings as the real operator's report: one short free guide.
        req=EpisodeRequest(title="Perlita la berrinchuda",guide="Perlita tiene muchos juguetes y no quiere prestarlos a Gizmito.",source_mode="guide",mode="demo",audio_enabled=True,dynamic_enabled=False)
        e=Episode(req,store=self.store);self.store.save_episode(e)
        b=ProgramBuffer(e);e.program_buffer=b;self.buffers.append(b)
        gate=asyncio.Event();started=0
        async def synth(text,plan):
            nonlocal started
            started+=1
            if started>2:await gate.wait()
            return result(text,12)
        with patch.object(speech,"synthesize",side_effect=synth):
            b.start()
            await until(lambda:b.reserve()[0]==2)
            self.assertTrue(b.status()["head_ready"])
            self.assertFalse(b.status()["warmup_ready"])
            self.assertFalse(e.turns)
            gate.set()
            await until(lambda:b.status()["warmup_ready"])
            self.assertGreaterEqual(b.reserve()[0],3)
            self.assertGreaterEqual(b.reserve()[1],25)
            await b.consume();await b.consume()
            self.assertEqual(e.cursor,0) # single section, still in progress
            c=e.add_comment(CommentRequest(name="Carlos",text="¿Y el osito?"))
            b.kick_chat()
            await until(lambda:b.chat_ready())
            key=b.main[0][0];expected=b.main[0][1].turn.dialogue.text
            self.assertEqual((await b.consume()).action,"answer_comment")
            self.assertEqual((await b.consume()).action,"comment_followup")
            self.assertEqual(c.status,"answered")
            self.assertEqual(b.main[0][0],key)
            self.assertEqual((await b.consume()).dialogue.text,expected)
            while not e.complete:
                await until(lambda:b.status()["head_ready"])
                await b.consume()
            self.assertEqual(len(e.turns),7)
            self.assertEqual(len([t for t in e.turns if t.action not in {"answer_comment","comment_followup"}]),5)
            self.assertEqual(self.store.get_buffered(e.id),[])

    async def test_story_queue_remains_literal_after_restore(self):
        req=EpisodeRequest(title="Relato",guide="La puerta estaba cerrada. "+("La llave azul quedó en la mesa. "*40)+"Fin.",source_mode="story_read",mode="demo",audio_enabled=False)
        e=Episode(req,store=self.store);self.store.save_episode(e)
        b=ProgramBuffer(e);e.program_buffer=b;self.buffers.append(b)
        b.start();await until(lambda:b.status()["warmup_ready"])
        self.assertFalse(e.turns)
        await b.consume()
        b.pause();await until(lambda:b.producer is None)
        e2=Episode.restore(self.store.get_episode(e.id),self.store)
        b2=e2.program_buffer;self.buffers.append(b2)
        b2.start()
        while not e2.complete:
            await until(lambda:b2.status()["head_ready"])
            await b2.consume()
        lines=[t for t in e2.turns if t.story]
        self.assertEqual([t.dialogue.text for t in lines],[f.text for f in e2.story_fragments])
        self.assertTrue(all(t.speaker==req.narrator for t in lines))

    async def test_format_recovery_does_not_publish_failed_turn(self):
        req=EpisodeRequest(title="Pauta libre",guide="Los juguetes de los dos hermanos.",source_mode="guide",mode="live",audio_enabled=False)
        e=Episode(req,store=self.store);self.store.save_episode(e)
        b=ProgramBuffer(e);e.program_buffer=b;self.buffers.append(b)
        from app.director import demo_dialogue
        calls=0
        async def generate(speaker,ctx):
            nonlocal calls
            calls+=1
            if calls==1:raise providers.DialogueFormatError("JSON truncado")
            return demo_dialogue(speaker,ctx)
        async def decide(ctx,comment):
            return e.policy("narrate","ensayo")
        with patch.object(providers,"generate",side_effect=generate),patch.object(providers,"decide",side_effect=decide):
            b.start()
            await until(lambda:b.status()["warmup_ready"])
            self.assertEqual(len(e.turns),0)
            self.assertIsNone(b.error)
            first=await b.consume()
            self.assertEqual(first.index,1)
            self.assertGreater(calls,1)
