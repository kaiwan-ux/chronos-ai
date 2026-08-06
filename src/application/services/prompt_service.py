import logging
from typing import Any, Dict, List, Optional
from src.domain.entities import Message

logger = logging.getLogger("chronos.application.prompt_service")


class PromptService:
    """
    Handles prompt generation by constructing structured prompts.
    Grounds LLM responses in the retrieved document context.
    """

    def build_chat_messages(
        self,
        query: str,
        context_chunks: List[Dict[str, Any]],
        history: Optional[List[Message]] = None,
    ) -> List[Dict[str, str]]:
        """
        Builds the structured chat messages payload including:
          1. System instructions (with hallucination prevention & grounding)
          2. Formatted retrieved context chunks
          3. Optional conversation history
          4. User query
        """
        # Format the retrieved context with clear delimiters and references
        context_parts = []
        for idx, chunk in enumerate(context_chunks):
            part = (
                f"--- Document {idx + 1}: {chunk.get('filename', 'Unknown')} (Page {chunk.get('page_number', 1)}) ---\n"
                f"{chunk.get('text', '')}\n"
            )
            context_parts.append(part)

        context_str = "\n".join(context_parts) if context_parts else "No context documents retrieved."

        # Define the system prompt with strict hallucination controls
        system_content = (
            "You are Chronos AI, an expert document analysis assistant that provides detailed, comprehensive answers.\n\n"
            "CRITICAL INSTRUCTIONS:\n"
            "1. Provide DETAILED and COMPREHENSIVE answers using the exact text from the documents below.\n"
            "2. Quote extensively from the documents using quotation marks: \"exact text from document\"\n"
            "3. When the user asks for results, findings, or details, extract ALL relevant information including:\n"
            "   - Specific metrics, numbers, and percentages\n"
            "   - Performance comparisons\n"
            "   - Key findings and results\n"
            "   - Methods and approaches\n"
            "   - Any tables, figures, or data mentioned\n"
            "4. Organize complex answers with:\n"
            "   - Clear sections or bullet points\n"
            "   - Multiple quotes showing different aspects\n"
            "   - Complete context from the documents\n"
            "5. DO NOT summarize or condense - provide the FULL relevant content from the documents.\n"
            "6. DO NOT invent references - the document names are shown in the headers below.\n"
            "7. If information is spread across multiple documents, combine and quote from all relevant sources.\n"
            "8. If the documents don't contain sufficient information, say: \"The provided documents contain limited information on this topic.\"\n\n"
            "Documents provided:\n"
            f"{context_str}\n\n"
            "Remember: Give detailed, comprehensive answers with extensive quotes. The user wants thorough information, not summaries."
        )

        messages: List[Dict[str, str]] = []
        messages.append({"role": "system", "content": system_content})

        # Append conversation history if present
        if history:
            for msg in history:
                messages.append({"role": msg.role, "content": msg.content})

        # Append current user query
        messages.append({"role": "user", "content": query})

        return messages

    def build_conversation_messages(
        self,
        query: str,
        history: Optional[List[Message]] = None,
    ) -> List[Dict[str, str]]:
        """Build a lightweight prompt for greetings and casual conversation."""
        messages: List[Dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "You are Chronos AI. Respond warmly and concisely to casual "
                    "conversation. Do not claim to have searched documents unless "
                    "document retrieval was actually performed."
                ),
            }
        ]
        for message in (history or [])[-6:]:
            messages.append({"role": message.role, "content": message.content})
        messages.append({"role": "user", "content": query})
        return messages

