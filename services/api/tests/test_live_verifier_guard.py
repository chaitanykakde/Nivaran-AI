"""Live-provider credentials never enter the ordinary offline verifier by accident."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "guarded_verifier_environment", ROOT / "scripts/workflow_checks/environment.py"
)
environment = importlib.util.module_from_spec(spec)
spec.loader.exec_module(environment)
DSN = "postgresql://synthetic@127.0.0.1:55439/nivaran_policy_test"


def test_live_mode_requires_explicit_opt_in(monkeypatch, tmp_path):
    monkeypatch.delenv("NIVARAN_LIVE_MODEL_TEST", raising=False)
    with pytest.raises(ValueError, match="Explicit live-model"):
        environment.LocalWorkflowLab(DSN, tmp_path / "blocked", live_models=True)
    assert not (tmp_path / "blocked").exists()


def test_offline_mode_does_not_inherit_model_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-key-never-used")
    lab = environment.LocalWorkflowLab(DSN, tmp_path / "offline")
    assert lab.env["LLM_PROVIDER"] == "mock"
    assert "DEEPSEEK_API_KEY" not in lab.env


def test_live_mode_retains_only_approved_model_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("NIVARAN_LIVE_MODEL_TEST", "1")
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-key-never-used")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-cloud-key-never-used")
    lab = environment.LocalWorkflowLab(DSN, tmp_path / "live", live_models=True)
    assert lab.env["LLM_PROVIDER"] == "deepseek"
    assert lab.env["DEEPSEEK_API_KEY"] == "synthetic-key-never-used"
    assert "AWS_SECRET_ACCESS_KEY" not in lab.env
