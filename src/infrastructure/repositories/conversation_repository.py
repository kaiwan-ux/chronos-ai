import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.domain.entities import Conversation, Message, Citation
from src.domain.repositories.conversation_repository import ConversationRepository
from src.infrastructure.models import ConversationModel, MessageModel

logger = logging.getLogger("chronos.infrastructure.repositories.conversation")


def _citation_to_dict(citation: Citation) -> dict:
    return {
        "document_id": citation.document_id,
        "filename": citation.filename,
        "page_number": citation.page_number,
        "text": citation.text,
        "score": citation.score,
    }


def _dict_to_citation(data: dict) -> Citation:
    return Citation(
        document_id=data["document_id"],
        filename=data["filename"],
        page_number=data["page_number"],
        text=data["text"],
        score=data["score"],
    )


def _conversation_to_domain(model: ConversationModel) -> Conversation:
    return Conversation(
        id=model.id,
        title=model.title,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _message_to_domain(model: MessageModel) -> Message:
    citations_data = model.citations or []
    citations = [_dict_to_citation(c) for c in citations_data]
    return Message(
        id=model.id,
        conversation_id=model.conversation_id,
        role=model.role,
        content=model.content,
        citations=citations,
        created_at=model.created_at,
    )


class SQLAlchemyConversationRepository(ConversationRepository):
    """
    Async SQLAlchemy 2.0 implementation of ConversationRepository.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save_conversation(self, conversation: Conversation) -> Conversation:
        model = ConversationModel(
            id=conversation.id,
            title=conversation.title,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        )
        self._session.add(model)
        await self._session.flush()
        logger.debug(f"Saved conversation record: {conversation.id}")
        return conversation

    async def get_conversation(self, conversation_id: str) -> Conversation | None:
        model = await self._session.get(ConversationModel, conversation_id)
        if not model:
            return None
        return _conversation_to_domain(model)

    async def list_conversations(self, limit: int = 100) -> list[Conversation]:
        stmt = (
            select(ConversationModel)
            .order_by(ConversationModel.updated_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        models = result.scalars().all()
        return [_conversation_to_domain(m) for m in models]

    async def delete_conversation(self, conversation_id: str) -> bool:
        model = await self._session.get(ConversationModel, conversation_id)
        if not model:
            logger.debug(f"Delete conversation attempted on non-existent ID: {conversation_id}")
            return False

        await self._session.delete(model)
        await self._session.flush()
        logger.info(f"Deleted conversation thread: {conversation_id}")
        return True

    async def save_message(self, message: Message) -> Message:
        citations_data = [_citation_to_dict(c) for c in message.citations]
        model = MessageModel(
            id=message.id,
            conversation_id=message.conversation_id,
            role=message.role,
            content=message.content,
            citations=citations_data,
            created_at=message.created_at,
        )
        self._session.add(model)
        await self._session.flush()
        logger.debug(f"Saved message record: {message.id} for conversation {message.conversation_id}")
        return message

    async def get_messages(self, conversation_id: str) -> list[Message]:
        stmt = (
            select(MessageModel)
            .where(MessageModel.conversation_id == conversation_id)
            .order_by(MessageModel.created_at.asc())
        )
        result = await self._session.execute(stmt)
        models = result.scalars().all()
        return [_message_to_domain(m) for m in models]
