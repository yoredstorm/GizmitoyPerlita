import asyncio
import tempfile
import unittest
from unittest.mock import AsyncMock,patch

from app import story,providers,speech,dynamics
from app.director import Episode,demo_dialogue
from app.models import EpisodeRequest,CommentRequest,Decision
from app.storage import Store

SOURCE=("Al caer la tarde, el reloj marcó las 18:07. Encontré una llave azul junto a la ventana. "
        "El perro observaba la puerta sin ladrar. No sabía por qué.\n\n"
        + "Cada paso revelaba otro detalle; el corredor estaba iluminado por una lámpara antigua. "*20
        + "\n\nEl último mensaje decía: «No abras la caja». La llave no encajaba. Finalmente, descubrí una nota escondida bajo la lámpara. FIN_SECRETO_247.")
def req(mode="demo",source_mode="story_read",narrator="gizmito",audio=False):
    return EpisodeRequest(title="La llave",guide=SOURCE,source_mode=source_mode,narrator=narrator,
        genre="horror",dynamic_enabled=True,mode=mode,audio_enabled=audio,turns_per_beat=6)

def words(s):return "".join(s.split())

class SplittingTests(unittest.TestCase):
    def test_source_coverage_exact(self):
        for source in [SOURCE,"¡Hola! "+"a"*1200+" ¡Fin!", "x\n\n"*80+"Ahora termina."]:
            fragments=story.split_story(source)
            self.assertEqual(words("".join(f.text for f in fragments)),words(source))
            self.assertTrue(all(0<len(f.text)<=story.MAX_FRAGMENT for f in fragments))
            self.assertTrue(all(f.text==source[f.start:f.end] for f in fragments))
            self.assertTrue(all(a.end<=b.start for a,b in zip(fragments,fragments[1:])))

class StoryDirectorTests(unittest.IsolatedAsyncioTestCase):
    async def test_literal_story_order_fixed_narrator_and_final_reveal(self):
        for narrator in ("gizmito","perlita"):
            e=Episode(req(narrator=narrator))
            while not e.complete:await e.step()
            narrated=[t for t in e.turns if t.story]
            self.assertEqual(len(narrated),len(e.story_fragments))
            self.assertEqual(words("".join(t.dialogue.text for t in narrated)),words(SOURCE))
            self.assertTrue(all(t.speaker==narrator for t in narrated))
            self.assertEqual([t.story.fragment_index for t in narrated],list(range(1,len(narrated)+1)))
            self.assertIn("FIN_SECRETO_247",narrated[-1].dialogue.text)
            self.assertNotIn("FIN_SECRETO_247"," ".join(t.dialogue.text for t in narrated[:-1]))
            self.assertIn(narrated[-1].decision.interaction,{"none","nonverbal","suspense_pause"})
            self.assertEqual(e.snapshot()["story_progress"]["source_chars_delivered"],len(SOURCE))
    async def test_comment_does_not_skip_fragments_and_both_answer(self):
        with tempfile.TemporaryDirectory() as directory:
            e=Episode(req(),store=Store(directory))
            await e.step()
            await e.step()
            c=e.add_comment(CommentRequest(name="Carlos",text="¿Qué les da miedo?"))
            await e.prepare()
            self.assertEqual(e.cursor,1)
            answer=await e.step()
            followup=await e.step()
            self.assertEqual([answer.speaker,followup.speaker],["perlita","gizmito"])
            self.assertEqual([answer.action,followup.action],["answer_comment","comment_followup"])
            self.assertEqual(e.cursor,1)
            self.assertEqual(c.status,"answered")
            resumed=await e.step()
            self.assertEqual(resumed.story.fragment_index,2)
            self.assertEqual(resumed.dialogue.text,e.story_fragments[1].text)
            self.assertEqual(e.snapshot()["story_progress"]["fragments_delivered"],2)
            self.assertEqual(e.store.list_viewers("demo")[0]["comments"],1)
    async def test_prefetch_restart_cannot_advance_source_early(self):
        with tempfile.TemporaryDirectory() as directory:
            s=Store(directory);e=Episode(req(),store=s)
            await e.step();await e.prepare(expected_index=2)
            self.assertEqual(e.cursor,0)
            restored=Episode.restore(s.get_episode(e.id),s)
            t=await restored.step()
            self.assertTrue(t.prefetched)
            self.assertEqual(t.story.fragment_index,1)
            self.assertEqual(t.dialogue.text,restored.story_fragments[0].text)
            self.assertEqual(restored.cursor,1)
    async def test_story_read_overrides_model_text_and_hides_future(self):
        seen=[]
        async def generate(speaker,context):
            seen.append(context)
            g=demo_dialogue(speaker,context)
            if context["action"]=="narrate":g.dialogue.text="Un resumen incompleto."
            return g
        with patch.object(providers,"generate",side_effect=generate),patch.object(providers,"decide",new=AsyncMock(return_value=Decision(provider="jev",action="banter",reason="test"))):
            e=Episode(req(mode="live"));await e.step();t=await e.step()
            self.assertEqual(t.action,"narrate")
            self.assertEqual(t.dialogue.text,e.story_fragments[0].text)
            self.assertEqual(seen[0]["story_fragment"],"")
            self.assertEqual(seen[1]["story_fragment"],e.story_fragments[0].text)
            self.assertNotIn("FIN_SECRETO_247",str(seen[1]))
    async def test_adaptation_rejected_falls_back_to_original(self):
        async def generate(speaker,context):
            g=demo_dialogue(speaker,context)
            if context["action"]=="narrate":g.dialogue.text="Había una llave."
            return g
        for verdict in ("incomplete","changed","unavailable","faithful"):
            with patch.object(providers,"generate",side_effect=generate),patch.object(providers,"decide",new=AsyncMock(return_value=Decision(provider="jev",action="banter",reason="test"))),patch.object(providers,"review_story",new=AsyncMock(return_value={"fidelity_verdict":verdict,"review_input_tokens":4,"review_output_tokens":2})) as review:
                e=Episode(req("live","story_adapt"));await e.step();t=await e.step()
                self.assertEqual(review.call_args.args,(e.story_fragments[0].text,"Había una llave."))
                self.assertEqual(t.story.delivery,"adapted" if verdict=="faithful" else "fallback_literal")
                self.assertEqual(t.dialogue.text,"Había una llave." if verdict=="faithful" else e.story_fragments[0].text)
                self.assertEqual(e.cursor,1)
                self.assertEqual(e.snapshot()["metrics"]["jev_input_tokens"],4)
    async def test_demo_adapt_does_not_claim_model_adaptation(self):
        e=Episode(req(source_mode="story_adapt"))
        await e.step();t=await e.step()
        self.assertEqual(t.story.delivery,"demo_literal")
        self.assertEqual(t.dialogue.text,t.story.source_text)
    async def test_provider_failure_keeps_story_and_moderation_safe(self):
        e=Episode(req("live","story_adapt"))
        with patch.object(providers,"generate",side_effect=lambda s,c:demo_dialogue(s,c)):
            await e.step()
        c=e.add_comment(CommentRequest(name="Carlos",text="Hola"))
        with patch.object(providers,"generate",new=AsyncMock(side_effect=providers.ProviderError("offline"))),patch.object(providers,"decide",new=AsyncMock(side_effect=providers.ProviderError("offline"))):
            t=await e.step()
            self.assertEqual(t.story.delivery,"fallback_literal")
            self.assertEqual(t.dialogue.text,e.story_fragments[0].text)
            self.assertEqual(t.dialogue_provider,"demo")
            self.assertEqual(c.status,"pending")
    async def test_review_jev_payload_and_unavailable(self):
        data={"answers":{"fidelity":{"choice":"faithful"}},"usage":{"input_tokens":10,"output_tokens":4}}
        with patch.object(providers,"post",new=AsyncMock(return_value=data)) as post:
            r=await providers.review_story("Una llave azul","Una llave de color azul.")
            self.assertEqual(r["fidelity_verdict"],"faithful")
            self.assertEqual(post.call_args.args[3]["state"]["original"],"Una llave azul")
        with patch.object(providers,"post",new=AsyncMock(side_effect=providers.ProviderError("offline"))):
            self.assertEqual((await providers.review_story("a","b"))["fidelity_verdict"],"unavailable")
if __name__=="__main__":unittest.main()
