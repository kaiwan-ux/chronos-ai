import logging
from typing import List, Optional
from src.domain.entities import Conversation, Message
from src.domain.repositories.conversation_repository import ConversationRepository

logger = logging.getLogger("chronos.application.memory_service")


class MemoryService:
    """
    Application-level memory and session management service.
    Coordinates database persistence for chat history threads and messages.
    """

    def __init__(self, repo: ConversationRepository) -> None:
        self._repo = repo

    async def get_or_create_conversation(
        self,
        conversation_id: Optional[str] = None,
        first_message_text: str = "New Chat",
    ) -> Conversation:
        """
        Retrieves an existing conversation or creates a new one with a dynamic title.
        """
        if conversation_id:
            convo = await self._repo.get_conversation(conversation_id)
            if convo:
                return convo

        # Summarize title from first user query (up to 45 chars)
        title = first_message_text[:45].strip()
        if len(first_message_text) > 45:
            title += "..."

        if not title:
            title = "New Chat"

        new_convo = Conversation(title=title)
        if conversation_id:
            new_convo.id = conversation_id

        await self._repo.save_conversation(new_convo)
        logger.info(f"Created conversation thread '{title}' (ID: {new_convo.id})")
        return new_convo

    async def save_message(self, message: Message) -> Message:
        """
        Persists a single chat message.
        """
        return await self._repo.save_message(message)

    async def get_conversation_history(self, conversation_id: str) -> List[Message]:
        """
        Retrieves the full list of messages in a conversation.
        """
        return await self._repo.get_messages(conversation_id)

    async def list_conversations(self, limit: int = 100) -> List[Conversation]:
        """
        List all conversations, sorted by update timestamp.
        """
        return await self._repo.list_conversations(limit=limit)

    async def delete_conversation(self, conversation_id: str) -> bool:
        """
        Deletes a conversation and all its messages.
        """
        return await self._repo.delete_conversation(conversation_id)
