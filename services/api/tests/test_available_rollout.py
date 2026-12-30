"""Verify rollout ordering without Docker, AWS, or production configuration."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SHA = "a" * 40


@pytest.fixture
def rollout(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "available_rollout", ROOT / "infra/docker/rollout_available.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    folder = tmp_path / "private" / ("rollout-" + SHA)
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(
        json.dumps({"candidate": "candidate-api", "workers": {}})
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "rollout",
            "workers",
            "--image",
            "tested-image",
            "--sha",
            SHA,
            "--root",
            str(tmp_path),
        ],
    )
    events = []
    monkeypatch.setattr(
        module,
        "launch",
        lambda old, name, *args, **kwargs: events.append(("launch", name)),
    )
    monkeypatch.setattr(module, "docker", lambda *args: events.append(args) or "")
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        module,
        "inspect",
        lambda name: {
            "Config": {"Image": "previous-image"},
            "State": {"Running": True},
        },
    )
    return module, events


def test_origin_verification_required_before_any_worker_change(rollout, monkeypatch):
    module, events = rollout
    monkeypatch.delenv("NIVARAN_ORIGIN_SWITCH_VERIFIED", raising=False)
    with pytest.raises(ValueError, match="origin switch"):
        module.main()
    assert events == []


def test_new_workers_start_before_old_workers_stop_and_api_is_not_stopped(
    rollout, monkeypatch
):
    module, events = rollout
    monkeypatch.setenv("NIVARAN_ORIGIN_SWITCH_VERIFIED", SHA)
    module.main()
    launches = [(i, event[1]) for i, event in enumerate(events) if event[0] == "launch"]
    assert len(launches) == 8
    for index, name in launches:
        base = name.split("-next-")[0]
        stopped = next(
            i
            for i, e in enumerate(events)
            if e[0] == "stop" and e[-1].startswith(base + "-previous-")
        )
        assert index < stopped
    assert not any(e[0] == "stop" and "api" in e[-1] for e in events)


def test_failed_new_worker_preserves_old_worker(rollout, monkeypatch):
    module, events = rollout
    monkeypatch.setenv("NIVARAN_ORIGIN_SWITCH_VERIFIED", SHA)
    monkeypatch.setattr(
        module,
        "inspect",
        lambda name: {
            "Config": {"Image": "previous-image"},
            "State": {"Running": "-next-" not in name},
        },
    )
    with pytest.raises(RuntimeError, match="old worker remains"):
        module.main()
    assert not any(e[0] in {"stop", "rename"} for e in events)
