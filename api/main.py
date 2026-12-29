from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from reports.router import router as reports_router
from fastapi.middleware.cors import CORSMiddleware

from cases.router import router as cases_router
from complaints.router import router as complaints_router
from shared.errors import ApiError

load_dotenv()  # reads api/.env (SUPABASE_URL, SUPABASE_SECRET_KEY, STORE_MODE ...)

app = FastAPI(
    title="CivicPulse API",
    version="0.1.0",
    description="Workflow and resolution API for CivicPulse",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    # Every error looks like the contract: {"error": {"code": ..., "message": ...}}
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "civicpulse-api"}


app.include_router(complaints_router)
app.include_router(reports_router)
app.include_router(cases_router)
