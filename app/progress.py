"""Transient, request-scoped editorial progress (no prompts or provider payloads)."""
import asyncio
import re
import time
from contextvars import ContextVar
from uuid import UUID

from starlette.responses import JSONResponse

TTL = 900
CAPACITY = 256
_operations = {}
_current = ContextVar("editorial_operation", default=None)


def tracked(method, path):
    return (
        method == "POST" and path in {"/api/ideas", "/api/stories", "/api/episodes"}
        or method == "PUT" and bool(re.fullmatch(r"/api/episodes/[^/]+/plan", path))
        or method == "POST" and bool(re.fullmatch(r"/api/episodes/[^/]+/plan/(approve|regenerate|refine)", path))
    )


class Operation:
    def __init__(self):
        self.started = self.changed = time.monotonic()
        self.ended = None
        self.status = "running"
        self.http_status = None
        self.stage = "received"
        self.message = "Solicitud recibida por el estudio"
        self.detail = ""
        self.provider = None
        self.wait_started = None
        self.wait_timeout = None
        self.blocks = None
        self.history = []
        self.record()

    def record(self):
        self.history.append({"stage": self.stage, "message": self.message,
                             "detail": self.detail, "elapsed_ms": round((time.monotonic()-self.started)*1000)})
        self.history = self.history[-24:]

    def snapshot(self):
        now = self.ended if self.ended is not None else time.monotonic()
        return {"status": self.status, "http_status": self.http_status,
                "stage": self.stage, "message": self.message, "detail": self.detail,
                "elapsed_ms": round((now-self.started)*1000),
                "stage_elapsed_ms": round((now-self.changed)*1000),
                "provider": self.provider,
                "wait_elapsed_ms": round((now-self.wait_started)*1000) if self.wait_started is not None else None,
                "wait_timeout_seconds": self.wait_timeout,
                "blocks": self.blocks, "history": list(self.history)}

    def finish(self, status):
        self.ended = self.changed = time.monotonic()
        self.http_status = status
        self.status = "succeeded" if status is not None and 200 <= status < 300 else "failed"
        self.provider = self.wait_started = self.wait_timeout = None
        self.stage = "finished"
        self.message = "Resultado preparado" if self.status == "succeeded" else "La solicitud no pudo completarse"
        self.detail = ""
        self.record()


def report(stage, message, detail="", *, blocks=None):
    op = _current.get()
    if op is None or op.ended is not None:
        return
    op.stage, op.message, op.detail = stage, message, detail
    op.changed = time.monotonic()
    if blocks is not None:
        op.blocks = {"ready": blocks[0], "total": blocks[1]}
    op.record()


def waiting(provider, timeout):
    op = _current.get()
    if op is not None and op.ended is None:
        op.provider, op.wait_timeout = provider, timeout
        op.wait_started = time.monotonic()


def received():
    op = _current.get()
    if op is not None:
        op.provider = op.wait_timeout = op.wait_started = None


def prune():
    now = time.monotonic()
    for key, op in list(_operations.items()):
        if op.ended is not None and now-op.ended > TTL:
            del _operations[key]


def status(operation_id):
    prune()
    op = _operations.get(operation_id)
    return op.snapshot() if op else None


class ProgressMiddleware:
    """Track explicitly opted-in requests; ordinary endpoints retain their contracts."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not tracked(scope["method"], scope["path"]):
            return await self.app(scope, receive, send)
        raw = dict(scope["headers"]).get(b"x-operation-id")
        if raw is None:
            return await self.app(scope, receive, send)
        try:
            key = str(UUID(raw.decode("ascii")))
            if key != raw.decode("ascii") or UUID(key).version != 4:
                raise ValueError
        except (ValueError, UnicodeError):
            return await JSONResponse({"detail": "Identificador de operación inválido."}, 422)(scope, receive, send)
        prune()
        if key in _operations:
            return await JSONResponse({"detail": "La operación ya existe."}, 409)(scope, receive, send)
        if len(_operations) >= CAPACITY:
            # Retain active requests; evict the oldest finished entry only.
            finished = [(op.ended, ident) for ident, op in _operations.items() if op.ended is not None]
            if not finished:
                return await JSONResponse({"detail": "Hay demasiadas operaciones activas."}, 503)(scope, receive, send)
            del _operations[min(finished)[1]]
        op = _operations[key] = Operation()
        token = _current.set(op)
        response_status = None

        async def observed_send(message):
            nonlocal response_status
            if message["type"] == "http.response.start":
                response_status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, observed_send)
        except asyncio.CancelledError:
            op.finish(None)
            raise
        except Exception:
            op.finish(500)
            raise
        else:
            op.finish(response_status)
        finally:
            _current.reset(token)
