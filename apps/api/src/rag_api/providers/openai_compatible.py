from collections.abc import AsyncIterator, Sequence
from typing import cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from rag_api.providers.protocols import ChatMessage


class OpenAICompatibleChatProvider:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float,
    ) -> None:
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key)
        self.model = model
        self.temperature = temperature

    async def stream(
        self, messages: Sequence[ChatMessage]
    ) -> AsyncIterator[str]:
        request_messages = [
            cast(
                ChatCompletionMessageParam,
                {"role": message.role, "content": message.content},
            )
            for message in messages
        ]
        stream = await self.client.chat.completions.create(
            model=self.model,
            messages=request_messages,
            temperature=self.temperature,
            stream=True,
        )
        async for event in stream:
            if event.choices and (content := event.choices[0].delta.content):
                yield content


class OpenAICompatibleEmbeddingProvider:
    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key)
        self.model = model

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        response = await self.client.embeddings.create(
            model=self.model,
            input=list(texts),
        )
        return [
            item.embedding for item in sorted(response.data, key=lambda item: item.index)
        ]
