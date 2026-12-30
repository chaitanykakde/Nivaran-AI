"""Public speech proxy: Deepgram STT/TTS. Audio is never stored."""

from __future__ import annotations

import asyncio
import json
from time import monotonic
from urllib.parse import parse_qs, urlsplit

from nivaran_catalog.usage import error_status, record_usage_event

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from domain.deepgram_speech import (
    SpeechError,
    api_key,
    live_listen_url,
    parse_live_event,
    speech_available,
    synthesize,
    transcribe,
)

router = APIRouter(prefix="/api/speech", tags=["speech"])


class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    language: str | None = None


def _error(exc: SpeechError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@router.get("/status")
def speech_status():
    available = speech_available()
    return {"available": available, "provider": "deepgram", "live": available}


@router.post("/stt")
async def speech_to_text(request: Request):
    """Transcribe a raw audio body. The recording is discarded after this call."""
    try:
        audio = await request.body()
        result = await run_in_threadpool(
            transcribe, audio, request.headers.get("content-type"), request.query_params.get("language_hint")
        )
        return result
    except SpeechError as exc:
        return _error(exc)


@router.websocket("/stt/live")
async def speech_to_text_live(ws: WebSocket):
    """Proxy live PCM or browser container audio to Deepgram without storing it."""
    await ws.accept()
    if not speech_available():
        await ws.send_json({"type": "error", "detail": "Speech service is not configured."})
        await ws.close(code=1013)
        return

    try:
        import websockets
    except ImportError:
        await ws.send_json({"type": "error", "detail": "Live speech is unavailable."})
        await ws.close(code=1011)
        return

    language_hint = ws.query_params.get("language_hint")
    endpoint = live_listen_url(language_hint, container_audio=ws.query_params.get("format") == "container")
    params = parse_qs(urlsplit(endpoint).query)
    model = "nova-3:multi:live" + (":keyterm" if params.get("keyterm") else "")
    started = monotonic()
    duration = None
    outcome = "SUCCESS"
    try:
        async with websockets.connect(
            endpoint,
            additional_headers={"Authorization": f"Token {api_key()}"},
            max_size=2_000_000,
            ping_interval=20,
            ping_timeout=20,
        ) as dg:
            await ws.send_json({"type": "ready"})
            finishing = asyncio.Event()

            async def client_to_deepgram() -> None:
                try:
                    while True:
                        message = await ws.receive()
                        if message.get("type") == "websocket.disconnect":
                            break
                        data = message.get("bytes")
                        if data:
                            await dg.send(data)
                            continue
                        text = message.get("text")
                        if text:
                            if "CloseStream" in text:
                                break
                            await dg.send(text)
                except WebSocketDisconnect:
                    pass
                finally:
                    finishing.set()
                    try:
                        await dg.send('{"type":"CloseStream"}')
                    except Exception:
                        pass

            async def deepgram_to_client() -> None:
                nonlocal duration, outcome
                async for raw in dg:
                    try:
                        payload = json.loads(raw)
                        if payload.get("type") == "Metadata":
                            duration = payload.get("duration")
                        elif payload.get("type") == "Error":
                            outcome = "ERROR"
                    except (ValueError, TypeError, AttributeError):
                        pass
                    event = parse_live_event(raw, language_hint)
                    if event is None:
                        continue
                    await ws.send_json(event)

            client_task = asyncio.create_task(client_to_deepgram())
            dg_task = asyncio.create_task(deepgram_to_client())
            try:
                await asyncio.wait({client_task, dg_task}, return_when=asyncio.FIRST_COMPLETED)
                if not finishing.is_set() and not client_task.done():
                    # An upstream disconnect ends the live attempt. The browser retains the recording for retry.
                    outcome = "ERROR"
                    await dg_task
                    await ws.send_json({"type": "error", "detail": "Live speech disconnected."})
                else:
                    await client_task
                    await asyncio.wait_for(dg_task, timeout=4)
                    await ws.send_json({"type": "complete"})
            finally:
                for task in (client_task, dg_task):
                    if not task.done():
                        task.cancel()
                await asyncio.gather(client_task, dg_task, return_exceptions=True)

    except Exception as exc:
        outcome = error_status(exc)
        try:
            await ws.send_json({"type": "error", "detail": "Could not start live speech."})
        except Exception:
            pass
    finally:
        record_usage_event("STT", "deepgram", model, started, seconds=duration, status=outcome)
        try:
            await ws.close()
        except Exception:
            pass


@router.post("/tts")
def text_to_speech(req: TtsRequest):
    try:
        audio, content_type = synthesize(req.text, req.language)
        return Response(content=audio, media_type=content_type)
    except SpeechError as exc:
        return _error(exc)
