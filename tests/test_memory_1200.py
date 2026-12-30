import unittest
from unittest.mock import AsyncMock,patch
from app import semantic_memory,providers
from test_organic_180 import wire

class Memory1200(unittest.IsolatedAsyncioTestCase):
    def test_hybrid_concepts_and_ledger_provenance(self):
        rows=[{"text":"Se usó una sombrilla para resguardarse.","id":1},{"text":"La cena estaba lista.","id":2}]
        refs=semantic_memory.rank("paraguas protección",rows,lambda r:r["text"])
        self.assertEqual(refs[0][2]["id"],1)
        rows=[{"turn":1,"speaker":"perlita","text":"Creo que fue el viento.","intent":"interpret","basis":"confirmed","action":"banter"},
              {"turn":2,"speaker":"perlita","text":"Fue una tormenta.","intent":"interpret","basis":"forecast","action":"banter"},
              {"turn":3,"speaker":"gizmito","text":"Compra ahora.","intent":"interpret","basis":"confirmed","action":"commercial"}]
        ledger=semantic_memory.evidence_ledger(rows)
        self.assertEqual([x["turn"] for x in ledger["perlita"]],[1]);self.assertFalse(ledger["gizmito"])
    async def test_reference_validated_by_both_providers(self):
        ctx={"organic_turn":True,"autonomous_turn":True,"source_kind":"topic","genre":"casual","phase":"body","action":"banter","speaker":"perlita","listener":"gizmito","punto_aprobado":"Paraguas","agenda_kind":"exchange","intention":"interpret","intent_options":["interpret"],"previous_dialogue":[],"character_profiles":{},"studio_context":{"route_options":["advance"],"memory_candidates":[{"reference_id":"ep:2","lines":[{"speaker":"gizmito","text":"Usamos sombrilla."}]}]}}
        with patch.object(providers,"post",new=AsyncMock(return_value=wire("En otro episodio hablaste de una sombrilla.",studio_memory_ref="ep:2"))):
            g=await providers.generate("perlita",ctx)
        self.assertEqual(g.studio_memory_ref,"ep:2")
        with patch.object(providers,"post",new=AsyncMock(return_value={"answers":{"adaptation":{"choice":"accepted"},"studio_memory":{"choice":"weak"}}})):
            r=await providers.review_autonomous("Paraguas",g.dialogue,{**ctx,"studio_memory_ref":g.studio_memory_ref})
        self.assertEqual(r["adaptation_review"],"rejected")
        with patch.object(providers,"post",new=AsyncMock(return_value=wire("En otro episodio hablaste de una sombrilla.",studio_memory_ref="inventado"))):
            g=await providers.generate("perlita",ctx)
        self.assertIsNone(g.studio_memory_ref)
