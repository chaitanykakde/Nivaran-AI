"""Offline Deepgram speech proxy tests. No network and no stored audio."""

from __future__ import annotations

from fastapi.testclient import TestClient

from domain import deepgram_speech
from main import app

client = TestClient(app)


class _FakeResp:
    def __init__(self, status_code=200, payload=None, content=b"", headers=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.content = content
        self.headers = headers or {"Content-Type": "audio/mpeg"}

    def json(self):
        return self._payload


def test_mudkhed_transcript_correction_requires_explicit_taluka():
    normalize = deepgram_speech._normalize_transcribed_taluka
    assert normalize("मुधखेडित तालुका में पानी की पाइपलाइन फ़ट गई है।") == "मुदखेड तालुका में पानी की पाइपलाइन फ़ट गई है।"
    assert normalize("मुधखेडित बाजार") == "मुधखेडित बाजार"
    assert normalize("मुखेड तालुका") == "मुखेड तालुका"


def test_speech_status_reports_availability(monkeypatch):
    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "test-key")
    r = client.get("/api/speech/status")
    assert r.status_code == 200
    assert r.json()["available"] is True
    assert r.json()["provider"] == "deepgram"


def test_stt_rejects_empty_audio(monkeypatch):
    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "test-key")
    r = client.post("/api/speech/stt", content=b"", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 400


def test_stt_unavailable_without_key(monkeypatch):
    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "")
    r = client.post("/api/speech/stt", content=b"fake-audio", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 503


def test_stt_returns_transcript_and_detected_language(monkeypatch):
    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "test-key")

    def fake_post(url, **kwargs):
        assert "listen" in url
        assert ("language", "multi") in kwargs["params"]
        assert ("model", "nova-3") in kwargs["params"]
        from nivaran_catalog.talukas import TALUKA_NAMES

        keyterms = {value for key, value in kwargs["params"] if key == "keyterm"}
        assert set(TALUKA_NAMES) <= keyterms
        assert not any(key == "keywords" for key, _ in kwargs["params"])
        assert kwargs["content"] == b"webm-bytes"
        return _FakeResp(
            payload={
                "results": {
                    "channels": [
                        {
                            "alternatives": [
                                {
                                    "transcript": "रस्त्यावर मोठे खड्डे आहेत",
                                    "confidence": 0.98,
                                    "languages": ["mr"],
                                }
                            ]
                        }
                    ]
                }
            }
        )

    monkeypatch.setattr("httpx.post", fake_post)
    r = client.post("/api/speech/stt", content=b"webm-bytes", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transcript"] == "रस्त्यावर मोठे खड्डे आहेत"
    assert body["language"] == "mr"


def test_stt_empty_transcript_asks_to_retry(monkeypatch):
    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "test-key")
    monkeypatch.setattr(
        "httpx.post",
        lambda *a, **k: _FakeResp(
            payload={"results": {"channels": [{"alternatives": [{"transcript": ""}]}]}}
        ),
    )
    r = client.post("/api/speech/stt", content=b"silence", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 422


def test_tts_returns_audio_bytes(monkeypatch):
    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "test-key")

    def fake_post(url, **kwargs):
        assert "speak" in url
        assert kwargs["params"]["model"] == "flux-anjali-hi"
        assert "पानी" in kwargs["json"]["text"]
        return _FakeResp(content=b"ID3fake-mp3", headers={"Content-Type": "audio/mpeg"})

    monkeypatch.setattr("httpx.post", fake_post)
    r = client.post("/api/speech/tts", json={"text": "पानी की पाइप लीक हो रही है।", "language": "hi"})
    assert r.status_code == 200, r.text
    assert r.content == b"ID3fake-mp3"
    assert r.headers["content-type"].startswith("audio/")


def test_parse_live_event_maps_interim_and_final():
    interim = deepgram_speech.parse_live_event({
        "type": "Results",
        "is_final": False,
        "speech_final": False,
        "channel": {"alternatives": [{"transcript": "water pipe", "languages": ["en"]}]},
    })
    assert interim["type"] == "transcript"
    assert interim["transcript"] == "water pipe"
    assert interim["is_final"] is False

    final = deepgram_speech.parse_live_event({
        "type": "Results",
        "is_final": True,
        "speech_final": True,
        "channel": {"alternatives": [{"transcript": "रस्त्यावर खड्डे आहेत", "languages": ["mr"]}]},
    })
    assert final["speech_final"] is True
    assert final["language"] == "mr"
    assert deepgram_speech.parse_live_event({"type": "UtteranceEnd"}) == {"type": "utterance_end"}
    # A silent piece carries no language, so it can never reset the speaker to English.
    silent = deepgram_speech.parse_live_event(
        {"type": "Results", "is_final": True, "channel": {"alternatives": [{"transcript": ""}]}}
    )
    assert silent["language"] is None
    url = deepgram_speech.live_listen_url()
    assert "encoding=linear16" in url and "language=multi" in url and "keyterm=Kinwat" in url


def test_mixed_turn_uses_dominant_provider_word_language():
    event = deepgram_speech.parse_live_event({
        "type": "Results",
        "is_final": True,
        "channel": {"alternatives": [{
            "transcript": "A water pipeline is leaking in Loha.",
            "languages": ["hi", "en"],
            "words": [{"language": "en-IN"}] * 6 + [{"language": "hi"}],
        }]},
    })
    assert event["language"] == "en"


def test_live_stt_without_key_closes(monkeypatch):
    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "")
    with client.websocket_connect("/api/speech/stt/live") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "error"


def test_speech_status_advertises_live(monkeypatch):
    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "test-key")
    r = client.get("/api/speech/status")
    assert r.json()["live"] is True


def test_resolve_language_prefers_marathi_markers():
    assert deepgram_speech.resolve_language("पाणी गळत आहे", ["hi"]) == "mr"
    assert deepgram_speech.resolve_language("पानी लीक हो रहा है", ["mr"]) == "hi"
    assert deepgram_speech.resolve_language("Street light is off", ["en"]) == "en"


def test_stream_and_recording_use_same_deepgram_language_hint(monkeypatch):
    from urllib.parse import parse_qs, urlparse

    monkeypatch.setattr(deepgram_speech, "api_key", lambda: "test-key")
    query = parse_qs(urlparse(deepgram_speech.live_listen_url("mr")).query)
    assert query["language"] == ["multi"]
    assert query["language_hint"] == ["mr"]

    def fake_post(url, **kwargs):
        assert ("language_hint", "mr") in kwargs["params"]
        return _FakeResp(payload={"results": {"channels": [{
            "alternatives": [{"transcript": "शिवाजी चौक"}]
        }]}})

    monkeypatch.setattr("httpx.post", fake_post)
    response = client.post("/api/speech/stt?language_hint=mr", content=b"test-wav")
    assert response.status_code == 200
    assert response.json()["language"] == "mr"
