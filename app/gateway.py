"""Connection pooling and bounded per-episode provider work."""
import asyncio
import copy
import functools
import hashlib
import json
import os
import weakref
from collections import OrderedDict
from contextlib import asynccontextmanager
import httpx
from . import telemetry

_loops=weakref.WeakKeyDictionary()

def settings_int(name,default,minimum,maximum):
    try:return max(minimum,min(maximum,int(os.getenv(name,str(default)))))
    except ValueError:return default

def state():
    loop=asyncio.get_running_loop()
    if loop not in _loops:
        _loops[loop]={"client":None,"gates":{},"reservations":{},"voice_cache":OrderedDict(),"voice_locks":{}}
    return _loops[loop]

async def start():
    st=state()
    if st["client"] is None:
        try:st["client"]=httpx.AsyncClient(follow_redirects=False,limits=httpx.Limits(max_connections=12,max_keepalive_connections=8))
        except (ImportError,ValueError):
            # A missing optional proxy transport must not prevent local/demo startup.
            st["client"]=None

async def close():
    st=state()
    if st["client"]:await st["client"].aclose()
    _loops.pop(asyncio.get_running_loop(),None)

class ScopedClient:
    def __init__(self,client,timeout):self.client=client;self.timeout=timeout
    async def post(self,*args,**kwargs):return await self.client.post(*args,timeout=self.timeout,**kwargs)

@asynccontextmanager
async def client(timeout,follow_redirects=False):
    pool=state()["client"]
    if pool is not None:
        yield ScopedClient(pool,timeout)
    else:
        async with httpx.AsyncClient(timeout=timeout,follow_redirects=follow_redirects) as c:yield c

def llm_gate(error_type):
    def decorate(fn):
        @functools.wraps(fn)
        async def wrapped(label,*args,**kwargs):
            st=state()
            lane="JEV:moderation" if label=="JEV" and kwargs.get("lane")=="moderation" else label
            capacity=settings_int("PODCAST_JEV_MODERATION_CONCURRENCY",2,1,8) if lane=="JEV:moderation" else settings_int("PODCAST_LLM_CONCURRENCY",2,1,8)
            gate=st["gates"].setdefault(lane,asyncio.Semaphore(capacity))
            async with gate:
                scope=telemetry._scope.get()
                key=None
                cap=settings_int("PODCAST_MAX_LLM_CALLS_PER_EPISODE",0,0,100000)
                if cap and scope and scope[0] and scope[1]:
                    store,eid,_=scope;key=eid
                    count=store.llm_call_count(eid)
                    active=st["reservations"].get(key,0)
                    if count+active>=cap:raise error_type("Presupuesto de inferencias del episodio agotado; se conserva la pauta.")
                    st["reservations"][key]=active+1
                try:return await fn(label,*args,**kwargs)
                finally:
                    if key:
                        st["reservations"][key]-=1
                        if not st["reservations"][key]:st["reservations"].pop(key,None)
        return wrapped
    return decorate

def cache_voice(fn):
    @functools.wraps(fn)
    async def wrapped(text,plan):
        scope=telemetry._scope.get()
        if not scope or not scope[0] or not scope[1]:return await fn(text,plan)
        store,eid,_=scope;st=state()
        digest=hashlib.sha256(json.dumps([eid,text,plan.model_dump()],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        cache=st["voice_cache"];lock=st["voice_locks"].setdefault(digest,asyncio.Lock())
        try:
            async with lock:
                if digest in cache:
                    cache.move_to_end(digest);telemetry.event(store,eid,"cache_hit",provider="ElevenLabs")
                    return copy.deepcopy(cache[digest])
                result=await fn(text,plan)
                if len(result.mp3)<=8_000_000:
                    cache[digest]=copy.deepcopy(result)
                    while len(cache)>16 or sum(len(r.mp3) for r in cache.values())>32_000_000:cache.popitem(last=False)
                return result
        finally:
            if not lock.locked() and not getattr(lock,"_waiters",None):st["voice_locks"].pop(digest,None)
    return wrapped
