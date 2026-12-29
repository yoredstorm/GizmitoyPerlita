"""Character-aware floor, direct openings and sample-timed cut-ins."""
import asyncio
import array
import math
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock,patch

from app import dialogue_audio, dialogue_wire, dynamics, exporter, organic, providers
from app.models import Interaction, VocalBeat
from app.live_buffer import ProgramBuffer
from app.storage import Store
from app.profiles import default_profiles,LEGACY_GIZMITO_STYLE
from test_conversational_audio_190 import act
from test_live_buffer import result
import test_organic_180 as base
from test_organic_180 import wire, spoken, REPLY_BACKUP


class DirectSpeech1100(unittest.IsolatedAsyncioTestCase):
    def context(self,**kw):
        return {"organic_turn":True,"autonomous_turn":True,"genre":"casual","phase":"body","agenda_kind":"exchange",
                "natural_turntaking":True,"interaction_kind":"overlap","interaction_options":["reaction","interrupt","overlap"],
                "intent_options":["interpret","acknowledge"],"intention":"interpret","oral_direction":{"kind":"exchange"},
                "previous_dialogue":[{"speaker":"gizmito","text":"Ya. Me parece extraño."}],**kw}

    def test_only_detached_redundancies_are_removed(self):
        prior=["Ya.","Ya, claro.","A ver, algo más."]
        self.assertEqual(organic.clean_prefix("Ya, pero eso no explica nada.",prior)[0],"Pero eso no explica nada.")
        self.assertEqual(organic.clean_prefix("Bueno, ya, lo interesante es otra cosa.",prior)[0],"Lo interesante es otra cosa.")
        for text in ("Ya llegó papá.","Ya no me da miedo.","Claro que lo recuerdo.","A ver si llega pronto.",
                     "¿Ya terminaste?","¡Ya basta!","Ya.","Ya, claro.","Ya, «eso fue raro».","Este, no el otro, abre la puerta.") :
            self.assertEqual(organic.clean_prefix(text,prior),(text,0,0),text)
        self.assertEqual(organic.clean_prefix("Ya, me parece raro.",["Llegaron a casa."])[0],"Ya, me parece raro.")
        self.assertTrue(organic.repeated_pure_filler("Ya, claro.",prior))
        self.assertFalse(organic.repeated_pure_filler("Ya llegó.",prior))

    async def test_cleanup_before_review_keeps_offsets_and_optional_cue_valid(self):
        old="Ya, pero eso no explica nada. Alguien debió escuchar el ruido."
        response=wire(old,actual_intent="interpret",listener_cue={"kind":"overlap","after_text":"Ya, pero eso no explica nada.","text":"¿Quién estaba ahí?"},
                      vocal_beats=[{"phrase_start":"Alguien debió","tone":"curious"}])
        with patch.object(providers,"post",new=AsyncMock(return_value=response)) as post:
            g=await providers.generate("perlita",self.context())
        self.assertEqual(post.call_count,1)
        self.assertEqual(g.dialogue.text,"Pero eso no explica nada. Alguien debió escuchar el ruido.")
        self.assertEqual(g.dialogue.filler_trimmed,1)
        self.assertEqual(g.dialogue.listener_cue.after_text,"Pero eso no explica nada.")
        self.assertEqual(g.dialogue.listener_cue.kind,"overlap")
        self.assertEqual(g.dialogue.text[g.dialogue.vocal_beats[0].start_char:],"Alguien debió escuchar el ruido.")

    async def test_repeat_short_ack_uses_single_repair_and_keeps_valid_fallback(self):
        with patch.object(providers,"post",new=AsyncMock(side_effect=[wire("Ya.",actual_intent="acknowledge"),wire("Eso no termina de cuadrar.",actual_intent="interpret")])) as post:
            g=await providers.generate("perlita",self.context())
        self.assertEqual(g.dialogue.text,"Eso no termina de cuadrar.")
        self.assertEqual(g.attempts,2)
        self.assertEqual(g.actual_intent,"interpret")
        with patch.object(providers,"post",new=AsyncMock(side_effect=[wire("Ya.",actual_intent="acknowledge"),providers.ProviderError("fixture")])):
            g=await providers.generate("perlita",self.context())
        self.assertEqual(g.dialogue.text,"Ya.")
        self.assertEqual(g.actual_intent,"acknowledge")

    def test_no_filler_cue_after_recent_ack_and_no_disallowed_overlap(self):
        old="Mira la puerta. Nadie vio lo que pasó después."
        raw=wire(old,listener_cue={"kind":"overlap","after_text":"Mira la puerta.","text":"Ya."})
        d=dialogue_wire.decode(raw,"gizmito",self.context())
        self.assertEqual(d.listener_cue.kind,"reaction")
        self.assertIsNone(organic.tidy_dialogue(d,self.context()["previous_dialogue"]).listener_cue)
        blocked=dialogue_wire.decode(raw,"gizmito",self.context(interaction_options=["interrupt"]))
        self.assertIsNone(blocked.listener_cue)
        d=dialogue_wire.decode(wire(old,listener_cue={"kind":"overlap","after_text":"Mira la puerta.","text":"¡No estaba cerrada!"}),"gizmito",self.context(interaction_options=["interrupt"]))
        self.assertIsNone(d.listener_cue)

    def test_floor_hint_requires_offer_and_no_question(self):
        for offer,txt,expected in ((True,"Tengo otra observación.","hold"),(False,"Tengo otra observación.",None),(True,"¿Qué pasó?",None)):
            d=dialogue_wire.decode(wire(txt,floor_after="hold"),"gizmito",self.context(floor_offer=offer))
            self.assertEqual(d.floor_after,expected)

    def test_writer_history_not_duplicated(self):
        c=self.context(oral_direction={"last_program_line":{"text":"Ya. Me parece extraño."},
            "last_other_line":{"text":"Ya. Me parece extraño."},"recent_starts":["Ya, claro"],"kind":"exchange"},
            narrative_state={"last_program_line":{"text":"Ya. Me parece extraño."},"objective":"develop"})
        out=organic.public_context(c)
        self.assertNotIn("last_program_line",out["oral_direction"])
        self.assertNotIn("recent_starts",out["oral_direction"])
        self.assertNotIn("last_program_line",out["narrative_state"])
        self.assertTrue(out["prefer_direct_opening"])
        self.assertEqual(len(out["previous_dialogue"]),1)

    def test_stock_style_migration_does_not_overwrite_custom(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(Path(tmp));p=s.profiles()["gizmito"]
            s.update_profile("gizmito",p.version,p.settings.model_copy(update={"speaking_style":LEGACY_GIZMITO_STYLE}))
            p=Store(Path(tmp)).profiles()["gizmito"]
            self.assertEqual(p.settings.speaking_style,default_profiles()["gizmito"].settings.speaking_style)
            s.update_profile("gizmito",p.version,p.settings.model_copy(update={"speaking_style":"Mi forma de hablar personalizada."}))
            self.assertEqual(Store(Path(tmp)).profiles()["gizmito"].settings.speaking_style,"Mi forma de hablar personalizada.")


class FloorAndAudio1100(unittest.IsolatedAsyncioTestCase):
    async def build_ep(self):
        ep=await base.Organic180().episode()
        ep.request=ep.request.model_copy(update={"natural_turntaking":True,"conversational_audio":True,"genre":"casual","dynamic_enabled":True})
        # 1.11: a hold is only possible when a second optional exchange
        # gives the other host back their slot without touching a point.
        line=ep.plan.draft.segments[1].lines[2]
        line.agenda_kind="exchange";line.agenda="Añadir una observación sobre lo ya escuchado."
        line.text="La causa del ruido sigue siendo incierta."
        return ep

    async def opening_and_point(self,ep):
        async def gen(who,c):
            text="Oyeron un golpe detrás de la puerta. Nadie identificó la causa." if c.get("phase")=="body" else "Les contamos una historia."
            d=spoken(text)
            if c.get("phase")=="body":d.floor_after="hold"
            # Different opening lines avoid duplicate fallback.
            if c.get("phase")=="opening" and who=="perlita":d.text="No sabemos qué sucederá."
            return providers.Generation(d,"mock",actual_intent="interpret")
        with patch.object(providers,"generate",side_effect=gen),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted","character_fit":"fit"})):
            while ep.cursor==0:await ep.step()
            return await ep.step()

    async def test_approved_exchange_can_keep_floor_with_correct_voice_and_cursor(self):
        ep=await self.build_ep()
        a=await self.opening_and_point(ep)
        self.assertNotEqual(ep.script_line().speaker,a.speaker)
        seen=[]
        async def gen(who,c):
            seen.append((who,c["floor_continues"]))
            return providers.Generation(spoken("La incertidumbre me inquieta un poco."),"mock",actual_intent="interpret")
        with patch.object(providers,"generate",side_effect=gen),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted","character_fit":"fit"})):
            b=await ep.step()
        self.assertEqual(seen,[(a.speaker,True)])
        self.assertEqual(b.speaker,a.speaker)
        self.assertTrue(b.script.floor_reassigned)
        self.assertEqual(b.script.line_index,2)
        self.assertEqual(b.voice_plan.voice_id,a.voice_plan.voice_id)
        self.assertEqual(ep.turns_in_beat,2)

    async def test_forecast_and_buffer_consume_respect_reassigned_slot(self):
        ep=await self.build_ep()
        a=await self.opening_and_point(ep)
        b=ProgramBuffer(ep)
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("Tengo otra impresión sobre ese ruido."),"mock"))),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted","character_fit":"fit"})):
            draft=await b.project(forecast=True)._build()
        b.main.append((b.keys_remaining()[0],draft))
        future=b.project(forecast=True)
        self.assertEqual(future.turns_in_beat,2)
        self.assertEqual(ep.turns_in_beat,1)
        delivered=await b.consume()
        self.assertEqual(delivered.speaker,a.speaker)
        self.assertTrue(delivered.script.floor_reassigned)
        self.assertEqual(ep.turns_in_beat,2)
        b.close()

    async def test_rejected_hold_returns_original_speaker_and_words(self):
        ep=await self.build_ep()
        a=await self.opening_and_point(ep)
        planned=ep.script_line().speaker
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("No sabemos más."),"mock"))) as gen,patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"rejected"})):
            b=await ep.step()
        self.assertEqual(gen.call_count,1)
        self.assertEqual(b.speaker,planned)
        self.assertEqual(b.dialogue.text,REPLY_BACKUP)
        self.assertEqual(b.script.delivery,"fallback")
        self.assertFalse(b.script.floor_reassigned)
        self.assertNotEqual(b.voice_plan.voice_id,a.voice_plan.voice_id)

    async def test_pending_question_and_point_are_not_reassigned(self):
        ep=await self.build_ep();a=await self.opening_and_point(ep)
        a.dialogue.text="¿Qué había detrás de la puerta?"
        planned=ep.script_line().speaker
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("No se sabe todavía."),"mock"))),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted","character_fit":"fit"})):
            b=await ep.step()
            b.dialogue.floor_after="hold"
            # The final body slot is a required point; a second hold is forbidden.
            c=await ep._build()
        self.assertEqual(b.speaker,planned)
        self.assertFalse(b.script.floor_reassigned)
        self.assertEqual(c.turn.speaker,ep.script_line().speaker)

    async def test_cut_in_keeps_all_main_samples_both_exports_and_legacy(self):
        ep=await self.build_ep()
        t=await self.opening_and_point(ep)
        t.dialogue.text="Alguien golpeó la puerta. Nadie sabía quién estaba allí."
        t.interaction=Interaction(kind="overlap",character=t.listener_character,after_char=len("Alguien golpeó la puerta."),text="¿Y quién fue?",performance=act(),voice_plan=t.voice_plan)
        main=result(t.dialogue.text,4)
        cue=result(t.interaction.text,.9)
        t.timeline,t.timeline_duration_ms=dynamics.timeline(t,main,cue)
        self.assertEqual([e.kind for e in t.timeline],["speech","cut_in","resume"])
        before,cut,resume=t.timeline
        self.assertLess(cut.start_ms,before.end_ms)
        self.assertLessEqual(before.end_ms-cut.start_ms,145)
        self.assertEqual(before.end_ms,resume.source_start_ms)
        self.assertEqual(before.end_ms+resume.end_ms-resume.start_ms,4000)
        self.assertGreaterEqual(resume.start_ms,cut.end_ms)
        self.assertEqual(exporter.clean_timeline(t),(t.timeline,t.timeline_duration_ms))
        if exporter.available():
            # Local diagnostic tones, not model audio: both frequencies
            # must be present in the actual PCM overlap for either export.
            with tempfile.TemporaryDirectory() as tmp:
                directory=Path(tmp);a=directory/"a.mp3";b=directory/"b.mp3"
                for path,freq,duration in ((a,263,4),(b,791,.9)):
                    dialogue_audio._ffmpeg(["-f","lavfi","-i",f"sine=frequency={freq}:sample_rate=44100:duration={duration}","-c:a","libmp3lame",str(path)])
                for mix in ("clean","live"):
                    dest=directory/(mix+".pcm")
                    exporter._render_scene(t,a,b,dest,mix=mix)
                    samples=array.array("h");samples.frombytes(dest.read_bytes())
                    self.assertAlmostEqual(len(samples)/44100,t.timeline_duration_ms/1000,delta=.002)
                    start=round((cut.start_ms+(before.end_ms-cut.start_ms)*.25)*44.1)
                    end=round((cut.start_ms+(before.end_ms-cut.start_ms)*.75)*44.1)
                    segment=samples[start:end]
                    for freq in (263,791):
                        re=sum(v*math.cos(2*math.pi*freq*j/44100) for j,v in enumerate(segment))
                        im=sum(v*math.sin(2*math.pi*freq*j/44100) for j,v in enumerate(segment))
                        self.assertGreater(math.hypot(re,im)/len(segment),100,(mix,freq))
        # Legacy behavior remains yield and resume.
        t.natural_turntaking=False
        events,length=dynamics.timeline(t,main,cue)
        self.assertEqual(events[1].kind,"reaction")
        self.assertGreater(events[1].start_ms,events[0].end_ms)
        t.natural_turntaking=True
        invalid=copy.deepcopy(main);invalid.alignment["alignment"]["characters"][0]="X"
        events,length=dynamics.timeline(t,invalid,cue)
        self.assertEqual(len(events),1)
        self.assertEqual(length,4000)
