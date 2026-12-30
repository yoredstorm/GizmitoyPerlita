"""Editorial preparation. The approved two-host script is the source
of truth for the live episode; chat turns do not consume its lines."""
import re
import unicodedata
from difflib import SequenceMatcher
from . import story, oral, organic, agenda
from .models import PlanDraft,EditorialPlan,ScriptLine,ScriptSegment,Dialogue,Acting,Voice,ListenerCue

def source_blocks(request):
    if not request.guide.strip():
        return []
    chunks=story.split_story(request.guide)
    # 1–5 chronological source blocks, each covered by a body segment.
    count=min(5,len(chunks))
    size=(len(chunks)+count-1)//count
    return [request.guide[group[0].start:group[-1].end]
            for i in range(0,len(chunks),size) if (group:=chunks[i:i+size])]

class DraftQualityError(ValueError):
    """Generated/live drafts must not contain repeated placeholder dialogue."""

def normalized_words(text):
    text=unicodedata.normalize("NFKD",text.casefold())
    return re.findall(r"\w+","".join(c for c in text if not unicodedata.combining(c)))

def quality_issues(draft):
    # No embeddings/provider calls are needed to catch obvious boilerplate.
    # Semantic relevance is evaluated separately by the editorial review.
    placeholders=(
        "eso nos deja algo en que pensar",
        "sigamos con los detalles que aporta el texto",
        "en el material de referencia aparece este fragmento",
        "eso es muy interesante sigamos con la historia",
    )
    seen=[];issues=[]
    for si,segment in enumerate(draft.segments,1):
        for line in segment.lines:
            who=line.speaker.capitalize()
            label=f"{who}, bloque {si}"
            words=normalized_words(line.text);normalized=" ".join(words)
            if segment.phase=="body" and any(p in normalized for p in placeholders):
                issues.append(f"{label}: frase de relleno o lectura mecánica; debe aportar algo concreto")
            for finding in oral.blocking_findings(line.text,compare=False):
                if finding!="fórmula de lectura técnica o relleno" or not any(p in normalized for p in placeholders):
                    issues.append(f"{label}: {finding}")
            for prev,prev_label in seen:
                if (len(words)>=4 and words==prev) or (min(len(words),len(prev))>=8 and
                    SequenceMatcher(None,prev,words,autojunk=False).ratio()>=.87):
                    issues.append(f"{label}: intervención repetida o casi idéntica a {prev_label}")
                    break
            seen.append((words,label))
    return issues

def validate_memory_refs(draft,memories,*,strict=False):
    """Only known references may appear as metadata; speech is reviewed by JEV."""
    allowed={m.get("reference_id") for m in memories if m.get("reference_id")}
    used=set()
    for segment in draft.segments:
        for line in segment.lines:
            if not line.memory_ref:continue
            if line.memory_ref not in allowed or line.memory_ref in used or len(used)>=2:
                if strict:raise ValueError("La referencia de memoria no pertenece al guion o supera el límite de callbacks.")
                line.memory_ref=None
            else:used.add(line.memory_ref)
    return draft

def lines_for(request,phase):
    if phase!="body":return 2
    return {"classic":2,"dynamic":4,"extended":6}[request.podcast_rhythm]


def validate_draft(draft, request, blocks):
    agenda.validate_extras(request,draft)
    draft=agenda.base_draft(draft)
    expected=len(blocks) if blocks else 3
    if len(draft.segments)!=expected+2:
        raise ValueError(f"El guion necesita apertura, {expected} bloques y cierre.")
    lead=request.narrator
    other="perlita" if lead=="gizmito" else "gizmito"
    for idx,segment in enumerate(draft.segments):
        phase="opening" if idx==0 else "closing" if idx==len(draft.segments)-1 else "body"
        source=idx if blocks and phase=="body" else None
        if segment.phase!=phase or segment.source_index!=source:
            raise ValueError("El guion debe respetar el orden de los bloques de la fuente.")
        expected_lines=lines_for(request,phase)
        if [line.speaker for line in segment.lines]!=[lead,other]*(expected_lines//2):
            raise ValueError(f"El bloque {idx+1} necesita {expected_lines} intervenciones alternadas de ambos presentadores.")
        if request.podcast_execution=="organic" and request.mode=="live":
            if problem:=organic.agenda_problem(segment):raise DraftQualityError(f"Bloque {idx+1}: {problem}.")
        for line in segment.lines:
            if line.reaction_text:
                anchor=line.reaction_anchor
                if not anchor or anchor not in line.text or len(line.reaction_text.split())>12:
                    # Preserve the main script; an invalid optional cue cannot
                    # be used in a live interruption.
                    line.reaction_text="";line.reaction_anchor=""
            elif line.reaction_anchor:
                line.reaction_anchor=""
    if request.continuous_show:
        closing=" ".join(l.text for l in draft.segments[-1].lines).casefold()
        if re.search(r"\b(hasta la pr[oó]xima|nos vemos (?:en el )?pr[oó]ximo episodio|nos despedimos del programa|hasta el pr[oó]ximo episodio)\b",closing):
            raise DraftQualityError("La pauta despide el programa; debe cerrar solamente el tema y abrir audiencia.")
    if request.mode=="live":
        issues=quality_issues(draft)
        if issues:
            raise DraftQualityError("; ".join(issues[:4])+".")
    return draft

def caveats(request):
    if request.source_kind=="factual":
        if request.guide.strip():
            return ["El soporte lo proporcionó el operador; no ha sido verificado externamente. Distinguir su contenido de hechos comprobados."]
        return ["Solo hay un titular: no se ha verificado la situación actual. No afirmar fechas, temperaturas, cifras, alertas ni causalidades sin fuentes."]
    if request.source_kind=="story":
        return ["Relato suministrado como ficción; comentar y resumir sin añadir sucesos como si fueran parte de la historia."]
    return ["Distinguir opiniones, preguntas e hipótesis de hechos. No inventar datos ni fuentes."]

def demo_draft(request,blocks):
    lead=request.narrator;other="perlita" if lead=="gizmito" else "gizmito"
    suspense=request.genre=="horror"
    def line(who,text,tone="warm",emotion="neutral",pace=1):
        return ScriptLine(speaker=who,text=text,tone=tone,emotion=emotion,pace=pace,
                          gesture="head_tilt" if emotion=="curious" else "nod",pause_after_ms=650 if suspense else 400)
    intro=ScriptSegment(phase="opening",title="Presentación",objective="Presentar el tema sin adelantar conclusiones.",
        lines=[line(lead,f"Hoy vamos a conversar sobre {request.title}.", "tense" if suspense else "warm","curious",.9 if suspense else 1),
               line(other,"¡Estoy lista! Quiero escuchar los detalles antes de sacar conclusiones." if other=="perlita" else "¡Estoy listo! Quiero escuchar los detalles antes de sacar conclusiones.","curious","curious")])
    segments=[intro]
    if blocks:
        # The offline mode is an honest extractive rehearsal, not an AI
        # adaptation. Give each host a different excerpt and varied delivery.
        def excerpt(text,maxlen=245):
            text=" ".join(text.split())
            if len(text)<=maxlen:return text
            candidates=[m.end() for m in re.finditer(r"[.!?…](?=\s|$)",text[:maxlen+1]) if m.end()>=80]
            end=candidates[-1] if candidates else text.rfind(" ",0,maxlen)
            return text[:end if end>0 else maxlen].rstrip()+"…"
        lead_prefixes=["Escucha este pasaje", "La historia continúa así", "Aquí aparece otro detalle",
                       "El relato sigue con esto", "Llegamos a esta parte"]
        reactions=[
            ("Me inquieta ese detalle", "¿Qué nos está sugiriendo esta escena?", "tense","worried"),
            ("Espera, escucha cómo sigue", "¿Por qué esa parte resulta tan extraña?", "whisper","afraid"),
            ("Fíjate en esto", "Yo prestaría mucha atención a esa pista.", "curious","curious"),
            ("Hay otra frase que me llama la atención", "¿Te produce la misma sensación que a mí?", "tense","surprised"),
            ("Y me quedo con esta parte", "Visto lo anterior, el final cobra otra fuerza.", "serious","worried"),
        ]
        factual_reactions=[
            "¿Quién publicó ese dato y en qué fecha?", "¿Cómo podríamos comprobar este otro punto?",
            "¿Qué contexto nos falta para interpretarlo?", "¿Hay otra fuente que respalde este detalle?",
            "¿Qué sabemos con certeza y qué falta contrastar?",
        ]
        for i,block in enumerate(blocks,1):
            # Split near the middle at a word boundary, preferably a sentence
            # boundary; never invent an event or let the cohost merely echo.
            boundaries=[m.end() for m in re.finditer(r"[.!?…](?=\s|$)",block)
                        if len(block)*.2 <= m.end() <= len(block)*.8]
            mid=min(boundaries,key=lambda n:abs(n-len(block)/2)) if boundaries else block.find(" ",len(block)//2)
            first=excerpt(block[:mid]) if mid>0 else excerpt(block)
            second=excerpt(block[mid:]) if 0<mid<len(block) else ""
            label="Relato" if request.source_kind=="story" else "Material"
            prefix=lead_prefixes[i-1] if request.source_kind=="story" else f"En el apartado {i} se dice"
            a=f"{prefix}: «{first}»"
            intro,question,tone,emotion=reactions[i-1]
            if request.source_kind=="factual":
                a=f"{prefix}: «{first}». Es información del soporte, no verificada."
                b=(f"También se menciona «{second}». " if second else "")+factual_reactions[i-1]
                tone,emotion="serious","curious"
            elif request.source_kind=="story":
                b=(f"{intro}: «{second}». " if second else f"{intro}. ")+question
                if i==len(blocks) and i>1:
                    b=(f"{intro}: «{second}». " if second else f"{intro}. ")+"Ahora entiendo mejor cómo termina este relato."
            else:
                b=(f"También destacaría «{second}». " if second else "")+[
                    "¿Cómo se relaciona ese punto con el tema?", "¿Podemos verlo desde otra perspectiva?",
                    "¿En qué situación se aplicaría esa idea?", "¿Qué aspecto nos faltaría explorar?",
                    "¿Qué conclusión podemos sacar de los apuntes?",][i-1]
                tone,emotion="curious","curious"
            segments.append(ScriptSegment(phase="body",title=f"{label} · parte {i}",objective="Ensayo por extractos de la fuente.",source_index=i,
                lines=[line(lead,a,"tense" if suspense else "serious","worried" if suspense else "curious",.88 if suspense else 1),
                       line(other,b,tone if suspense else "curious",emotion if suspense else "curious",.88 if suspense else 1)]))
    else:
        for title,a,b in [
            ("Contexto","¿Qué significa realmente este tema y por qué nos interesa?","Antes de responder, aclaremos qué información tenemos y qué nos falta."),
            ("Preguntas y evidencias","¿Qué datos y fuentes necesitaríamos para entenderlo mejor?","Busquemos información con fecha y procedencia; no demos nada por confirmado."),
            ("Reflexión","Podemos comentar posibilidades, pero no confundirlas con hechos comprobados.","Mejor distinguir lo que sabemos de lo que todavía tenemos que verificar."),
        ]:
            segments.append(ScriptSegment(phase="body",title=title,objective=a,lines=[line(lead,a,"curious","curious"),line(other,b,"serious","curious")]))
    segments.append(ScriptSegment(phase="closing",title="Cierre del tema" if request.continuous_show else "Cierre",objective="Recapitular sin despedir la emisión; abrir audiencia." if request.continuous_show else "Recapitular y despedirse sin agregar datos.",
        lines=[line(lead,"Hasta aquí este tema. Gracias por acompañarnos." if request.continuous_show else "Hasta aquí nuestra conversación. Gracias por acompañarnos."),line(other,"¡Seguimos aquí, patitas! Ahora queremos escuchar sus comentarios." if request.continuous_show else "¡Nos vemos en el próximo episodio, patitas!","warm","happy")]))
    if request.podcast_rhythm!="classic":
        for i,seg in enumerate(segments):
            if seg.phase!="body":continue
            note=blocks[seg.source_index-1] if seg.source_index else request.title
            words=" ".join(note.split()).split()
            # Demo only: excerpts from different points plus distinct questions.
            for pair in range(1,lines_for(request,"body")//2):
                start=min(len(words)-1,max(0,len(words)*pair//3))
                detail=" ".join(words[start:start+16])[:160]
                if pair==1:
                    texts=(f"En esta parte me fijo en «{detail}».",
                           f"¿Qué relación tiene ese detalle con lo que acabamos de comentar en el apartado {i}?")
                else:
                    texts=(f"Antes de cambiar de apartado, me quedo con «{detail}».",
                           f"Dejemos esa pregunta abierta hasta terminar el apartado {i}.")
                seg.lines.extend([line(lead,texts[0],"serious","curious",.92),
                                  line(other,texts[1],"curious","curious",.99)])
            for l in seg.lines:l.pause_after_ms=240 if not suspense else 380
    return PlanDraft(summary=f"Ensayo dialogado sobre {request.title}; los dos presentadores recorren los bloques en orden.",
                     caveats=caveats(request)+["Demostración local: usa extractos y preguntas, no un resumen semántico."],segments=segments)

def dialog_from_line(line,genre,kind,natural=False,listener_defaults=None):
    afraid=line.emotion in {"afraid","worried","surprised"}
    performance=Acting(emotion=line.emotion,intensity=(.8 if afraid else .48 if line.emotion=="neutral" else .65) if natural else .8 if genre=="horror" else .65,gesture=line.gesture,
        look_at="other_host",ears="back" if afraid else "up",tail="still" if afraid else "slow")
    ld=listener_defaults or {}
    listener=Acting(emotion=ld.get("emotion","neutral") if natural else "worried" if genre=="horror" else "curious",intensity=ld.get("intensity",.45) if natural else .55,
        gesture="look_around" if genre=="horror" else "head_tilt",look_at="other_host",ears="back" if genre=="horror" else "up",tail="still" if genre=="horror" else "slow")
    voice=Voice(tone=line.tone,pace=line.pace,pitch="low" if line.tone in {"whisper","tense","serious"} else "normal",
        energy=.35 if line.tone in {"whisper","soft"} else .65,pause_after_ms=line.pause_after_ms)
    cue=None
    if kind!="none" and line.reaction_anchor:
        cue=ListenerCue(after_text=line.reaction_anchor,text=line.reaction_text,performance=listener,
                       voice=Voice(tone=ld.get("tone","warm") if natural else "whisper" if genre=="horror" else "curious",pace=ld.get("pace",1) if natural else .88 if genre=="horror" else 1,
                                   pitch="normal",energy=.4,pause_after_ms=180))
    return Dialogue(text=line.text,performance=performance,voice=voice,listener=listener,
                    camera="two_shot",listener_cue=cue,sound_design=line.sound_design)


from . import telemetry

@telemetry.episode_phase("preproduction",planner=True)
async def create_plan(request,profiles,revision=1,instruction="",sound_feedback=None,store=None,episode_id=""):
    from . import providers, progress, soundstage, showrunner, narrative, studio
    progress.report("source","Organizando el material de referencia")
    if request.continuous_show and request.mode=="live":instruction=(instruction+" Cierra solo el tema, NO la emisión. No digas adiós ni nos vemos en otro episodio; invita a las preguntas del público.").strip()
    blocks=source_blocks(request)
    checks=[];attempted=applied=False
    memories=[];learning={}
    if store and request.cross_episode_memory and request.mode=="live":
        progress.report("source","Consultando la memoria de episodios anteriores")
        # Factual episodes never receive previously stated claims as evidence.
        if request.source_kind!="factual":
            memories=store.retrieve_program(request.mode,request.title+" "+request.guide[:2500],episode_id,**({"semantic":True} if studio.enabled(request) else {}))
        learning=store.program_learning(request.mode,request.genre,episode_id)
    from . import persona
    bible=persona.briefs(profiles)
    review_kwargs={"profiles":bible}
    if memories:review_kwargs["memories"]=memories
    if studio.enabled(request):review_kwargs["studio_preproduction"]=studio.preproduction(request,blocks,bible,memories,learning,sound_feedback,instruction)
    if request.mode=="live":
        kwargs={"sound_feedback":sound_feedback} if sound_feedback else {}
        if memories:kwargs["memories"]=memories
        if learning:kwargs["learning"]=learning
        draft,model,i,o=await providers.generate_podcast_plan(request,blocks,profiles,instruction,**kwargs)
        result=await providers.review_editorial(request,blocks,draft,**review_kwargs)
        review,note,ri,ro=result
        checks=getattr(result,"checks",[])
        # Only auto-repair a reliably localized defect, once. Never
        # rewrite on a timeout, a global concern or a stylistic suggestion.
        bad=[c for c in checks if c.status=="needs_revision"]
        locations={c.block for c in bad}
        if review=="needs_revision" and bad and len(locations)==1 and None not in locations and not any(c.status=="unavailable" for c in checks):
            index=next(iter(locations))-1
            if 0<=index<len(draft.segments):
                attempted=True
                progress.report("script","Corrigiendo el bloque señalado por JEV",f"Bloque {index+1} · un intento máximo")
                try:
                    candidate,candidate_model,ci,co=await providers.generate_podcast_plan(request,blocks,profiles,instruction,
                        repair=(draft.model_copy(deep=True),index,[c.detail for c in bad]),**kwargs)
                    i+=ci;o+=co
                    # Independently enforce that the correction only changed
                    # the selected segment; validate whole-script continuity.
                    if candidate.summary!=draft.summary or any(a!=b for j,(a,b) in enumerate(zip(candidate.segments,draft.segments)) if j!=index):
                        raise ValueError("La corrección cambió bloques ajenos al objetivo.")
                    validate_draft(candidate,request,blocks)
                    progress.report("review","JEV comprueba la corrección",f"Bloque {index+1} · revisando el guion completo")
                    corrected=await providers.review_editorial(request,blocks,candidate,**review_kwargs)
                    verdict,detail,cri,cro=corrected;ri+=cri;ro+=cro
                    if verdict=="grounded":
                        draft=candidate;model=candidate_model;review=verdict;checks=getattr(corrected,"checks",[])
                        note=f"DeepSeek corrigió el bloque {index+1} y JEV volvió a revisar el guion. "+detail
                        applied=True
                    else:
                        note+=" La corrección automática no quedó validada; se conservó el borrador original."
                except (providers.ProviderError,ValueError):
                    note+=" No se pudo validar una corrección puntual; se conservó el borrador original."
        if studio.enabled(request) and review=="needs_revision" and not attempted:
            # A global editorial problem gets one autonomous repair attempt;
            # an unvalidated replacement never becomes the on-air backup.
            attempted=True
            revised_instruction=(instruction+" Corrige los problemas editoriales identificados por JEV: "+note)[:2000]
            retry_kwargs={**review_kwargs,"studio_preproduction":studio.preproduction(request,blocks,bible,memories,learning,sound_feedback,revised_instruction)}
            try:
                candidate,candidate_model,ci,co=await providers.generate_podcast_plan(request,blocks,profiles,revised_instruction,**kwargs)
                i+=ci;o+=co
                validate_draft(candidate,request,blocks)
                corrected=await providers.review_editorial(request,blocks,candidate,**retry_kwargs)
                verdict,detail,cri,cro=corrected;ri+=cri;ro+=cro
                if verdict=="grounded":
                    draft=candidate;model=candidate_model;review=verdict;checks=getattr(corrected,"checks",[])
                    review_kwargs=retry_kwargs
                    note="El estudio corrigió la pauta global y JEV la validó. "+detail;applied=True
                else:note+=" La segunda pauta no se validó; no se aprueba automáticamente."
            except (providers.ProviderError,ValueError):
                note+=" No se completó la corrección autónoma; la pauta requiere revisión."
        elif studio.enabled(request) and review=="unavailable":
            # Retry review only, not paid rewriting or speech.
            retry=await providers.review_editorial(request,blocks,draft,**review_kwargs)
            verdict,detail,cri,cro=retry;ri+=cri;ro+=cro
            review=verdict;note=detail;checks=getattr(retry,"checks",[])
        provider="novita"
    else:
        progress.report("demo","Preparando el guion de demostración")
        draft=demo_draft(request,blocks);model=None;i=o=ri=ro=0
        review="demo";note="ENSAYO TÉCNICO SIN IA: usa extractos y respuestas predefinidas. Para interpretar el material y producir un diálogo natural, prepara el episodio con DeepSeek + JEV.";provider="demo"
        if instruction:
            draft=draft.model_copy(update={"summary":(draft.summary+" Ajuste de ensayo: "+instruction)[:1600]})
    if request.sound_enabled:
        progress.report("sound","Equilibrando la dirección sonora en el guion")
        soundstage.enrich_script(draft,request)
    progress.report("validate","Comprobando el guion final")
    validate_draft(draft,request,blocks)
    draft=agenda.compose(request,draft)
    return EditorialPlan(draft=draft,source_blocks=blocks,review=review,review_note=note,review_checks=checks,
        repair_attempted=attempted,repair_applied=applied,memory_context=memories,learning_context=learning,character_bible=bible,
        studio_preproduction=review_kwargs.get("studio_preproduction",{}),
        narrative_map=narrative.block_contract(draft,request.genre),preflight=showrunner.preflight(draft),provider=provider,model=model,revision=revision,
        planning_input_tokens=i,planning_output_tokens=o,review_input_tokens=ri,review_output_tokens=ro)


async def recheck_plan(request,previous):
    """Retry the exact saved draft: no Novita, TTS or rewriting operator edits."""
    from . import providers, progress
    if request.mode!="live":raise ValueError("La revisión con JEV solo está disponible en el modo IA real.")
    validate_draft(previous.draft.model_copy(deep=True),request,previous.source_blocks)
    progress.report("review","Reintentando solo la revisión JEV")
    result=await providers.review_editorial(request,previous.source_blocks,agenda.base_draft(previous.draft),**({"memories":previous.memory_context} if previous.memory_context else {}),**({"profiles":previous.character_bible} if previous.character_bible else {}),**({"studio_preproduction":previous.studio_preproduction} if previous.studio_preproduction else {}))
    review,note,ri,ro=result
    return previous.model_copy(update={"review":review,"review_note":note,"review_checks":getattr(result,"checks",[]),
        "revision":previous.revision+1,"review_input_tokens":previous.review_input_tokens+ri,
        "review_output_tokens":previous.review_output_tokens+ro})


async def update_plan(request,previous,draft):
    from . import providers, progress, soundstage, showrunner, narrative, studio
    progress.report("validate","Comprobando los cambios del guion")
    blocks=source_blocks(request)
    draft=agenda.base_draft(draft)
    for segment in draft.segments:
        for line in segment.lines:
            clean,design=soundstage.parse_script_markers(line.text)
            if design is not None:
                if not request.sound_enabled:raise ValueError("Activa los efectos para usar marcas sonoras.")
                line.text=clean;line.sound_design=design
    validate_draft(draft,request,blocks)
    validate_memory_refs(draft,previous.memory_context,strict=True)
    for note in caveats(request):
        if note not in draft.caveats:draft.caveats=[note,*draft.caveats][:8]
    if request.sound_enabled:soundstage.enrich_script(draft,request,fill=False)
    checks=[]
    if request.mode=="live":
        result=await providers.review_editorial(request,blocks,draft,**({"memories":previous.memory_context} if previous.memory_context else {}),**({"profiles":previous.character_bible} if previous.character_bible else {}),**({"studio_preproduction":previous.studio_preproduction} if previous.studio_preproduction else {}))
        review,note,ri,ro=result;checks=getattr(result,"checks",[])
    else:review,note,ri,ro="demo","Ensayo técnico editado; sin generación ni revisión real de IA.",0,0
    draft=agenda.compose(request,draft)
    return EditorialPlan(draft=draft,source_blocks=blocks,review=review,review_note=note,review_checks=checks,memory_context=previous.memory_context,learning_context=previous.learning_context,character_bible=previous.character_bible,
        narrative_map=narrative.block_contract(draft,request.genre),preflight=showrunner.preflight(draft),provider=previous.provider,model=previous.model,
        revision=previous.revision+1,planning_input_tokens=previous.planning_input_tokens,planning_output_tokens=previous.planning_output_tokens,
        review_input_tokens=previous.review_input_tokens+ri,review_output_tokens=previous.review_output_tokens+ro)
