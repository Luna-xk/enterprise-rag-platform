"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AdminShell } from "@/components/admin/admin-shell";
import { ChatPanel } from "@/components/chat/chat-panel";
import { useAuth } from "@/lib/auth-context";
import type { KnowledgeBase, MessageItem } from "@/lib/api/client";

export default function AdminRagTestPage() {
  const { accessToken, client, role } = useAuth();
  const router = useRouter();
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [kbId, setKbId] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role === "user") {
      router.replace("/");
      return;
    }
    client.listKnowledgeBases().then((items) => {
      setBases(items);
      if (items[0]) setKbId(items[0].id);
    });
  }, [accessToken, client, role, router]);

  async function startSession() {
    if (!kbId) return;
    setStarting(true);
    setError(null);
    try {
      const conversation = await client.createConversation(
        kbId,
        "管理端 RAG 问答测试",
      );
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
    setMessages(await client.listMessages(conversationId));
  }

  return (
    <AdminShell>
      <h1 className="text-3xl font-semibold">RAG 问答测试</h1>
      <p className="mt-2 text-slate-400">
        选知识库提问，走完整检索 → Prompt → 流式生成链路，并查看资料来源引用。
        若只想看检索命中分数，可去{" "}
        <Link className="text-indigo-300" href="/admin/retrieval-debug">
          检索调试台
        </Link>
        。
      </p>

      <div className="card mt-8 flex flex-wrap items-end gap-3">
        <label className="min-w-[16rem] flex-1 text-sm text-slate-300">
          知识库
          <select
            className="input mt-1"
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
        </label>
        <button
          className="button"
          disabled={starting || !kbId}
          type="button"
          onClick={() => void startSession()}
        >
          {starting
            ? "准备中..."
            : conversationId
              ? "重新开一轮会话"
              : "开始测试"}
        </button>
      </div>

      {error ? <p className="mt-4 text-sm text-rose-400">{error}</p> : null}

      {conversationId && accessToken ? (
        <div className="mt-8">
          <ChatPanel
            accessToken={accessToken}
            conversationId={conversationId}
            initialMessages={messages}
            onComplete={() => void refreshMessages()}
          />
        </div>
      ) : (
        <p className="mt-8 text-slate-400">
          选择已索引完成的知识库后开始测试。回答下方会展示命中的文档名与片段摘录。
        </p>
      )}
    </AdminShell>
  );
}
