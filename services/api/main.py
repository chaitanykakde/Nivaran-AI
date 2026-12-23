from fastapi import FastAPI

app = FastAPI(title="Nivaran AI API", version="0.0.0")


@app.get("/health")
def health():
    return {"status": "ok", "service": "api", "part": 1}
