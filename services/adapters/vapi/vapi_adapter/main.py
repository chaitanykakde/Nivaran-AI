"""Dedicated local process: Vapi webhook only, no backend startup/import side effects."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import hmac
import json
import logging
import os

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .backend import IntakeBackend
from .bridge import Bridge, ToolError
from .config import Settings
from .handover import uses_legacy

MAX_BODY_BYTES = 256 * 1024


def create_app(settings: Settings | None = None, *, transport=None, clock=None):
    @asynccontextmanager
    async def lifespan(app):
        config = settings or Settings.from_env()
        # HTTP debug logging can expose header values. This standalone service never enables it.
        for name in ("httpx", "httpcore"):
            logging.getLogger(name).setLevel(logging.WARNING)
        async with httpx.AsyncClient(
            base_url=config.backend_url.rstrip("/"), timeout=config.backend_timeout_seconds,
            follow_redirects=False, trust_env=False, transport=transport,
        ) as client:
            bridge = Bridge(config, IntakeBackend(client), **({"clock": clock} if clock else {}))
            app.state.bridge = bridge

            async def expire():
                while True:
                    await asyncio.sleep(5)
                    bridge.sweep()

            janitor = asyncio.create_task(expire())
            try:
                yield
            finally:
                janitor.cancel()
                with suppress(asyncio.CancelledError):
                    await janitor
                for session in bridge.sessions.values():
                    session.clear("ENDED")
                bridge.sessions.clear()

    app = FastAPI(title="Nivaran Vapi adapter", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    def response(data, status=200):
        return JSONResponse(data, status_code=status, headers={"Cache-Control": "no-store"})

    @app.get("/health")
    async def health():
        config = app.state.bridge.settings
        return {"status": "ok", "service": "vapi-adapter",
                "build": os.getenv("NIVARAN_RELEASE_SHA"), "cutover_at": config.cutover_at,
                "legacy_expires_at": config.cutover_at + config.session_ttl_seconds if config.cutover_at else None}

    @app.post("/webhooks/vapi")
    async def webhook(request: Request):
        bridge = app.state.bridge
        expected = "Bearer " + bridge.settings.webhook_secret.get_secret_value()
        if not hmac.compare_digest(request.headers.get("authorization", "").encode(), expected.encode()):
            return response({"error": "unauthorized"}, 401)
        if request.url.query:
            return response({"error": "query_parameters_not_allowed"}, 400)
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return response({"error": "application_json_required"}, 415)
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_BODY_BYTES:
                return response({"error": "request_too_large"}, 413)
        try:
            payload = json.loads(body)
            message = payload["message"]
            if not isinstance(message, dict) or not isinstance(message.get("call"), dict):
                raise ValueError
            header_call = request.headers.get("x-call-id")
            if header_call is not None and header_call != message["call"].get("id"):
                return response({"error": "call_header_mismatch"}, 403)
        except (ValueError, TypeError, KeyError):
            return response({"error": "invalid_webhook_envelope"}, 400)
        try:
            if uses_legacy(message, bridge.settings, bridge.clock()):
                # The bearer credential was already checked. Forward only to the
                # explicitly configured loopback predecessor, with no redirects.
                async with httpx.AsyncClient(
                    timeout=bridge.settings.backend_timeout_seconds,
                    follow_redirects=False, trust_env=False, transport=transport,
                ) as client:
                    try:
                        legacy = await client.post(bridge.settings.legacy_url + "/webhooks/vapi",
                                                   headers={"Authorization": expected}, json={"message": message})
                        if legacy.status_code not in {200, 400, 401, 403, 413, 415}:
                            raise ValueError
                        result = legacy.json()
                        if not isinstance(result, dict):
                            raise ValueError
                        return response(result, legacy.status_code)
                    except (httpx.RequestError, ValueError):
                        # Never create a replacement draft when an old call's
                        # completion or confirmation outcome is uncertain.
                        return response({"error": "previous_call_bridge_temporarily_unavailable"}, 503)
            return response(await bridge.handle(message))
        except ToolError as error:
            # Valid tool calls get Vapi's per-tool error envelope even for session errors.
            calls = message.get("toolCallList")
            if message.get("type") == "tool-calls" and isinstance(calls, list) and 1 <= len(calls) <= 8:
                ids = [item.get("id") for item in calls if isinstance(item, dict)]
                if len(ids) == len(calls) and all(isinstance(i, str) and 0 < len(i) <= 128 for i in ids):
                    return response({"results": [{"toolCallId": i, "error": str(error)} for i in ids]})
            return response({"error": str(error)}, 400)

    return app


app = create_app()
