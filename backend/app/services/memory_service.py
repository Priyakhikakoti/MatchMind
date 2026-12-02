"""
Candidate-isolated conversation memory service backed by SQLite.

Ensures:
- Every conversation is strictly scoped to a single `candidate_id`.
- Attempting to access or clear another candidate's conversation raises PermissionError.
- Stated preferences (e.g., location, experience_level, preferred_role) are persisted
  on the conversation so follow-up messages remember prior context.
"""

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.models.conversation import Conversation, Message
from app.schemas.chat import StructuredSearchFilter


class ConversationAccessError(PermissionError):
    """Raised when a candidate tries to access a conversation belonging to another user."""


class MemoryService:
    """Manages persistent SQLite conversation history and remembered preferences."""

    def get_or_create_conversation(
        self,
        db: Session,
        candidate_id: str,
        conversation_id: Optional[str] = None,
        initial_title: str = "Job Search Session",
    ) -> Conversation:
        candidate = db.query(Candidate).filter(Candidate.candidate_id == candidate_id).first()
        if not candidate:
            raise ValueError(f"Candidate '{candidate_id}' not found.")

        if conversation_id:
            conv = (
                db.query(Conversation)
                .filter(Conversation.conversation_id == conversation_id)
                .first()
            )
            if conv:
                if conv.candidate_id != candidate_id:
                    raise ConversationAccessError(
                        "Access denied: conversation belongs to a different candidate profile."
                    )
                return conv
            raise ValueError(f"Conversation '{conversation_id}' not found.")

        conv = Conversation(
            candidate_id=candidate_id,
            title=initial_title[:200],
            remembered_preferences={},
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return conv

    def get_conversation_for_candidate(
        self,
        db: Session,
        conversation_id: str,
        candidate_id: str,
    ) -> Conversation:
        conv = (
            db.query(Conversation)
            .filter(Conversation.conversation_id == conversation_id)
            .first()
        )
        if not conv:
            raise ValueError(f"Conversation '{conversation_id}' not found.")
        if conv.candidate_id != candidate_id:
            raise ConversationAccessError(
                "Access denied: cannot view another candidate's private conversation."
            )
        return conv

    def list_conversations_for_candidate(
        self,
        db: Session,
        candidate_id: str,
    ) -> List[Conversation]:
        return (
            db.query(Conversation)
            .filter(Conversation.candidate_id == candidate_id)
            .order_by(Conversation.updated_at.desc())
            .all()
        )

    def clear_conversation(
        self,
        db: Session,
        conversation_id: str,
        candidate_id: str,
    ) -> None:
        conv = self.get_conversation_for_candidate(db, conversation_id, candidate_id)
        db.delete(conv)
        db.commit()

    def append_message(
        self,
        db: Session,
        conversation: Conversation,
        role: str,
        content: str,
        tool_calls: Optional[List[dict]] = None,
        structured_filters: Optional[StructuredSearchFilter] = None,
    ) -> Message:
        msg = Message(
            conversation_id=conversation.conversation_id,
            role=role,
            content=content,
            tool_calls=tool_calls or [],
            structured_filters=structured_filters.model_dump() if structured_filters else None,
        )
        db.add(msg)

        # Update conversation title from first user message
        if role == "user" and conversation.title == "Job Search Session":
            snippet = content.strip().replace("\n", " ")[:60]
            if snippet:
                conversation.title = snippet

        db.commit()
        db.refresh(msg)
        return msg

    def update_remembered_preferences(
        self,
        db: Session,
        conversation: Conversation,
        extracted_filters: Optional[StructuredSearchFilter] = None,
        extra_prefs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        prefs = dict(conversation.remembered_preferences or {})

        if extracted_filters:
            if extracted_filters.location:
                prefs["preferred_location"] = extracted_filters.location
            if extracted_filters.experience_level:
                prefs["preferred_experience_level"] = extracted_filters.experience_level
            if extracted_filters.query and not extracted_filters.needs_clarification:
                prefs["last_search_topic"] = extracted_filters.query

        if extra_prefs:
            for k, v in extra_prefs.items():
                if v:
                    prefs[k] = v

        conversation.remembered_preferences = prefs
        db.commit()
        db.refresh(conversation)
        return prefs

    def get_recent_messages(
        self,
        db: Session,
        conversation_id: str,
        limit: int = 12,
    ) -> List[Message]:
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .order_by(Message.id.desc())
            .limit(limit)
            .all()
        )
        return list(reversed(messages))
