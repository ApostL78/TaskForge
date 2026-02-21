from fastapi import FastAPI

app = FastAPI(title="TaskForge Agent Simulator", version="0.1.0")


@app.get("/health")
async def health():
    return {"status": "ok"}
