export type SseEvent = {
  event: string;
  data: Record<string, unknown>;
};

export async function* readSseStream(
  response: Response,
): AsyncGenerator<SseEvent> {
  const reader = response.body?.getReader();
  if (!reader) {
    throw new Error("响应不支持流式读取");
  }

  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";

    for (const block of blocks) {
      if (!block.trim()) {
        continue;
      }
      let event = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) {
          event = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          data = line.slice(5).trim();
        }
      }
      yield { event, data: JSON.parse(data) as Record<string, unknown> };
    }
  }
}

export type ChatStreamHandlers = {
  onMeta?: (messageId: string) => void;
  onToken?: (text: string) => void;
  onCitations?: (items: Array<Record<string, unknown>>) => void;
  onError?: (code: string, message: string) => void;
  onDone?: () => void;
};

export async function streamChatMessage(
  apiBase: string,
  conversationId: string,
  content: string,
  accessToken: string,
  handlers: ChatStreamHandlers,
) {
  const response = await fetch(
    `${apiBase}/api/conversations/${conversationId}/messages`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        "Content-Type": "application/json",
      },
      credentials: "include",
      body: JSON.stringify({ content }),
    },
  );

  if (!response.ok) {
    throw new Error(`聊天请求失败 (${response.status})`);
  }

  for await (const event of readSseStream(response)) {
    if (event.event === "meta") {
      handlers.onMeta?.(String(event.data.message_id));
    } else if (event.event === "token") {
      handlers.onToken?.(String(event.data.text));
    } else if (event.event === "citations") {
      handlers.onCitations?.(
        (event.data.items as Array<Record<string, unknown>>) ?? [],
      );
    } else if (event.event === "error") {
      handlers.onError?.(
        String(event.data.code ?? "unknown"),
        String(event.data.message ?? "未知错误"),
      );
    } else if (event.event === "done") {
      handlers.onDone?.();
    }
  }
}
