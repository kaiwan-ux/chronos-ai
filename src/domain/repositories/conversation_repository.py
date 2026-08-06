from abc import ABC, abstractmethod
from src.domain.entities import Conversation, Message


class ConversationRepository(ABC):
    """
    Abstract interface defining persistence operations for Conversation
    and Message domain entities.
    """

    @abstractmethod
    async def save_conversation(self, conversation: Conversation) -> Conversation:
        """Persist a new conversation thread."""
        pass

    @abstractmethod
    async def get_conversation(self, conversation_id: str) -> Conversation | None:
        """Retrieve a conversation thread by its ID."""
        pass

    @abstractmethod
    async def list_conversations(self, limit: int = 100) -> list[Conversation]:
        """List all active conversation threads sorted by updated_at descending."""
        pass

    @abstractmethod
    async def delete_conversation(self, conversation_id: str) -> bool:
        """Permanently delete a conversation and all its messages."""
        pass

    @abstractmethod
    async def save_message(self, message: Message) -> Message:
        """Persist a single chat message (either user or assistant)."""
        pass

    @abstractmethod
    async def get_messages(self, conversation_id: str) -> list[Message]:
        """Retrieve all messages in a conversation thread sorted by created_at ascending."""
        pass
