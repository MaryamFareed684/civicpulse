from fastapi import FastAPI

app = FastAPI(
    title="CivicPulse API",
    version="0.1.0",
    description="Workflow and resolution API for CivicPulse",
)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "civicpulse-api"}