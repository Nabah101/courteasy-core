from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.auth import router

app = FastAPI(title="Courteasy Core")
app.include_router(router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Never echo passwords or arbitrary request fields.
    return JSONResponse({"detail": "Ungültige Eingabe."}, status_code=422)


@app.get("/health")
async def health():
    """Public readiness endpoint for the API process."""
    return {"status": "ok"}
