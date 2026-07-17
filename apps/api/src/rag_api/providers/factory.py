from rag_api.core.config import Settings
from rag_api.core.models import UserModelSettings
from rag_api.providers.fake import (
    FakeChatProvider,
    FakeEmbeddingProvider,
    FakeRerankProvider,
)
from rag_api.providers.openai_compatible import (
    OpenAICompatibleChatProvider,
    OpenAICompatibleEmbeddingProvider,
)
from rag_api.providers.protocols import ProviderBundle


def build_provider_bundle(
    settings: Settings, model_settings: UserModelSettings
) -> ProviderBundle:
    return ProviderBundle(
        chat=OpenAICompatibleChatProvider(
            base_url=settings.chat_model_endpoint,
            api_key=settings.chat_model_api_key,
            model=model_settings.chat_model,
            temperature=model_settings.temperature,
        ),
        embedding=OpenAICompatibleEmbeddingProvider(
            base_url=settings.embedding_model_endpoint,
            api_key=settings.embedding_model_api_key,
            model=model_settings.embedding_model,
        ),
        rerank=FakeRerankProvider(),
    )


def build_fake_provider_bundle() -> ProviderBundle:
    return ProviderBundle(
        chat=FakeChatProvider(),
        embedding=FakeEmbeddingProvider(),
        rerank=FakeRerankProvider(),
    )
