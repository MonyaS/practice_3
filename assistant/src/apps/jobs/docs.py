from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, JsonValue


class JobCreatedResponse(BaseModel):
    job_id: str = Field(description="Poll GET /jobs/{job_id} with it.")
    status: Literal["pending"] = "pending"


class JobStatusResponse(BaseModel):
    job_id: str
    status: Literal["pending", "running", "done", "failed"]
    result: dict[str, JsonValue] | None = Field(
        default=None,
        description="When done: {run, answer} (the run may be requires_action).",
    )
    error: str | None = Field(default=None, description="When failed.")
