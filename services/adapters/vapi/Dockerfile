# Build from repository root with -f services/adapters/vapi/Dockerfile.
FROM python:3.12-slim
WORKDIR /app
COPY packages/contracts /packages/contracts
COPY packages/catalog /packages/catalog
COPY services/adapters/vapi/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt /packages/contracts /packages/catalog \
    && useradd --uid 10001 --create-home adapter
COPY services/adapters/vapi/vapi_adapter /app/vapi_adapter
USER adapter
EXPOSE 8002
CMD ["uvicorn", "vapi_adapter.main:app", "--host", "0.0.0.0", "--port", "8002", "--workers", "1", "--no-access-log"]
