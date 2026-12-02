"""Pydantic schemas for conversational assistant, structured filters, tool calls, and memory."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class StructuredSearchFilter(BaseModel):
    """Structured search filters extracted from a natural-language user request."""

    query: str = Field(default="", description="Core semantic search query describing role and skills.")
    location: Optional[str] = Field(default=None, description="City, region, or 'Remote' if requested.")
    experience_level: Optional[str] = Field(
        default=None,
        description="One of Internship, Entry-Level, Mid-Level, Senior, Lead if specified.",
    )
    needs_clarification: bool = Field(
        default=False,
        description="True when the request is too vague to search meaningfully without asking a follow-up question.",
    )
    clarifying_question: Optional[str] = Field(
        default=None,
        description="A concise clarifying question when needs_clarification is True.",
    )


class ToolCallTrace(BaseModel):
    """Audit record of a single validated backend tool execution."""

    tool_name: str
    arguments: Dict[str, Any]
    status: str  # "success" | "rejected" | "error"
    summary: str


class ChatRequest(BaseModel):
    candidate_id: str = Field(..., min_length=1, max_length=64)
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = Field(default=None, max_length=64)


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    tool_calls: List[ToolCallTrace] = Field(default_factory=list)
    structured_filters: Optional[StructuredSearchFilter] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatResponse(BaseModel):
    conversation_id: str
    candidate_id: str
    assistant_message: str
    llm_available: bool
    fallback_used: bool = False
    structured_filters: Optional[StructuredSearchFilter] = None
    tool_calls: List[ToolCallTrace] = Field(default_factory=list)
    referenced_job_ids: List[str] = Field(default_factory=list)
    remembered_preferences: Dict[str, Any] = Field(default_factory=dict)


class ConversationSummary(BaseModel):
    conversation_id: str
    candidate_id: str
    title: str
    remembered_preferences: Dict[str, Any] = Field(default_factory=dict)
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationDetail(BaseModel):
    conversation_id: str
    candidate_id: str
    title: str
    remembered_preferences: Dict[str, Any] = Field(default_factory=dict)
    messages: List[MessageOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
