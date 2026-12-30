"""Additional editorial lanes, distinct from the reviewed source chronology.

Commercial copy comes only from the operator; it is exact, labelled and
never sent for live invention. Exploration slots carry no mandatory facts.
"""
from .models import ScriptLine,ScriptSegment
import math

def base_draft(draft):
    return draft.model_copy(update={"segments":[s for s in draft.segments if s.phase in {"opening","body","closing"}]})

def commercial(request,spot):
    lead=request.narrator;other="perlita" if lead=="gizmito" else "gizmito"
    first=f"Pausa comercial. Hoy presentamos {spot.product}. {spot.phrase}"
    second=f"Beneficios: {spot.benefits}"+(f" {spot.call_to_action}" if spot.call_to_action else "")+" Ahora volvamos al podcast."
    return ScriptSegment(phase="commercial",title=f"Pausa comercial · {spot.product}",objective="Leer únicamente la información comercial autorizada por el operador.",
        lines=[ScriptLine(speaker=lead,text=first,agenda="Publicidad identificada; texto autorizado exacto.",tone="warm",emotion="happy"),
               ScriptLine(speaker=other,text=second,agenda="Beneficios y llamada a la acción autorizados; regreso al podcast.",tone="warm",emotion="happy")])

def planned_exchanges(request,draft):
    if request.podcast_execution!="organic":return 0
    count=request.extra_exchanges
    if request.target_minutes is not None:
        # Planning estimate only: 140 spoken words/min, not actual TTS duration.
        words=sum(len(l.text.split()) for s in draft.segments for l in s.lines)
        deficit=max(0,request.target_minutes*140-words)
        count=max(count,min(4,math.ceil(deficit/55)))
    return count

def explore(request,source,index):
    # Backup contains no new claims; it is a safe transition if providers fail.
    lead=request.narrator;other="perlita" if lead=="gizmito" else "gizmito"
    anchor=source.lines[-1].agenda or source.objective
    first=["Prefiero quedarme con lo que sabemos y escuchar tu perspectiva.","Lo que hemos contado deja espacio para otra interpretación.","Podemos mirar esa idea desde otro ángulo.","Me quedo con el detalle que todavía no aclaramos."][index-1]
    second=["Podemos dejar esa posibilidad abierta y continuar.","No tenemos que resolverlo todo ahora mismo.","Veamos qué información nos falta antes de concluir.","Entonces conservemos esa duda y avancemos."][index-1]
    return ScriptSegment(phase="explore",title=f"Exploración editorial {index}",objective="Contrastar perspectivas sobre lo ya dicho; volver al hilo si no queda nada que aportar.",
        lines=[ScriptLine(speaker=lead,text=first,agenda=f"Explorar si aporta algo a lo ya dicho: {anchor}"[:600],agenda_kind="exchange",intent="interpret"),
               ScriptLine(speaker=other,text=second,agenda="Contrastar una perspectiva pertinente o cerrar la exploración sin repetir ni inventar hechos.",agenda_kind="exchange",intent="transition")])

def compose(request,draft):
    base=base_draft(draft);body=base.segments[1:-1];n=len(body)
    if not n:return base
    slots={i:[] for i in range(n)}
    extra=planned_exchanges(request,base)
    for i in range(extra):
        idx=min(n-1,int((i+.5)*n/extra))
        slots[idx].append(explore(request,body[idx],i+1))
    for spot in request.promotions:
        idx={"early":0,"middle":(n-1)//2,"late":n-1}[spot.placement]
        slots[idx].append(commercial(request,spot))
    return base.model_copy(update={"segments":[base.segments[0],*(s for i,b in enumerate(body) for s in [b,*slots[i]]),base.segments[-1]]})

def validate_extras(request,draft):
    if not any(s.phase in {"commercial","explore"} for s in draft.segments):return
    expected=compose(request,draft)
    if expected.segments!=draft.segments:raise ValueError("Las pausas comerciales y exploraciones se generan desde la configuración; no pueden editarse como hechos del relato.")
