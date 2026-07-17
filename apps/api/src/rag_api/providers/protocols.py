from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


class ChatProvider(Protocol):
    def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[str]: ...


class EmbeddingProvider(Protocol):
    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class RerankProvider(Protocol):
    async def rerank(
        self, query: str, passages: Sequence[str]
    ) -> list[float]: ...


@dataclass(frozen=True)
class ProviderBundle:
    chat: ChatProvider
    embedding: EmbeddingProvider
    rerank: RerankProvider
