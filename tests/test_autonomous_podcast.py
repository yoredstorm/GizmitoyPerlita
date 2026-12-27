"""Autonomous turn decisions and non-overlapping episode export regressions."""
import asyncio
from array import array
from math import cos, sin, pi, hypot
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from app import dynamics, exporter, planner, providers, speech
from app.director import Episode, demo_dialogue
from app.models import CommentRequest, Decision, EpisodeRequest
from app.profiles import default_profiles
from app.storage import Store


class AutonomyTests(unittest.IsolatedAsyncioTestCase):
    async def make_episode(self, store=None):
        req=EpisodeRequest(title="La puerta",guide="La puerta estaba cerrada. El silencio era inquietante. Una sombra apareció.",
                           source_mode="podcast",source_kind="story",podcast_rhythm="dynamic",podcast_execution="autonomous",
                           genre="horror",dynamic_enabled=True)
        profiles=store.profiles() if store else default_profiles()
        plan=await planner.create_plan(req,profiles)
        plan.approved=True
        plan.draft.segments[0].lines[0].text="Abrimos el relato de la puerta."
        plan.draft.segments[0].lines[1].text="Me intriga la puerta."
        plan.draft.segments[1].lines[0].text="La puerta estaba cerrada."
        plan.draft.segments[1].lines[1].text="El silencio era inquietante."
        plan.draft.segments[1].lines[2].text="PISTA_FUTURA: una sombra apareció."
        plan.draft.segments[1].lines[3].text="La sombra era una pista."
        ep=Episode(req.model_copy(update={"mode":"live"}),store=store,plan=plan)
        if store:store.save_episode(ep)
        return ep

    async def test_each_personality_decides_and_live_dialogue_is_reviewed(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"db")
            ep=await self.make_episode(store)
            choices=[];contexts=[];review_count=[]
            async def decide(ctx,candidate):
                who=ctx["speaker"]
                choices.append((who,ctx))
                return Decision(provider="jev",action="banter",intent="question" if who=="perlita" else "advance",
                                comment_verdict="respond" if candidate else None,reason="Decisión de prueba")
            async def generate(who,ctx):
                contexts.append(ctx)
                if not ctx.get("autonomous_turn"):return demo_dialogue(who,ctx)
                line=ep.script_line()
                dialog=planner.dialog_from_line(line,ep.request.genre,"none")
                dialog.text=("Escucha, hermanita: " if who=="gizmito" else "¿Te das cuenta? ")+ctx["punto_aprobado"]
                if who=="perlita":dialog.performance.emotion="afraid"
                return providers.Generation(dialog,"test",5,12,6)
            async def review(anchor,dialogue,ctx):
                review_count.append((anchor,ctx))
                return {"adaptation_review":"accepted","review_input_tokens":7,"review_output_tokens":2}
            with patch.object(providers,"decide",side_effect=decide),patch.object(providers,"generate",side_effect=generate) as llm,patch.object(providers,"review_autonomous",side_effect=review):
                for _ in range(3):await ep.step()
                self.assertEqual(ep.turns[-1].decision.intent,"advance")
                self.assertEqual(ep.turns[-1].script.delivery,"autonomous")
                self.assertNotEqual(ep.turns[-1].dialogue.text,ep.plan.draft.segments[1].lines[0].text)
                await ep.prepare()
                self.assertEqual(ep.prepared.turn.decision.intent,"question")
                calls=llm.await_count
                ep=Episode.restore(store.get_episode(ep.id),store)
                t=await ep.step()
                self.assertEqual(llm.await_count,calls)
                self.assertTrue(t.prefetched)
                self.assertEqual(t.speaker,"perlita")
                self.assertEqual(t.dialogue.performance.emotion,"afraid")
                self.assertEqual(t.script.adaptation_review,"accepted")
                self.assertEqual(ep.snapshot()["plan_progress"]["lines_delivered"],4)
                self.assertEqual(ep.snapshot()["metrics"]["jev_input_tokens"],28)
                self.assertEqual([who for who,_ in choices],["gizmito","perlita"])
                for who,ctx in choices:
                    self.assertIn("personality",ctx["character_profiles"][who])
                    self.assertIn("interaction",ctx["character_profiles"][who])
                    self.assertIn("character_states",ctx)
                self.assertIn("Escucha, hermanita",contexts[-1]["previous_dialogue"][-1]["text"])
                self.assertTrue(all("PISTA_FUTURA" not in str(c) for c in contexts))
                self.assertTrue(all("PISTA_FUTURA" not in str(c) for _,c in review_count))
                # Audience moderation and two turns must not consume the next
                # approved point or leak the upcoming clue to the chat model.
                ep.add_comment(CommentRequest(name="Ana",text="¿Qué les parece?"))
                await ep.step();await ep.step()
                self.assertEqual(ep.snapshot()["plan_progress"]["lines_delivered"],4)
                self.assertEqual(ep.comments[0].status,"answered")
                self.assertTrue(all("PISTA_FUTURA" not in str(c) for c in contexts[-2:]))
                await ep.step()
                self.assertEqual(ep.snapshot()["plan_progress"]["lines_delivered"],5)

    async def test_rejection_and_unavailable_decision_preserve_approved_point(self):
        ep=await self.make_episode()
        async def generate(who,ctx):
            line=ep.script_line()
            dialog=planner.dialog_from_line(line,ep.request.genre,"none")
            dialog.text="Una afirmación nueva sin respaldo."
            return providers.Generation(dialog,"test",10,9,3)
        with patch.object(providers,"generate",side_effect=generate) as mock,patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"rejected","review_input_tokens":4})):
            first=await ep.step()
            self.assertEqual(first.script.delivery,"fallback")
            self.assertEqual(first.script.adaptation_review,"rejected")
            self.assertEqual(first.dialogue.text,ep.plan.draft.segments[0].lines[0].text)
            self.assertEqual(first.dialogue_input_tokens,9)
            self.assertEqual(first.dialogue_provider,"script")
            await ep.step()
            count=mock.await_count
            with patch.object(providers,"decide",new=AsyncMock(side_effect=providers.ProviderError("unavailable"))):
                body=await ep.step()
            self.assertEqual(mock.await_count,count)
            self.assertEqual(body.script.delivery,"fallback")
            self.assertEqual(body.dialogue.text,ep.plan.draft.segments[1].lines[0].text)
            self.assertEqual(ep.snapshot()["plan_progress"]["lines_delivered"],3)

    async def test_decision_adapter_requests_active_character_intention(self):
        payload={"model":"jev-test","answers":{"style":{"choice":"banter"},"intent":{"choice":"challenge"},"interaction":{"choice":"interrupt"}}}
        ctx={"speaker":"perlita","listener":"gizmito","intent_options":["advance","challenge"],
             "interaction_options":["none","interrupt"],"character_profiles":{"perlita":{"personality":"Curiosa"}}}
        with patch.object(providers,"post",new=AsyncMock(return_value=payload)) as post:
            decision=await providers.decide(ctx,None)
            self.assertEqual(decision.intent,"challenge")
            self.assertEqual(decision.interaction,"interrupt")
            self.assertEqual(set(post.await_args.args[3]["questions"]["intent"]["criteria"]),{"advance","challenge"})


@unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg required")
class ExportMixTests(unittest.TestCase):
    def test_sequential_export_keeps_both_tracks_and_real_live_mix(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            main=folder/"main.mp3";side=folder/"side.mp3"
            # Distinct test signals, not voices or music. Measure actual PCM
            # frequency energy to catch precisely the accidental overlap.
            for path,frequency,seconds in ((main,370,2),(side,930,.65)):
                subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",f"sine=frequency={frequency}:sample_rate=44100","-t",str(seconds),"-c:a","libmp3lame",str(path)],check=True)
            async def setup():
                req=EpisodeRequest(title="Prueba",guide="Una historia de prueba. El pasillo estaba oscuro.",mode="demo",genre="comedy",dynamic_enabled=True)
                ep=Episode(req)
                await ep.step();return await ep.step()
            turn=asyncio.run(setup())
            self.assertEqual(turn.interaction.kind,"overlap")
            text=turn.dialogue.text;n=len(text)
            align={"characters":list(text),"character_start_times_seconds":[i*2/n for i in range(n)],"character_end_times_seconds":[(i+1)*2/n for i in range(n)]}
            m=speech.SpeechResult(main.read_bytes(),{"alignment":align,"normalized_alignment":None},2,n,1)
            r=speech.SpeechResult(side.read_bytes(),{"alignment":None,"normalized_alignment":None},.65,len(turn.interaction.text),1)
            dynamics.attach_scene("test",turn,dynamics.SceneAudio(m,r))
            original=[e.model_dump() for e in turn.timeline]
            clean,duration=exporter.clean_timeline(turn)
            expected=2000+dynamics.YIELD_LEAD_MS+650+dynamics.YIELD_TAIL_MS
            self.assertEqual(duration,expected)
            self.assertEqual(turn.timeline_duration_ms,expected)
            self.assertEqual([e.channel for e in clean],["main","listener","main"])
            self.assertTrue(all(a.end_ms<=b.start_ms for a,b in zip(clean,clean[1:])))
            self.assertEqual(sum(e.end_ms-e.start_ms for e in clean if e.channel=="main"),2000)
            self.assertEqual(original,[e.model_dump() for e in turn.timeline])
            self.assertFalse(any(a.channel=="main" and b.channel=="listener" and a.start_ms<b.end_ms and b.start_ms<a.end_ms for a in turn.timeline for b in turn.timeline))
            clean_path=folder/"clean.pcm";live_path=folder/"live.pcm"
            exporter._render_scene(turn,main,side,clean_path)
            exporter._render_scene(turn,main,side,live_path,"live")
            def energy(path,frequency,begin):
                data=array("h");data.frombytes(path.read_bytes())
                samples=data[int(begin*44100):int(begin*44100)+4410]
                return hypot(sum(v*cos(2*pi*frequency*i/44100) for i,v in enumerate(samples)),
                             sum(v*sin(2*pi*frequency*i/44100) for i,v in enumerate(samples)))
            cue=clean[1].start_ms/1000+.2
            self.assertGreater(energy(clean_path,930,cue),20*max(1,energy(clean_path,370,cue)))
            self.assertGreater(energy(clean_path,370,.02),20*max(1,energy(clean_path,930,.02)))
            resume=clean[2].start_ms/1000+.03
            self.assertGreater(energy(clean_path,370,resume),20*max(1,energy(clean_path,930,resume)))
            live_cue=next(e.start_ms for e in turn.timeline if e.channel=="listener")/1000+.1
            self.assertGreater(energy(live_path,930,live_cue),20*max(1,energy(live_path,370,live_cue)))
            self.assertGreater(energy(live_path,370,.02),20*max(1,energy(live_path,930,.02)))
            self.assertAlmostEqual(clean_path.stat().st_size/(2*44100),duration/1000,delta=.025)
            self.assertAlmostEqual(live_path.stat().st_size/(2*44100),duration/1000,delta=.025)

    def test_clean_export_serializes_legacy_overlap_with_shared_breath(self):
        from app.models import TimelineEvent
        turn=type("Turn",(),{})()
        turn.voice_plan=None;turn.interaction=None;turn.timeline_duration_ms=2000
        turn.timeline=[
            TimelineEvent(kind="speech",character="gizmito",start_ms=0,end_ms=800,channel="main",source_start_ms=0,gain=1),
            TimelineEvent(kind="speech",character="gizmito",start_ms=800,end_ms=1450,channel="main",source_start_ms=800,gain=.32),
            TimelineEvent(kind="reaction",character="perlita",start_ms=800,end_ms=1450,channel="listener",gain=.82),
            TimelineEvent(kind="speech",character="gizmito",start_ms=1450,end_ms=2000,channel="main",source_start_ms=1450,gain=1),
        ]
        clean,duration=exporter.clean_timeline(turn)
        self.assertEqual([e.channel for e in clean],["main","listener","main"])
        self.assertEqual(clean[1].start_ms,800+dynamics.YIELD_LEAD_MS)
        self.assertEqual(clean[2].start_ms,clean[1].end_ms+dynamics.YIELD_TAIL_MS)
        self.assertEqual(duration,clean[2].end_ms)
        self.assertEqual(sum(e.end_ms-e.start_ms for e in clean if e.channel=="main"),2000)
        self.assertEqual(turn.timeline[1].gain,.32)
