# Intake API (Component 1)

Canonical intake HTTP surface. The running FastAPI app still lives in
`services/api` so existing Docker/uvicorn entrypoints keep working.

This folder is the target boundary for Component 1. New intake routes should
land in `services/api` until the process entrypoint is switched.
