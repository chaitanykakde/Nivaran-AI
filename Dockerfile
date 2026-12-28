# Multi-stage production image for the Nivaran AI backend.
# One image serves BOTH the FastAPI API and the SQS worker (command differs per
# service in compose). Includes contracts + api + intake-agent + workers.

FROM python:3.12-slim AS builder
WORKDIR /app
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
# Install the shared contracts package + runtime deps (all have wheels; no build tools needed).
COPY packages/contracts /app/packages/contracts
COPY packages/catalog /app/packages/catalog
COPY packages/db /app/packages/db
RUN pip install --no-cache-dir /app/packages/contracts /app/packages/catalog /app/packages/db \
    fastapi uvicorn websockets "psycopg[binary]" boto3 httpx langgraph langgraph-checkpoint-postgres redis \
    python-multipart pillow google-auth requests

FROM python:3.12-slim AS final
WORKDIR /app
RUN useradd -m appuser
COPY --from=builder /opt/venv /opt/venv
# Full repo tree is needed so agent_bridge resolves services/intake-agent/app at runtime.
COPY . /app
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app:/app/services/api:/app/services/intake-agent/app:/app/packages/catalog:/app/packages/db:/app/packages/contracts" \
    PYTHONUNBUFFERED=1
EXPOSE 8000
USER appuser
# Default command = API; the worker service overrides it in compose.
CMD ["uvicorn", "main:app", "--app-dir", "services/api", "--host", "0.0.0.0", "--port", "8000"]
