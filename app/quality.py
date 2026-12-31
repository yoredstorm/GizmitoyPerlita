"""Operational telemetry from durable, real event timestamps (not a listening score)."""
from collections import Counter,defaultdict
from datetime import datetime
from math import ceil
from . import costs

def duration_ms(start,end):
    if not start or not end:return None
    try:
        a=datetime.fromisoformat(start.replace("Z","+00:00"));b=datetime.fromisoformat(end.replace("Z","+00:00"))
        if a.tzinfo is None or b.tzinfo is None:return None
        value=(b-a).total_seconds()*1000
        return round(value) if value>=0 else None
    except (ValueError,TypeError,AttributeError):return None

def summary(values):
    data=sorted(x for x in values if type(x) in {int,float} and 0<=x<1e12)
    if not data:return {"samples":0,"p50_ms":None,"p90_ms":None,"p95_ms":None,"max_ms":None}
    def percentile(p):return round(data[max(0,ceil(p*len(data))-1)],2)
    return {"samples":len(data),"p50_ms":percentile(.5),"p90_ms":percentile(.9),"p95_ms":percentile(.95),"max_ms":round(data[-1],2)}

def report(ep,rows,station=None):
    provider_groups=defaultdict(lambda:{"all":[],"successful":[],"errors":0,"cancelled":0,"attempts":0})
    phases=defaultdict(list)
    station_history=[]
    for row in rows:
        d=row["data"]
        if row["kind"]=="provider":
            key=(d.get("provider","unknown"),d.get("model"))
            g=provider_groups[key];g["all"].append(d.get("ms"));g["attempts"]+=d.get("attempts",1)
            if d.get("status")=="ok":g["successful"].append(d.get("ms"))
            elif d.get("status")=="cancelled":g["cancelled"]+=1
            else:g["errors"]+=1
        elif row["kind"]=="phase":phases[d.get("phase","unknown")].append(d.get("ms"))
        elif row["kind"]=="broadcast_summary":station_history.append({k:d.get(k) for k in ("wait_seconds","recovery_seconds","retries","underruns","max_lag_ms","disconnected_listeners")})
    # Index actual published turns only. No distinction between a prepared
    # forecast and an aired response is lost in the statistics.
    replies=defaultdict(list)
    for t in ep.turns:
        if t.comment_id and t.action in {"answer_comment","comment_followup"}:replies[t.comment_id].append(t)
    classified=[];manual=[];publication=[];airing=[];completion=[]
    for c in ep.comments:
        classified.append(duration_ms(c.received_at,getattr(c,"classified_at",None)))
        manual.append(duration_ms(getattr(c,"classified_at",None),getattr(c,"reviewed_at",None)))
        ts=replies.get(c.id)
        if not ts:continue
        first,last=ts[0],ts[-1]
        publication.append(duration_ms(c.received_at,first.created_at))
        airing.append(duration_ms(c.received_at,first.airing_started_at))
        if c.status=="answered":completion.append(duration_ms(c.received_at,last.airing_completed_at))
    meter=costs.report(rows,ep.turns,mode=ep.request.mode)
    counts=Counter(c.status for c in ep.comments)
    providers=[{"provider":k[0],"model":k[1],"calls":len(v["all"]),"attempts":v["attempts"],"errors":v["errors"],
                "cancelled":v["cancelled"],"latency":summary(v["all"]),"successful_latency":summary(v["successful"])} for k,v in provider_groups.items()]
    return {"version":1,"mode":ep.request.mode,"providers":providers,"phases":[{"phase":k,**summary(v)} for k,v in phases.items()],
            "audience":{"received":len(ep.comments),"states":dict(counts),"moderation":summary(classified),"operator_review":summary(manual),
                        "first_publication":summary(publication),"first_airing":summary(airing),"last_airing":summary(completion)},
            "station":{k:station.get(k) for k in ("state","listeners","wait_seconds","recovery_seconds","retries","underruns","max_lag_ms","disconnected_listeners","sent_packets")} if station else None,
            "station_history":station_history[-10:],
            "audio_seconds":meter["audio_seconds"],"confirmed_audio_seconds":meter["confirmed_audio_seconds"],
            "projected_hour_usd":meter["projected_hour_usd"],"partial_cost":meter["partial"],
            "note":"Los tiempos se calculan de eventos registrados; ausencia de muestra no significa 0 ms. En demo el guion y la moderación son simulados; las voces externas que se habiliten sí pueden consumir y medir su proveedor. No extrapoles una demo a producción. Cada latencia de llamada incluye espera local, red y reintentos. Publicación no significa que el oyente escuchó. Recepción a emisión confirmada incluye cola, moderación y generación; no mide la red de cada oyente. La prueba de naturalidad con voces reales queda para 2.0."}
