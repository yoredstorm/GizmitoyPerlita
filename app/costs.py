"""Per-episode USD estimates derived from provider receipts. Never an invoice."""
import math
import os
from datetime import datetime, timezone
from .audio_quality import scene_clock

CATALOG_DATE="2026-12-31"
NOVITA_MODEL="deepseek/deepseek-v4.1-flash-1214"
NOVITA_SOURCE="https://blogs.novita.ai/deepseek-v4-1-flash-1214-on-novita-ai/"
JEV_SOURCE="https://help.typesafe.ai/articles/5187202169-how-much-does-jev-cost"
VOICE_SOURCE="https://elevenlabs.io/pricing/api"
VOICE_MODELS={"eleven_v4":.08,"eleven_v3":.08,"eleven_multilingual_v2":.08,
              "eleven_v4_turbo":.04,"eleven_flash_v2_5":.04,"eleven_flash_v2":.04,
              "eleven_turbo_v2_5":.04,"eleven_turbo_v2":.04}

def number(v):
    return v if type(v) is int and v>=0 else None

def override(key,default=None):
    raw=os.getenv(key)
    if raw is None or not raw.strip():return default
    try:
        n=float(raw)
        return n if 0<=n<=1e8 and math.isfinite(n) else None
    except ValueError:return None

def price(provider,model,at=None):
    """Official snapshot only for identified models; override via explicit server rates."""
    if provider=="Novita":
        defaults=(.30,1.20,.006) if model==NOVITA_MODEL else (None,None,None)
        keys=("PODCAST_RATE_NOVITA_INPUT_PER_M","PODCAST_RATE_NOVITA_OUTPUT_PER_M","PODCAST_RATE_NOVITA_CACHE_PER_M")
        values=[override(k,v) for k,v in zip(keys,defaults)]
        return {"input_per_m":values[0],"output_per_m":values[1],"cache_per_m":values[2],"source":NOVITA_SOURCE,
                "custom":any(os.getenv(k,"").strip() for k in keys)}
    if provider=="JEV":
        # Published launch discount applies only to the exact version through Dec 31 UTC.
        promo=False
        if model=="jev-1.16.0" and at:
            try:promo=datetime.fromisoformat(at.replace("Z","+00:00"))<datetime(2027,1,1,tzinfo=timezone.utc)
            except (ValueError,TypeError):pass
        keys=("PODCAST_RATE_JEV_INPUT_PER_M","PODCAST_RATE_JEV_OUTPUT_PER_M")
        known=bool(model and model.startswith("jev-"))
        return {"input_per_m":override(keys[0],(.021 if promo else .042) if known else None),
                "output_per_m":override(keys[1],0 if known else None),"source":JEV_SOURCE,
                "custom":any(os.getenv(k,"").strip() for k in keys)}
    if provider=="ElevenLabs":
        key="PODCAST_RATE_ELEVENLABS_PER_1K_CHARS"
        return {"per_1k_chars":override(key,VOICE_MODELS.get(model)),"source":VOICE_SOURCE,
                "custom":bool(os.getenv(key,"").strip())}
    return {"source":None,"custom":False}

def roundusd(x):return round(x,8)

def live_rates():
    from . import providers, profiles
    rows=[]
    for provider,model in [("Novita",providers.NOVITA_MODEL),("JEV",providers.JEV_MODEL),
                           ("ElevenLabs",profiles.ELEVENLABS_MODEL),("ElevenLabs",profiles.ELEVENLABS_EXPRESSIVE_MODEL)]:
        if not any(x["provider"]==provider and x["model"]==model for x in rows):
            rows.append({"provider":provider,"model":model,**price(provider,model)})
    return rows

def report(rows,turns=(),*,mode="live"):
    groups={};known=0.;rated=0;unknown=0
    for row in rows:
        if row["kind"]!="provider":continue
        d=row["data"];provider=d.get("provider","Desconocido")
        family="ElevenLabs" if provider in {"ElevenLabs","ElevenLabsJoint"} else provider
        model=d.get("model") or None;rate=price(family,model,row.get("created_at"))
        # Split a group if the catalog rate changes during the episode.
        key=(family,model,tuple(rate.items()))
        p=groups.setdefault(key,{"provider":family,"model":model,"rate":rate,"calls":0,"attempts":0,
                                  "input_tokens":0,"output_tokens":0,"input_samples":0,"output_samples":0,"cached_tokens":0,"cache_unknown":0,
                                  "characters":0,"character_cost":0,"character_cost_samples":0,
                                  "estimated_usd":None,"unrated_calls":0,"errors":0})
        p["calls"]+=1;p["attempts"]+=d.get("attempts",1)
        p["errors"]+=d.get("status") in {"cancelled","error"}
        n=num_out=cache=chars=cc=None;amount=None
        if family in {"Novita","JEV"}:
            n=number(d.get("input_tokens"));num_out=number(d.get("output_tokens"));cache=number(d.get("cached_input_tokens"))
            p["input_tokens"]+=n or 0;p["output_tokens"]+=num_out or 0
            p["input_samples"]+=n is not None;p["output_samples"]+=num_out is not None
            if family=="Novita" and n is not None:
                if cache is None or cache>n:p["cache_unknown"]+=1;cache=None
                p["cached_tokens"]+=cache or 0
            ir=rate.get("input_per_m");orr=rate.get("output_per_m")
            cr=rate.get("cache_per_m")
            if n is not None and ir is not None and orr is not None and (num_out is not None or orr==0):
                # If no cache breakdown, estimate all input at the ordinary rate.
                if not cache or cr is not None:
                    amount=((n-(cache or 0))*ir+(cache or 0)*(cr or 0)+(num_out or 0)*orr)/1e6
        elif family=="ElevenLabs":
            chars=number(d.get("characters"));cc=number(d.get("character_cost"))
            p["characters"]+=chars or 0
            if cc is not None:p["character_cost"]+=cc;p["character_cost_samples"]+=1
            # API's character-cost is a provider meter, often in credit-equivalent
            # units. The public USD list rate is per submitted text character.
            # Do not multiply a credit-discounted count again by a character rate.
            if chars is not None and rate.get("per_1k_chars") is not None and (d.get("http_status")==200 or d.get("status")=="ok"):
                amount=chars*rate["per_1k_chars"]/1000
        if amount is not None:
            known+=amount;rated+=1
            p["estimated_usd"]=(p["estimated_usd"] or 0)+amount
        if amount is None or d.get("status") in {"error","cancelled"}:
            p["unrated_calls"]+=1;unknown+=1
    for p in groups.values():
        if p["estimated_usd"] is not None:p["estimated_usd"]=roundusd(p["estimated_usd"])
    totals={}
    for g in groups.values():
        v=totals.setdefault(g["provider"],{"provider":g["provider"],"estimated_usd":None,"unrated_calls":0,"calls":0,
                                           "input_tokens":0,"output_tokens":0,"input_samples":0,"output_samples":0,"characters":0,"character_cost":0,"character_cost_samples":0})
        for k in ("unrated_calls","calls","input_tokens","output_tokens","input_samples","output_samples","characters","character_cost","character_cost_samples"):
            v[k]+=g[k]
        if g["estimated_usd"] is not None:v["estimated_usd"]=roundusd((v["estimated_usd"] or 0)+g["estimated_usd"])
    clocks=[scene_clock(t) for t in turns]
    seconds=sum(c["total_ms"] for c in clocks if c)/1000
    confirmed=sum(c["total_ms"] for c,t in zip(clocks,turns) if c and t.airing_completed_at)/1000
    total=roundusd(known) if rated else None
    projection=roundusd(known*3600/seconds) if rated and seconds>=60 else None
    voice=totals.get("ElevenLabs")
    monthly=override("PODCAST_ELEVENLABS_PLAN_MONTHLY_USD")
    credits=override("PODCAST_ELEVENLABS_PLAN_CREDITS")
    allocation=None
    if monthly is not None and credits and voice and voice["character_cost_samples"]:
        amount=voice["character_cost"]*monthly/credits
        allocation={"monthly_usd":monthly,"monthly_credits":credits,"metered_units":voice["character_cost"],
                    "allocated_usd":roundusd(amount),"partial":voice["character_cost_samples"]!=voice["calls"],
                    "projected_hour_usd":roundusd(amount*3600/seconds) if seconds>=60 else None}
    return {"version":1,"mode":mode,"catalog_date":CATALOG_DATE,"currency":"USD",
            "groups":list(groups.values()),"provider_totals":list(totals.values()),"configured_rates":live_rates(),
            "calls":sum(p["calls"] for p in groups.values()),"unrated_calls":unknown,
            "known_cost_usd":total,"partial":bool(unknown),"audio_seconds":round(seconds,2),
            "confirmed_audio_seconds":round(confirmed,2),"audio_turns":sum(bool(c) for c in clocks),
            "published_turns":len(turns),"projected_hour_usd":projection,
            "voice_cache_hits":sum(r["kind"]=="cache_hit" for r in rows),"voice_plan_allocation":allocation,
            "note":"Valor de lista estimado, no factura ni saldo. Incluye trabajo preparado/descartado registrado. No incluye pruebas de voz o ideas fuera del episodio, activos sonoros precargados, impuestos ni otras cuotas. Las respuestas antiguas pueden carecer de modelo o uso; las llamadas sin datos no se valoran. La proyección usa minutos de audio publicado (escena y pausas), no tiempo de espera de red; exige al menos 60 segundos. Las tarifas del servidor pueden sustituir el catálogo."}
