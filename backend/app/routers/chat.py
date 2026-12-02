"""Conversational AI assistant and candidate-isolated memory endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationSummary,
    MessageOut,
    StructuredSearchFilter,
    ToolCallTrace,
)
from app.services.agent_service import run_assistant_turn
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.llm_service import LLMService, get_llm_service
from app.services.memory_service import ConversationAccessError, MemoryService

router = APIRouter(prefix="/api/chat", tags=["AI Assistant & Memory"])

_memory_service = MemoryService()


@router.post("", response_model=ChatResponse)
def chat_with_assistant(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    llm_service: LLMService = Depends(get_llm_service),
):
    """Send a natural-language request to the MatchMind recruitment assistant."""
    try:
        return run_assistant_turn(
            db=db,
            embedding_service=embedding_service,
            llm_service=llm_service,
            memory_service=_memory_service,
            candidate_id=payload.candidate_id,
            user_message=payload.message,
            conversation_id=payload.conversation_id,
        )
    except ConversationAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/conversations", response_model=List[ConversationSummary])
def list_conversations(
    candidate_id: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    """List conversations belonging strictly to the specified candidate_id."""
    convs = _memory_service.list_conversations_for_candidate(db=db, candidate_id=candidate_id)
    return [
        ConversationSummary(
            conversation_id=c.conversation_id,
            candidate_id=c.candidate_id,
            title=c.title,
            remembered_preferences=c.remembered_preferences or {},
            message_count=len(c.messages),
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in convs
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str,
    candidate_id: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    """Fetch a conversation's messages, enforcing candidate_id isolation."""
    try:
        conv = _memory_service.get_conversation_for_candidate(
            db=db, conversation_id=conversation_id, candidate_id=candidate_id
        )
    except ConversationAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    messages_out = [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            tool_calls=[ToolCallTrace(**t) for t in (m.tool_calls or [])],
            structured_filters=(
                StructuredSearchFilter(**m.structured_filters)
                if m.structured_filters
                else None
            ),
            created_at=m.created_at,
        )
        for m in conv.messages
    ]
    return ConversationDetail(
        conversation_id=conv.conversation_id,
        candidate_id=conv.candidate_id,
        title=conv.title,
        remembered_preferences=conv.remembered_preferences or {},
        messages=messages_out,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def clear_conversation(
    conversation_id: str,
    candidate_id: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    """Clear/delete a candidate's conversation history."""
    try:
        _memory_service.clear_conversation(
            db=db, conversation_id=conversation_id, candidate_id=candidate_id
        )
    except ConversationAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
