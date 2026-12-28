"""Evaluate synthetic complaints through a loopback API without filing them."""
import argparse
from array import array
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import math
from pathlib import Path
from random import Random
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
import unicodedata
from urllib.parse import urlsplit
from uuid import uuid4
import wave

import httpx

REPORTS = [
    ("en", "A water pipeline is leaking at the bus station main entrance in Loha taluka.", "C003", "Loha"),
    ("hi", "लोहा तालुका के बस स्टैंड के मुख्य द्वार पर पानी की पाइपलाइन लीक हो रही है।", "C003", "Loha"),
    ("mr", "लोहा तालुक्यात बस स्थानकाच्या मुख्य प्रवेशद्वाराजवळ पाण्याच्या पाइपमधून गळती होत आहे.", "C003", "Loha"),
    ("en", "Garbage has piled up at the main market gate in Kandhar taluka for three days.", "C007", "Kandhar"),
    ("hi", "मुदखेड तालुका में शिवाजी चौक के पास पानी की पाइपलाइन फट गई है।", "C003", "Mudkhed"),
    ("mr", "अर्धापूर तालुक्यात शिवाजी चौकाजवळ पाण्याची पाइपलाइन फुटली आहे.", "C003", "Ardhapur"),
]
AMBIGUOUS = [
    ("en", "Water is leaking from a public pipe somewhere in Nanded."),
    ("hi", "नांदेड में पानी की पाइपलाइन लीक है, मुझे जगह का नाम पता नहीं।"),
    ("mr", "नांदेडमध्ये पाण्याची पाइपलाइन गळते आहे पण ठिकाण माहित नाही."),
]


def words(text):
    return "".join(ch if ch.isalnum() or ch.isspace() or unicodedata.category(ch).startswith("M") else " "
                   for ch in text.casefold()).split()


def word_errors(expected, actual):
    target, received = words(expected), words(actual)
    previous = list(range(len(received) + 1))
    for index, expected_word in enumerate(target, start=1):
        current = [index]
        for offset, actual_word in enumerate(received, start=1):
            current.append(min(previous[offset] + 1, current[-1] + 1,
                               previous[offset - 1] + (expected_word != actual_word)))
        previous = current
    return previous[-1] / max(1, len(target))


def add_noise(audio):
    """Resample TTS output and add repeatable broadband noise at 15 dB SNR."""
    with TemporaryDirectory() as scratch:
        source = Path(scratch) / "speech"
        target = Path(scratch) / "speech.wav"
        source.write_bytes(audio)
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", str(source), str(target)],
                       check=True, capture_output=True)
        with wave.open(str(target), "rb") as wav:
            params = wav.getparams()
            samples = array("h", wav.readframes(wav.getnframes()))
    rms = math.sqrt(sum(sample ** 2 for sample in samples) / max(1, len(samples)))
    rng = Random(42)
    noisy = array("h", (max(-32768, min(32767, round(sample + rng.gauss(0, rms / 10 ** .75))))
                        for sample in samples))
    output = BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams(params)
        wav.writeframes(noisy.tobytes())
    return output.getvalue(), "audio/wav"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8008")
    parser.add_argument("--challenge-only", action="store_true", help="Run noisy and mixed-language voice cases")
    args = parser.parse_args()
    if urlsplit(args.url).hostname not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("Use an isolated loopback API")
    fixtures = [(mode, *entry) for mode in ("text", "voice") for entry in REPORTS]
    fixtures += [("uncertain", language, text, None, None) for language, text in AMBIGUOUS]
    if args.challenge_only:
        if not shutil.which("afconvert"):
            parser.error("The noise fixture requires afconvert")
        fixtures = [("voice-noisy", *REPORTS[index]) for index in (0, 1, 2)]
        fixtures.append(("voice-mixed", "hi",
                         "लोहा तालुका में main bus stand के सामने water pipeline लीक हो रही है।", "C003", "Loha"))

    def evaluate(case):
        mode, language, text, category, taluka = case
        started = time.perf_counter()
        result = dict(mode=mode, language=language, expected_category=category, expected_taluka=taluka)
        stage = "intake"
        try:
            with httpx.Client(base_url=args.url, timeout=60) as api:
                utterance = text
                if mode.startswith("voice"):
                    stage = "tts"
                    sound = api.post("/api/speech/tts", json={"text": text, "language": language})
                    sound.raise_for_status()
                    stage = "stt"
                    audio, mime = sound.content, sound.headers["Content-Type"]
                    if mode == "voice-noisy":
                        audio, mime = add_noise(audio)
                    recognized = api.post("/api/speech/stt", content=audio, headers={"Content-Type": mime})
                    recognized.raise_for_status()
                    speech = recognized.json()
                    utterance = speech["transcript"]
                    result.update(detected_speech_language=speech["language"], transcript=utterance,
                                  word_error_rate=round(word_errors(text, utterance), 3))
                stage = "intake"
                response = api.post("/api/intake/session/start", json={
                    "channel": "WEB", "text": utterance, "message_id": str(uuid4()),
                    "language_code": result.get("detected_speech_language", language),
                })
                response.raise_for_status()
                draft = response.json()
                card = draft["draft_card"]
                result.update(status=draft["status"], actual_category=card["category_id"],
                              actual_taluka=card["broad_location_taluka"], intent=draft["intent"],
                              fallback=draft["fallback_reason"], missing=draft["missing_required_fields"])
                if mode == "uncertain":
                    result["passed"] = draft["status"] == "NEEDS_INFO" and bool(
                        {"location_spot", "taluka_id", "location"} & set(result["missing"])
                    )
                else:
                    result["passed"] = category == result["actual_category"] and taluka == result["actual_taluka"]
                    if mode.startswith("voice"):
                        result["passed"] &= language == result["detected_speech_language"]
        except (httpx.HTTPError, KeyError, subprocess.CalledProcessError, wave.Error) as error:
            result.update(passed=False, error=f"{stage}: {type(error).__name__}")
            if isinstance(error, httpx.HTTPStatusError):
                result["http_status"] = error.response.status_code
        return {**result, "seconds": round(time.perf_counter() - started, 2)}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(evaluate, fixtures))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(row["passed"] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
