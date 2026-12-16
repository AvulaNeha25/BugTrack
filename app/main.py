import logging
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.routers import auth, bugs, comments, dashboard


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(examples=["ok"])


logging.basicConfig(level=logging.INFO)
app = FastAPI(title="BugTrack", description="REST API for tracking bugs.")
app.include_router(auth.router)
app.include_router(bugs.router)
app.include_router(comments.router)
app.include_router(dashboard.router)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # Validation errors can contain raw inputs, including passwords.
    detail = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get(
    "/health",
    tags=["Health"],
    summary="Check API health",
    description="Return the API's liveness status. This endpoint is public.",
    response_description="The API is responding.",
    responses={200: {"content": {"application/json": {"example": {"status": "ok"}}}}},
)
def health() -> HealthResponse:
    return HealthResponse(status="ok")
