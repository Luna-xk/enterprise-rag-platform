"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ChatPanel } from "@/components/chat/chat-panel";
import { useAuth } from "@/lib/auth-context";
import type { Conversation, MessageItem } from "@/lib/api/client";

export default function KnowledgeBaseChatPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { accessToken, client } = useAuth();
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }

    async function bootstrap() {
      const created = await client.createConversation(params.id, "知识库问答");
      setConversation(created);
      setMessages(await client.listMessages(created.id));
    }

    bootstrap().catch(() => router.replace(`/knowledge-bases/${params.id}`));
  }, [accessToken, client, params.id, router]);

  async function refreshMessages(conversationId: string) {
    setMessages(await client.listMessages(conversationId));
  }

  if (!conversation || !accessToken) {
    return <main className="px-6 py-10">正在初始化会话...</main>;
  }

  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      <div className="mb-6">
        <Link
          className="text-sm text-indigo-300"
          href={`/knowledge-bases/${params.id}`}
        >
          ← 返回知识库
        </Link>
        <h1 className="mt-2 text-3xl font-semibold">流式问答</h1>
      </div>
      <ChatPanel
        accessToken={accessToken}
        conversationId={conversation.id}
        initialMessages={messages}
        onComplete={() => refreshMessages(conversation.id)}
      />
    </main>
  );
}
