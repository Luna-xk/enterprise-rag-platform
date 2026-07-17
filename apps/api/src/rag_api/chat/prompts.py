from rag_api.providers.protocols import ChatMessage

SYSTEM_PROMPT = (
    "你是一个严谨的企业知识库助手。请仅依据提供的上下文回答问题。"
    "如果上下文证据不足，请明确说明无法从知识库中找到足够依据，不得编造事实或伪造引用。"
)

NO_CONTEXT_REPLY = (
    "我在当前知识库中没有找到与问题相关的资料，因此无法给出有依据的回答。"
)


def build_chat_messages(
    *,
    context_text: str,
    question: str,
    history: list[ChatMessage],
) -> list[ChatMessage]:
    context_block = context_text or "（无可用上下文）"
    user_prompt = (
        f"上下文：\n{context_block}\n\n"
        f"问题：{question}\n\n"
        "请基于上下文作答；若证据不足请明确说明。"
    )
    return [
        ChatMessage(role="system", content=SYSTEM_PROMPT),
        *history,
        ChatMessage(role="user", content=user_prompt),
    ]


def rewrite_retrieval_query(question: str, history: list[ChatMessage]) -> str:
    if not history:
        return question
    previous_user_messages = [
        message.content for message in history if message.role == "user"
    ]
    if not previous_user_messages:
        return question
    return f"{previous_user_messages[-1]}\n{question}"
