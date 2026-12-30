"""Test-only intake model timing hook; no prompts, responses or credentials logged."""

import json
import os
import time

from domain.goal_llm import LiveGoalLLM

original = LiveGoalLLM.complete


def measured(self, *args, **kwargs):
    began = time.perf_counter()
    record = {
        "stage": "intake",
        "passed": False,
        "prompt_characters": len(args[0]) if args else 0,
    }
    try:
        result = original(self, *args, **kwargs)
        record.update(
            passed=True, model=self.model, tool_calls=len(result.get("tool_calls", []))
        )
        return result
    finally:
        record["milliseconds"] = round((time.perf_counter() - began) * 1000, 2)
        path = os.environ["NIVARAN_MODEL_METRICS_FILE"]
        fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "a") as handle:
            handle.write(json.dumps(record) + "\n")


LiveGoalLLM.complete = measured
from main import app  # noqa: F401
