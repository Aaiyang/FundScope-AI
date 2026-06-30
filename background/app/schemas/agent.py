from __future__ import annotations

from pydantic import BaseModel, Field


class AgentChatRequest(BaseModel):
    session_id: str = "default"
    message: str = Field(min_length=2)
    context: dict = Field(default_factory=dict)


class FeedbackCreate(BaseModel):
    trace_id: str
    rating: int = Field(ge=1, le=5)
    feedback_type: str = "useful"
    comment: str = ""
