import hashlib
import re
from collections.abc import AsyncIterator, Sequence

from rag_api.providers.protocols import ChatMessage


class FakeChatProvider:
    def __init__(self, response: str = "Fake answer", chunk_size: int = 4) -> None:
        if chunk_size < 1:
            raise ValueError("chunk_size must be positive")
        self.response = response
        self.chunk_size = chunk_size

    async def stream(
        self, messages: Sequence[ChatMessage]
    ) -> AsyncIterator[str]:
        del messages
        for index in range(0, len(self.response), self.chunk_size):
            yield self.response[index : index + self.chunk_size]


class FakeEmbeddingProvider:
    def __init__(self, dimensions: int = 768) -> None:
        if dimensions < 1:
            raise ValueError("dimensions must be positive")
        self.dimensions = dimensions

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def _vector(self, text: str) -> list[float]:
        output: list[float] = []
        counter = 0
        while len(output) < self.dimensions:
            digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
            output.extend((byte / 127.5) - 1.0 for byte in digest)
            counter += 1
        return output[: self.dimensions]


class FakeRerankProvider:
    async def rerank(
        self, query: str, passages: Sequence[str]
    ) -> list[float]:
        query_tokens = set(re.findall(r"\w+", query.lower()))
        return [
            float(len(query_tokens & set(re.findall(r"\w+", passage.lower()))))
            for passage in passages
        ]
