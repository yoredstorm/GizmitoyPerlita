"""Expanded Foley catalogue and voice-first editorial planning."""
import unittest
from types import SimpleNamespace
from app import soundstage,sound_prompt,dynamics
from app.models import EpisodeRequest,PlanDraft,ScriptLine,ScriptSegment,SoundDirection,SoundReport
from app.director import Episode,demo_dialogue
from test_live_buffer import result

def line(text,speaker="gizmito",design=None):
    return ScriptLine(text=text,speaker=speaker,sound_design=design)

def draft_with(lines):
    return PlanDraft(summary="Un cuento familiar y sus pistas.",segments=[
        ScriptSegment(phase="opening",title="Apertura",objective="Saludar",lines=[line("Buenas noches."),line("Escuchemos el cuento.","perlita")]),
        ScriptSegment(phase="body",title="Una casa",objective="Contar los detalles",source_index=1,lines=lines[:6]),
        ScriptSegment(phase="body",title="El hallazgo",objective="Continuar",source_index=2,lines=lines[6:]),
        ScriptSegment(phase="closing",title="Cierre",objective="Despedirse",lines=[line("Aquí termina el misterio."),line("Hasta pronto, amigos.","perlita")])])

class Foley103(unittest.IsolatedAsyncioTestCase):
    def req(self,**kw):
        args=dict(title="El misterio del estudio",guide="Los perros escucharon ruidos en la casa y buscaron su juguete.",
                  genre="horror",source_kind="story",source_mode="podcast",mode="demo",sound_enabled=True)
        args.update(kw);return EpisodeRequest(**args)
    def turn(self,text,genre="horror",action="narrate"):
        return SimpleNamespace(genre=genre,action=action,dialogue=SimpleNamespace(text=text,performance=SimpleNamespace(emotion="curious"),
                                voice=SimpleNamespace(tone="warm")),sound_report=SoundReport(),sound_cues=[])

    def test_body_enrichment_and_density_no_added_dialogue(self):
        utterances=["Gizmito abrió despacio la puerta de madera.","Perlita oyó un arañazo detrás de la entrada.",
            "Los dos se miraron, sin saber qué hacer.","Perlita ladró al escuchar el golpe.",
            "El celular vibró sobre la mesa.","Se quedaron inmóviles tratando de entenderlo.",
            "El reloj marcaba las tres de la madrugada.","Gizmito se quedó mirando el pasillo.",
            "Perlita apretó su juguete de goma.","Al final encontraron su juguete."]
        lines=[line(t,"gizmito" if i%2==0 else "perlita",None) for i,t in enumerate(utterances)]
        draft=draft_with(lines)
        before=[l.text for s in draft.segments for l in s.lines]
        soundstage.enrich_script(draft,self.req())
        after=[l.text for s in draft.segments for l in s.lines];self.assertEqual(before,after)
        planned=[l for s in draft.segments if s.phase=="body" for l in s.lines]
        cats=[p.category for l in planned for p in l.sound_design]
        self.assertGreaterEqual(len(cats),4)
        self.assertIn("door_open",cats);self.assertIn("scratch",cats);self.assertIn("clock",cats)
        self.assertGreaterEqual(len([l for l in planned if not l.sound_design]),3)
        for i in range(len(planned)-3):self.assertLessEqual(sum(len(l.sound_design) for l in planned[i:i+4]),3)
        for l in planned:
            for p in l.sound_design:self.assertEqual(l.text.count(p.anchor),1)
        self.assertTrue(any(p.reason.startswith("Refuerzo local:") for l in planned for p in l.sound_design))

    def test_factual_negative_and_hypothetical_no_drama(self):
        for text in ("No escuchamos ladridos ni arañazos.","Si Perlita ladró, habría sido por miedo.",
                     "El próximo paso será analizar la lluvia de ideas.","El reloj no sonaba."):
            self.assertFalse(soundstage.local_design(self.turn(text),"story",body_only=True),text)
        t=self.turn("La puerta se abrió. El celular vibró.")
        self.assertFalse(soundstage.local_design(t,"factual",body_only=True))
        p=SoundDirection(category="door_open",anchor="La puerta se abrió.",placement="after")
        self.assertFalse(soundstage.choose(t,[],"id",design=[p],source_kind="factual"))

    def test_clock_and_pet_foley_are_distinct(self):
        for text,cat in [("El reloj marcaba las tres.","clock"),("Perlita apretó el juguete de goma.","toy_squeak"),
                         ("Gizmito ladró en la sala.","dog_bark"),("El celular vibró sobre la mesa.","phone"),
                         ("La puerta se cerró lentamente.","door_close")]:
            props=soundstage.local_design(self.turn(text),"story",body_only=True)
            self.assertEqual(props[0].category,cat,text)
            self.assertIsNotNone(sound_prompt.decode([props[0].model_dump()],text))

    async def test_normalized_word_alignment_places_internal_effect(self):
        text="Eran las 3 de la madrugada. El celular vibró sobre la mesa. Perlita miró."
        td=demo_dialogue("gizmito",{"action":"intro","current_section":"Prueba","title":"Prueba","audience_comment":None,"turns_in_section":0,"genre":"horror"}).dialogue
        td.text=text
        ep=Episode(self.req(source_mode="guide"))
        turn=(await ep._build()).turn;turn.action="narrate";turn.dialogue=td
        turn.sound_report=SoundReport(source="hybrid",status="planned")
        p=SoundDirection(category="phone",anchor="El celular vibró sobre la mesa.",placement="after")
        turn.sound_cues=soundstage.choose(turn,[],"ep",design=[p],source_kind="story")
        audio=result("Eran las tres de la madrugada. El celular vibró sobre la mesa. Perlita miró.",8)
        dynamics.attach_scene("ep",turn,dynamics.SceneAudio(audio))
        self.assertEqual(len(turn.sound_cues),1)
        self.assertEqual(turn.sound_cues[0].timing,"normalized")
        self.assertGreater(turn.sound_cues[0].start_ms,3000)
        self.assertLess(turn.sound_cues[0].start_ms,8000)

    def test_manual_silence_respected_on_save(self):
        lines=[line(t,"gizmito" if i%2==0 else "perlita",[]) for i,t in enumerate(
            ["Gizmito abrió la puerta.","Perlita ladró.","El reloj marcaba las tres.","El celular vibró.",
             "Perlita apretó el juguete de goma.","No entendieron lo ocurrido.","La puerta se cerró.","Llegaron a casa."])]
        d=draft_with(lines);soundstage.enrich_script(d,self.req(),fill=False)
        self.assertTrue(all(not l.sound_design for s in d.segments if s.phase=="body" for l in s.lines))

    async def test_voice_priority_and_no_overlapping_effects(self):
        text="El reloj marcaba las tres y su tic-tac resonaba en la casa silenciosa. Después de un largo momento de calma, el celular vibró sobre la mesa."
        ep=Episode(self.req(source_mode="guide"));turn=(await ep._build()).turn
        turn.action="narrate";turn.dialogue.text=text
        turn.sound_policy_version="scene_v1"
        turn.sound_report=SoundReport(source="hybrid",status="planned")
        proposals=[SoundDirection(category="clock",anchor="El reloj marcaba las tres",placement="during"),
                   SoundDirection(category="phone",anchor="el celular vibró sobre la mesa.",placement="during")]
        turn.sound_cues=soundstage.choose(turn,[],"ep",design=proposals,source_kind="story")
        self.assertEqual(len(turn.sound_cues),2)
        original_gain=turn.sound_cues[1].gain
        audio=result(text,10);dynamics.attach_scene("ep",turn,dynamics.SceneAudio(audio))
        self.assertEqual(len(turn.sound_cues),2)
        first,second=turn.sound_cues
        self.assertLessEqual(first.start_ms+first.duration_ms,second.start_ms)
        self.assertLess(second.gain,original_gain)
        self.assertTrue(all(c.start_ms+c.duration_ms<=turn.timeline_duration_ms for c in turn.sound_cues))
