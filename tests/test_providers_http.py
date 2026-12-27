import os
import unittest
from unittest.mock import AsyncMock, patch

from app import providers


class FakeResponse:
    def __init__(self, status, payload=None, headers=None, invalid_json=False):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self.headers = headers or {}
        self.invalid_json = invalid_json

    def json(self):
        if self.invalid_json:
            raise ValueError("not json")
        return self._payload


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, *args, **kwargs):
        self.calls += 1
        return self.responses.pop(0)


class ProviderHttpTests(unittest.IsolatedAsyncioTestCase):
    async def test_retries_rate_limit_then_succeeds(self):
        limited = FakeResponse(429, {"error": {"code": "RATE_LIMIT_EXCEEDED"}}, {"retry-after": "1"})
        ok = FakeResponse(200, {"choices": [{"message": {"content": "{}"}}]})
        client = FakeClient([limited, ok])
        with patch.dict(os.environ, {"NOVITA_API_KEY": "test-key"}), \
             patch.object(providers.httpx, "AsyncClient", return_value=client), \
             patch.object(providers.asyncio, "sleep", new=AsyncMock()) as slept:
            data = await providers.post("Novita", providers.NOVITA_URL, "NOVITA_API_KEY", {"model": "x"}, 5)
        self.assertEqual(data["choices"][0]["message"]["content"], "{}")
        self.assertEqual(client.calls, 2)
        slept.assert_awaited_once()
        self.assertEqual(slept.await_args.args[0], 1.0)

    async def test_token_limit_message_after_retries(self):
        limited = FakeResponse(429, {"error": {"code": "TOKEN_LIMIT_EXCEEDED"}})
        client = FakeClient([limited, limited, limited, limited])
        with patch.dict(os.environ, {"NOVITA_API_KEY": "test-key"}), \
             patch.object(providers.httpx, "AsyncClient", return_value=client), \
             patch.object(providers.asyncio, "sleep", new=AsyncMock()):
            with self.assertRaisesRegex(providers.ProviderError, "límite temporal de tokens"):
                await providers.post("Novita", providers.NOVITA_URL, "NOVITA_API_KEY", {"model": "x"}, 5)
        self.assertEqual(client.calls, 4)

    async def test_auth_error_is_not_retried(self):
        denied = FakeResponse(403, {"error": {"code": "NOT_ENOUGH_BALANCE", "message": "secret provider text"}})
        client = FakeClient([denied])
        with patch.dict(os.environ, {"NOVITA_API_KEY": "test-key"}), \
             patch.object(providers.httpx, "AsyncClient", return_value=client), \
             patch.object(providers.asyncio, "sleep", new=AsyncMock()) as slept:
            with self.assertRaisesRegex(providers.ProviderError, "HTTP 403") as error:
                await providers.post("Novita", providers.NOVITA_URL, "NOVITA_API_KEY", {"model": "x"}, 5)
        self.assertEqual(client.calls, 1)
        slept.assert_not_awaited()
        self.assertNotIn("secret provider text", str(error.exception))
        self.assertIn("clave o el saldo", str(error.exception))
