from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(examples=["ok"])


app = FastAPI(title="BugTrack", description="REST API for tracking bugs.")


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
