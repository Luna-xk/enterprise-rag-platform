"use client";

import { useEffect, useMemo, useState } from "react";

import { API_BASE } from "@/lib/api/client";
import type { Citation, MessageItem } from "@/lib/api/client";
import { streamChatMessage } from "@/lib/api/sse";

type ChatPanelProps = {
  accessToken: string;
  conversationId: string;
  initialMessages: MessageItem[];
  onComplete: () => void;
};

export function ChatPanel({
  accessToken,
  conversationId,
  initialMessages,
  onComplete,
}: ChatPanelProps) {
  const [messages, setMessages] = useState(initialMessages);
  const [input, setInput] = useState("");
  const [streamingText, setStreamingText] = useState("");
  const [citations, setCitations] = useState<Citation[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setMessages(initialMessages);
  }, [initialMessages]);

  const displayMessages = useMemo(() => messages, [messages]);

  async function sendMessage() {
    if (!input.trim() || loading) {
      return;
    }
    const question = input.trim();
    setInput("");
    setLoading(true);
    setStreamingText("");
    setCitations([]);
    setError(null);
    setMessages((current) => [
      ...current,
      {
        id: crypto.randomUUID(),
        role: "user",
        content: question,
        citations: [],
        created_at: new Date().toISOString(),
      },
    ]);

    let answer = "";
    try {
      await streamChatMessage(
        API_BASE,
        conversationId,
        question,
        accessToken,
        {
          onToken: (text) => {
            answer += text;
            setStreamingText(answer);
          },
          onCitations: (items) => {
            setCitations(
              items.map((item) => ({
                document_name: String(item.document_name),
                locator: String(item.locator),
                quoted_text: String(item.quoted_text),
                chunk_id: item.chunk_id ? String(item.chunk_id) : null,
              })),
            );
          },
          onError: (code, message) => {
            setError(`${message} (${code})`);
          },
          onDone: () => {
            onComplete();
          },
        },
      );
    } catch (streamError) {
      setError(
        streamError instanceof Error ? streamError.message : "流式问答失败",
      );
    } finally {
      setLoading(false);
      setStreamingText("");
    }
  }

  return (
    <div className="card flex min-h-[32rem] flex-col">
      <div className="flex-1 space-y-4 overflow-y-auto">
        {displayMessages.map((message) => (
          <div
            key={message.id}
            className={`rounded-lg px-4 py-3 ${
              message.role === "user"
                ? "bg-indigo-500/20"
                : "bg-slate-800/80"
            }`}
          >
            <p className="whitespace-pre-wrap">{message.content}</p>
            {message.citations.length > 0 ? (
              <div className="mt-3 space-y-2">
                {message.citations.map((citation, index) => (
                  <button
                    key={`${message.id}-${index}`}
                    className="block w-full rounded border border-slate-700 px-3 py-2 text-left text-sm hover:border-indigo-400"
                    type="button"
                  >
                    {citation.document_name} · {citation.locator}
                    <span className="mt-1 block text-slate-400">
                      {citation.quoted_text}
                    </span>
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        ))}
        {streamingText ? (
          <div className="rounded-lg bg-slate-800/80 px-4 py-3">
            <p className="whitespace-pre-wrap">{streamingText}</p>
          </div>
        ) : null}
        {citations.length > 0 ? (
          <div className="space-y-2">
            {citations.map((citation, index) => (
              <button
                key={`live-${index}`}
                className="block w-full rounded border border-indigo-500/40 px-3 py-2 text-left text-sm"
                type="button"
              >
                {citation.document_name} · {citation.locator}
                <span className="mt-1 block text-slate-400">
                  {citation.quoted_text}
                </span>
              </button>
            ))}
          </div>
        ) : null}
        {error ? <p className="text-sm text-rose-400">{error}</p> : null}
      </div>

      <div className="mt-4 flex gap-3">
        <input
          className="input"
          placeholder="输入你的问题"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              void sendMessage();
            }
          }}
        />
        <button
          className="button"
          disabled={loading}
          onClick={() => void sendMessage()}
          type="button"
        >
          {loading ? "生成中..." : "发送"}
        </button>
      </div>
    </div>
  );
}
