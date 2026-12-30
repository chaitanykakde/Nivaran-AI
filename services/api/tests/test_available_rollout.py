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


def test_launch_keeps_private_environment_and_allows_collector_command(
    rollout, tmp_path, monkeypatch
):
    import stat

    module, events = rollout
    # Restore the actual launch helper; the fixture replaces it to test worker ordering.
    spec = importlib.util.spec_from_file_location(
        "rollout_launch_check", ROOT / "infra/docker/rollout_available.py"
    )
    actual = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(actual)
    monkeypatch.setattr(actual, "docker", lambda *args: events.append(args) or "")
    old = {
        "Config": {
            "Env": [
                "DATABASE_URL=synthetic-private-value",
                "NIVARAN_OFFICIAL_NOTICES=0",
            ],
            "Cmd": ["old-api"],
        },
        "NetworkSettings": {"Networks": {"test-network": {}}},
        "HostConfig": {"Binds": ["/tmp/data:/data"]},
    }
    command = [
        "python",
        "services/notice-collector/worker.py",
        "serve",
        "--official",
        "--deployment",
    ]
    actual.launch(
        old,
        "collector",
        "image",
        SHA,
        tmp_path,
        environment={
            "NIVARAN_OFFICIAL_NOTICES": "1",
            "NIVARAN_NOTICE_TARGET_DATABASE": "app",
        },
        command=command,
    )
    private = tmp_path / "collector.env"
    assert stat.S_IMODE(private.stat().st_mode) == 0o600
    assert "DATABASE_URL=synthetic-private-value\n" in private.read_text()
    assert "NIVARAN_OFFICIAL_NOTICES=1\n" in private.read_text()
    assert "synthetic-private-value" not in repr(events)
    assert events[-1][-len(command) :] == tuple(command)
    assert "-p" not in events[-1]


def test_notice_stage_checks_collector_before_exposing_enabled_api(
    rollout, tmp_path, monkeypatch
):
    from io import BytesIO

    module, events = rollout
    (tmp_path / "private" / ("rollout-" + SHA) / "manifest.json").unlink()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "rollout",
            "stage",
            "--image",
            "tested-image",
            "--sha",
            SHA,
            "--root",
            str(tmp_path),
            "--port",
            "0",
            "--enable-official-notices",
            "--notice-database",
            "app",
        ],
    )
    monkeypatch.setattr(
        module.urllib.request,
        "urlopen",
        lambda *args, **kwargs: BytesIO(json.dumps({"build": SHA}).encode()),
    )
    options = []

    def launch(old, name, *args, **kwargs):
        options.append((name, kwargs))
        events.append(("launch", name))

    monkeypatch.setattr(module, "launch", launch)
    module.main()
    collector, api = options
    assert collector[0].startswith("nivaran-notice-collector-")
    assert collector[1]["environment"]["NIVARAN_NOTICE_TARGET_DATABASE"] == "app"
    assert collector[1]["command"][-2:] == ["--official", "--deployment"]
    assert api[1]["environment"]["NIVARAN_OFFICIAL_NOTICES"] == "1"
    checked = next(i for i, event in enumerate(events) if event[0] == "exec")
    exposed = next(i for i, event in enumerate(events) if event == ("launch", api[0]))
    assert checked < exposed
    state = json.loads(
        (tmp_path / "private" / ("rollout-" + SHA) / "manifest.json").read_text()
    )
    assert state["environment"] == {"NIVARAN_OFFICIAL_NOTICES": "1"}
    assert state["notice_collector"] == collector[0]


def test_notice_worker_activation_uses_staged_configuration(
    rollout, tmp_path, monkeypatch
):
    module, events = rollout
    manifest = tmp_path / "private" / ("rollout-" + SHA) / "manifest.json"
    state = json.loads(manifest.read_text())
    state["environment"] = {"NIVARAN_OFFICIAL_NOTICES": "1"}
    manifest.write_text(json.dumps(state))
    monkeypatch.setenv("NIVARAN_ORIGIN_SWITCH_VERIFIED", SHA)
    options = []
    monkeypatch.setattr(
        module, "launch", lambda *args, **kwargs: options.append(kwargs)
    )
    module.main()
    assert len(options) == 8
    assert all(item["environment"] == state["environment"] for item in options)
