"""Optional private studio boundary; default Compose bind remains localhost.
Basic credentials never go into query params, snapshots or provider calls.
"""
import base64
import binascii
import hmac
import os
import re
from urllib.parse import urlsplit
from starlette.responses import JSONResponse
from starlette.datastructures import Headers,MutableHeaders

INGRESS=re.compile(r"^/api/episodes/[^/]+/chat-ingress(?:/batch)?$")
STREAM=re.compile(r"^/api/episodes/[^/]+/broadcast/stream$")
SAFE={"GET","HEAD","OPTIONS"}
MAX_BODY=1024*1024

def enabled(name):return os.getenv(name,"").strip().lower() in {"1","true","yes"}

def settings():
    password=os.getenv("PODCAST_ADMIN_PASSWORD","")
    user=os.getenv("PODCAST_ADMIN_USER","producer")
    required=enabled("PODCAST_REQUIRE_AUTH") or bool(password)
    valid=bool(user and ":" not in user and len(password)>=16)
    return required,valid,user,password

def compare(a,b):
    return hmac.compare_digest(a.encode("utf-8"),b.encode("utf-8"))

def authorized(header,user,password):
    try:
        scheme,encoded=header.split(" ",1)
        if scheme.lower()!="basic":return False
        value=base64.b64decode(encoded,validate=True).decode("utf-8")
        u,p=value.split(":",1)
        return compare(u,user) & compare(p,password)
    except (ValueError,UnicodeError,binascii.Error,AttributeError):return False

def origin_tuple(url):
    try:
        p=urlsplit(url)
        if p.scheme not in {"http","https"} or not p.hostname or p.username or p.password:return None
        if p.path not in {"","/"} or p.query or p.fragment:return None
        return (p.scheme,p.hostname,p.port or (443 if p.scheme=="https" else 80))
    except (TypeError,ValueError):return None

def origin_allowed(scope,headers):
    value=headers.get("origin")
    if headers.get("sec-fetch-site","").lower()=="cross-site":return False
    if value is None:return True
    target=origin_tuple(value)
    if target is None:return False
    configured=os.getenv("PODCAST_ALLOWED_ORIGIN","").strip()
    if configured:return target==origin_tuple(configured)
    host=headers.get("host","")
    return target==origin_tuple(scope.get("scheme","http")+"://"+host)

class StudioAccess:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":return await self.app(scope,receive,send)
        path=scope.get("path","");method=scope.get("method","GET");headers=Headers(scope=scope)
        required,valid,user,password=settings()
        health=path=="/healthz" and method in {"GET","HEAD"}
        ingress=bool(method=="POST" and INGRESS.fullmatch(path))
        public_audio=bool(enabled("PODCAST_PUBLIC_STREAM") and method in {"GET","HEAD"} and STREAM.fullmatch(path))
        async def reject(status,message,extra=None):
            return await JSONResponse({"detail":message},status_code=status,
                headers={"Cache-Control":"no-store",**(extra or {})})(scope,receive,send)
        if required and not valid and not health:
            return await reject(503,"Estudio privado sin credencial válida. Configura una contraseña larga en el servidor.")
        if required and not (health or ingress or public_audio) and not authorized(headers.get("authorization",""),user,password):
            return await reject(401,"Acceso al estudio no autorizado.",{"WWW-Authenticate":'Basic realm="Gizmito y Perlita", charset="UTF-8"'})
        if method not in SAFE and not ingress and not origin_allowed(scope,headers):
            return await reject(403,"Origen de escritura no autorizado.")
        # Bound requests before JSON parsing. The reverse proxy should enforce
        # the same max body size, rate limits, TLS and timeout policy.
        if method not in SAFE:
            raw=headers.get("content-length")
            if raw is not None:
                try:oversized=int(raw)>MAX_BODY or int(raw)<0
                except ValueError:return await reject(400,"Longitud de solicitud inválida.")
                if oversized:return await reject(413,"Solicitud demasiado grande.")
            # Buffer at most 1 MiB even for chunked requests; replay ASGI body.
            total=0;parts=[]
            while True:
                msg=await receive()
                if msg["type"]=="http.disconnect":return
                if msg["type"]!="http.request":continue
                body=msg.get("body",b"");total+=len(body)
                if total>MAX_BODY:return await reject(413,"Solicitud demasiado grande.")
                parts.append(body)
                if not msg.get("more_body",False):break
            used=False
            original_receive=receive
            async def receive_body():
                nonlocal used
                if not used:
                    used=True
                    return {"type":"http.request","body":b"".join(parts),"more_body":False}
                return await original_receive()
            receive=receive_body
        async def secure_send(msg):
            if msg["type"]=="http.response.start":
                h=MutableHeaders(scope=msg)
                h["X-Content-Type-Options"]="nosniff"
                h["Referrer-Policy"]="no-referrer"
                h["X-Frame-Options"]="DENY"
                if path.startswith("/api/") or required:h["Cache-Control"]="no-store"
            await send(msg)
        await self.app(scope,receive,secure_send)
