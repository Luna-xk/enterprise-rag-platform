"use client";

import { useEffect, useState } from "react";

import { ChatPanel } from "@/components/chat/chat-panel";
import { useAuth } from "@/lib/auth-context";
import type { KnowledgeBase, MessageItem } from "@/lib/api/client";

export function SupportChatbot() {
  const { accessToken, client } = useAuth();
  const [open, setOpen] = useState(false);
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [kbId, setKbId] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    if (!accessToken || !open) return;
    client
      .listKnowledgeBases(true)
      .then((items) => {
        setBases(items);
        if (!kbId && items[0]) setKbId(items[0].id);
      })
      .catch(() => undefined);
  }, [accessToken, client, open]);

  async function startChat() {
    if (!kbId || !accessToken) return;
    setStarting(true);
    setError(null);
    try {
      const conversation = await client.createConversation(kbId, "客服咨询");
      setConversationId(conversation.id);
      setMessages([]);
    } catch (startError) {
      setError(
        startError instanceof Error ? startError.message : "无法开始会话",
      );
    } finally {
      setStarting(false);
    }
  }

  async function refreshMessages() {
    if (!conversationId) return;
    const items = await client.listMessages(conversationId);
    setMessages(items);
  }

  if (!accessToken) return null;

  return (
    <>
      <button
        className="fixed bottom-6 right-6 z-40 rounded-full bg-indigo-500 px-5 py-3 text-sm font-medium shadow-lg hover:bg-indigo-400"
        type="button"
        onClick={() => setOpen((value) => !value)}
      >
        {open ? "关闭客服" : "AI 客服"}
      </button>

      {open ? (
        <div className="fixed bottom-24 right-6 z-40 w-[min(28rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-slate-700 bg-slate-950 shadow-2xl">
          <div className="border-b border-slate-800 px-4 py-3">
            <p className="font-medium">AI 客服</p>
            <p className="text-xs text-slate-400">
              可选公开演示库或你自己的知识库
            </p>
          </div>
          <div className="space-y-3 p-4">
            <select
              className="input"
              value={kbId}
              onChange={(event) => {
                setKbId(event.target.value);
                setConversationId(null);
                setMessages([]);
              }}
            >
              {bases.map((base) => (
                <option key={base.id} value={base.id}>
                  {base.name}
                  {base.is_public ? "（公开）" : ""}
                </option>
              ))}
            </select>
            {!conversationId ? (
              <button
                className="button w-full"
                disabled={starting || !kbId}
                type="button"
                onClick={() => void startChat()}
              >
                {starting ? "准备中..." : "开始对话"}
              </button>
            ) : (
              <div className="max-h-[28rem] overflow-y-auto">
                <ChatPanel
                  accessToken={accessToken}
                  conversationId={conversationId}
                  initialMessages={messages}
                  onComplete={() => void refreshMessages()}
                />
              </div>
            )}
            {error ? <p className="text-sm text-rose-400">{error}</p> : null}
          </div>
        </div>
      ) : null}
    </>
  );
}
