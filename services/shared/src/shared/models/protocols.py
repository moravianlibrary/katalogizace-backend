from typing import Protocol, Iterable
from openai.types.chat import ChatCompletionMessageParam
import logging

logger = logging.getLogger(__name__)


class LLMClient(Protocol):
    def chat_completion(
        self,
        model: str,
        messages: Iterable[ChatCompletionMessageParam],
        temperature: float = 0.1,
    ) -> str:
        """
        Make a chat completion call and return the raw response text.

        Args:
            model: The name/identifier of the model to use
            messages: List of message dictionaries with 'role' and 'content'
            temperature: temperature for the model

        Returns:
            str: The raw response content from the LLM

        Raises:
            Exception: If the API call fails
        """
        ...
