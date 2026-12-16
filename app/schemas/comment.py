from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class CommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16_000)
    ] = Field(examples=["I reproduced this on the report page."])


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(examples=[8])
    bug_id: int = Field(examples=[42])
    user_id: int = Field(examples=[2])
    content: str = Field(examples=["I reproduced this on the report page."])
    created_at: datetime = Field(examples=["2026-01-01T09:00:00"])
