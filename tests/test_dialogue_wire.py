import json
import unittest
from unittest.mock import patch

from app import providers
from app.dialogue_wire import decode
from app.editorial_wire import EditorialResponseError


def response(content,reason="stop",tokens=100):
    return {"choices":[{"finish_reason":reason,"message":{"content":content,"reasoning_content":"NO LEER"}}],
            "usage":{"prompt_tokens":10,"completion_tokens":tokens}}


class DialogueWireTests(unittest.IsolatedAsyncioTestCase):
    def test_optional_metadata_recovery(self):
        data=response(json.dumps({"text":"¡Oye, hermana! Ese juguete también me gusta.","tone":"invented","emotion":None,"pace":3,"listener_cue":{"after_text":"no existe","text":"no hablar"}}))
        d=decode(data,"gizmito",{"genre":"horror","interaction_kind":"interrupt"})
        self.assertEqual(d.text,"¡Oye, hermana! Ese juguete también me gusta.")
        self.assertEqual(d.voice.tone,"tense")
        self.assertEqual(d.voice.pace,1.25)
        self.assertIsNone(d.listener_cue)

    def test_valid_compact_cue_and_wrapped_fence(self):
        t="Escuché un ruido en el pasillo. Pero no había nadie detrás de la puerta."
        payload={"dialogue":{"text":t,"tone":"whisper","emotion":"afraid","listener_cue":{"after_text":"Escuché un ruido en el pasillo.","text":"¡Qué miedo!","tone":"soft"}}}
        d=decode(response(" ```json\n"+json.dumps(payload)+"\n``` "),"gizmito",{"genre":"horror","interaction_kind":"interrupt"})
        self.assertEqual(d.text,t)
        self.assertEqual(d.voice.tone,"whisper")
        self.assertEqual(d.listener_cue.text,"¡Qué miedo!")

    async def test_length_retry_increases_budget_and_recovers(self):
        bad=response('{"text": "Cortado',reason="length",tokens=4500)
        good=response('{"text":"Perlita, entiendo que quieras cuidar tus juguetes."}')
        with patch.object(providers,"post",side_effect=[bad,good]) as post:
            with self.assertLogs("app.providers",level="INFO") as logs:
                g=await providers.generate("gizmito",{"action":"banter","genre":"casual"})
        self.assertEqual(g.attempts,2)
        self.assertEqual(g.output_tokens,4600)
        self.assertEqual(g.input_tokens,20)
        self.assertEqual(post.call_args_list[0].args[3]["max_tokens"],8000)
        self.assertEqual(post.call_args_list[1].args[3]["max_tokens"],12000)
        self.assertIn("finish_reason=length"," ".join(logs.output))
        self.assertNotIn("Cortado"," ".join(logs.output))
        self.assertNotIn("NO LEER"," ".join(logs.output))

    async def test_missing_text_never_speaks_reasoning(self):
        with patch.object(providers,"post",side_effect=[response(None),response('{"emotion":"happy"}')]):
            with self.assertRaisesRegex(providers.DialogueFormatError,"falta texto"):
                await providers.generate("perlita",{"action":"narrate"})
        with self.assertRaises(EditorialResponseError):
            decode(response('{"text":"'+("x"*601)+'"}'),"perlita",{})
        with self.assertRaises(EditorialResponseError):
            decode(response('{"text":"No usar."}',"length"),"perlita",{})
