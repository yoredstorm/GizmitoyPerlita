import json
import unittest
from unittest.mock import AsyncMock, patch
from app import organic, providers
from test_organic_180 import wire


class Listening(unittest.IsolatedAsyncioTestCase):
    def test_window_and_connectors(self):
        for a,b in [("Uy, qué raro.","Oye, espera."),("Mira, llegó.","Pues viene solo."),
                    ("Pero faltaba algo.","Entonces salimos."),("Y fue así.","Ya llegó.")]:
            rows=[{"text":a},{"text":b}]
            self.assertTrue(organic.public_context({"previous_dialogue":rows})["prefer_direct_opening"])
            self.assertFalse(organic.prefer_direct_opening(rows+["Llegamos tarde."]*3))
            self.assertEqual(organic.clean_prefix(b,rows)[0],b)
        self.assertTrue(organic.prefer_direct_opening(["Ya, entiendo."]))
        self.assertFalse(organic.prefer_direct_opening(["Perolas gigantes.","Puesto de venta."]))

    async def test_writer_and_reviewer_receive_continuation(self):
        c=dict(organic_turn=True,autonomous_turn=True,natural_turntaking=True,genre="casual",
               source_kind="story",speaker="gizmito",phase="body",agenda_kind="point",
               intention="interpret",interaction_kind="interrupt",interaction_options=["interrupt"],
               previous_dialogue=[{"text":"Uy, espera."},{"text":"Pero sigue."}],character_profiles={})
        text="Se abrió la puerta. Todavía nadie sabe quién la abrió."
        response=wire(text,listener_cue={"kind":"interrupt","after_text":"Se abrió la puerta.","text":"¿Quién fue?"})
        with patch.object(providers,"post",new=AsyncMock(side_effect=[response,{"answers":{"adaptation":{"choice":"accepted"}}}])) as post:
            g=await providers.generate("gizmito",c)
            await providers.review_autonomous("La puerta se abrió, se desconoce la causa.",g.dialogue,c)
        messages=post.call_args_list[0].args[3]["messages"]
        self.assertTrue(json.loads(messages[1]["content"])["prefer_direct_opening"])
        self.assertIn("prefer_direct_opening",messages[0]["content"])
        self.assertIn("si la réplica no llega a sonar",messages[0]["content"])
        review=post.call_args_list[1].args[3]
        self.assertIn("conteste o recoja",review["questions"]["adaptation"]["instructions"])
        self.assertEqual(review["state"]["proposal"]["listener_cue"]["text"],"¿Quién fue?")
        self.assertEqual(review["state"]["proposal"]["text"],text)
