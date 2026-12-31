"""Opt-in-by-episode durable telemetry. No request/response text or credentials."""
import asyncio
import contextvars
import functools
import logging
import math
import os
from time import perf_counter
from contextlib import contextmanager

log=logging.getLogger(__name__)
_scope=contextvars.ContextVar("episode_trace",default=None)
_attempts=contextvars.ContextVar("provider_attempts",default=None)
_observed=contextvars.ContextVar("provider_observed_usage",default=None)

def event(store,episode_id,kind,**fields):
    if not store or not episode_id:return
    try:store.record_trace(episode_id,kind,fields)
    except Exception:log.warning("No se pudo guardar telemetría (%s)",kind)

def episode_phase(name, *, buffer=False, planner=False):
    def decorate(fn):
        @functools.wraps(fn)
        async def wrapped(*args,**kwargs):
            ep=getattr(args[0],"ep",None) if buffer else args[0]
            store=kwargs.get("store") if planner else getattr(ep,"store",None)
            eid=kwargs.get("episode_id") if planner else getattr(ep,"id",None)
            token=_scope.set((store,eid,name))
            start=perf_counter();status="ok"
            try:return await fn(*args,**kwargs)
            except asyncio.CancelledError:status="cancelled";raise
            except Exception:status="error";raise
            finally:
                event(store,eid,"phase",phase=name,status=status,ms=round((perf_counter()-start)*1000))
                _scope.reset(token)
        return wrapped
    return decorate

@contextmanager
def episode_scope(ep,phase):
    """Attribute standalone moderation, editorial and audio work to the episode."""
    token=_scope.set((ep.store,ep.id,phase))
    try:yield
    finally:_scope.reset(token)

def voice_usage(model,characters,response):
    """Keep only metering metadata, even if local alignment/splitting fails."""
    data=_observed.get()
    if data is None:return
    headers=getattr(response,"headers",{})
    try:
        charged=int(headers.get("character-cost",""))
        if charged<0:charged=None
    except (TypeError,ValueError):charged=None
    data.update(model=model,characters=characters,character_cost=charged,
                character_basis="submitted_text",http_status=response.status_code)

def attempt():
    count=_attempts.get()
    if count is not None:_attempts.set(count+1)

def provider_call(label=None):
    def decorate(fn):
        @functools.wraps(fn)
        async def wrapped(*args,**kwargs):
            scope=_scope.get()
            if not scope:return await fn(*args,**kwargs)
            store,eid,phase=scope
            name=label or (args[0] if args else kwargs["label"]);start=perf_counter();status="ok";result=None
            tok=_attempts.set(0);obs=_observed.set({})
            try:
                result=await fn(*args,**kwargs)
                return result
            except asyncio.CancelledError:status="cancelled";raise
            except Exception:status="error";raise
            finally:
                usage=result.get("usage",{}) if isinstance(result,dict) else {}
                def num(*keys):
                    for k in keys:
                        n=usage.get(k) if isinstance(usage,dict) else None
                        if isinstance(n,int) and not isinstance(n,bool) and n>=0:return n
                    return None
                chars=getattr(result,"characters",None)
                if label=="ElevenLabsJoint" and result is not None:
                    chars=sum(getattr(x,"characters",0) for x in getattr(result,"clips",[]))
                data=_observed.get() or {}
                payload=(args[3] if len(args)>3 else kwargs.get("payload")) if name in {"Novita","JEV"} else None
                model=(result.get("model") if isinstance(result,dict) else None) or (payload.get("model") if isinstance(payload,dict) else None)
                details=usage.get("prompt_tokens_details") if isinstance(usage,dict) else None
                cached=details.get("cached_tokens") if isinstance(details,dict) else None
                if type(cached) is not int or cached<0:cached=None
                event(store,eid,"provider",provider=name,phase=phase,status=status,
                      attempts=max(1,_attempts.get()),ms=round((perf_counter()-start)*1000),
                      input_tokens=num("prompt_tokens","input_tokens"),output_tokens=num("completion_tokens","output_tokens"),
                      cached_input_tokens=cached,model=data.get("model") or (model if isinstance(model,str) else None),
                      characters=data.get("characters",chars if isinstance(chars,int) else None),
                      character_cost=data.get("character_cost"),character_basis=data.get("character_basis"),
                      http_status=data.get("http_status"),metering_version=2)
                _observed.reset(obs);_attempts.reset(tok)
        return wrapped
    return decorate

def p90(values):
    return sorted(values)[math.ceil(.9*len(values))-1] if values else None

def report(rows,turns=(),budget=None):
    # Rows include calls for discarded forecasts, not just emitted dialogue.
    providers={}
    for r in rows:
        if r["kind"]!="provider":continue
        d=r["data"];p=providers.setdefault(d["provider"],{"calls":0,"attempts":0,"errors":0,"cancelled":0,"input_tokens":0,"output_tokens":0,"characters":0,"usage_samples":0,"latencies":[]})
        p["calls"]+=1;p["attempts"]+=d["attempts"]
        p["errors"]+=d["status"]=="error";p["cancelled"]+=d["status"]=="cancelled"
        p["latencies"].append(d["ms"])
        for k in ("input_tokens","output_tokens","characters"):p[k]+=d.get(k) or 0
        p["usage_samples"]+=any(d.get(k) is not None for k in ("input_tokens","output_tokens","characters"))
    known=0.;complete=bool(providers);rated=0
    for name,p in providers.items():
        p["p90_ms"]=p90(p.pop("latencies"))
        try:
            if name in {"Novita","JEV"}:
                ir=float(os.environ["PODCAST_RATE_"+name.upper()+"_INPUT_PER_M"])
                orate=float(os.environ["PODCAST_RATE_"+name.upper()+"_OUTPUT_PER_M"])
                estimate=(ir*p["input_tokens"]+orate*p["output_tokens"])/1_000_000
                valid=min(ir,orate)>=0 and math.isfinite(estimate)
            else:
                rate=float(os.environ["PODCAST_RATE_ELEVENLABS_PER_1K_CHARS"])
                estimate=rate*p["characters"]/1000
                valid=rate>=0 and math.isfinite(estimate)
            if valid:known+=estimate;rated+=1
            else:complete=False
        except (KeyError,ValueError):complete=False
        if p["usage_samples"]!=p["calls"] or p["errors"] or p["cancelled"]:complete=False
    return {"version":1,"providers":providers,"discarded_drafts":sum(r["data"].get("count",0) for r in rows if r["kind"]=="discard"),
            "published":len(turns),"fallbacks":sum(bool(t.script and t.script.delivery=="fallback") for t in turns),
            "confirmed":sum(bool(t.airing_completed_at) for t in turns),
            "cost_usd":round(known,6) if complete else None,"known_cost_usd":round(known,6) if rated else None,
            "cache_hits":sum(r["kind"]=="cache_hit" for r in rows),"cost_note":"Estimación solo con tarifas configuradas y uso observado; no factura. Las llamadas fallidas pueden tener cargos desconocidos.",
            "recent_decisions":[{"turn":t.index,"action":t.action,"intent":t.decision.intent,"reason":t.decision.reason,
                                 "context_id":t.studio_context_id,"delivery":t.script.delivery if t.script else t.dialogue_provider} for t in turns[-12:]]}
