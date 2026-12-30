"""Keep the whole pytest run offline and deterministic.

Local shells often export live DeepSeek / SQS / agent flags from `.env`. Tests
must ignore those so they never call the network or a real queue.
"""

from __future__ import annotations

import os

for _key in (
    "SQS_GRIEVANCE_SUBMITTED_URL",
    "NIVARAN_SQS_URL",
    "SQS_GRIEVANCE_DLQ_URL",
    "SQS_ROUTE_READY_URL",
    "NIVARAN_DB_PERSIST",
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_API_KEYS",
    "DEEPSEEK_API_KEY_BACKUP",
    "GEMINI_API_KEY",
    "GEMINI_API_KEYS",
    "GEMINI_API_KEY_BACKUP",
    "GOOGLE_API_KEY",
    "DEEPGRAM_API_KEY",
    "BREVO_API_KEY",
    "CITIZEN_EMAIL_ENABLED",
):
    os.environ.pop(_key, None)

os.environ["LLM_PROVIDER"] = "mock"
os.environ["NIVARAN_POLICY_RUNTIME"] = "0"
os.environ["NIVARAN_ESCALATION"] = "0"
os.environ["NIVARAN_DURABLE_INTAKE"] = "0"
os.environ["NIVARAN_WORKFLOW_REVIEW"] = "0"
os.environ["NIVARAN_USE_AGENT"] = "0"
os.environ["NIVARAN_ALLOW_INMEMORY"] = "1"
os.environ["EMBEDDING_PROVIDER"] = "mock"
os.environ["WORKER_SQS_ENABLED"] = "0"
