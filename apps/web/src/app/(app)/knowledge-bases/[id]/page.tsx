"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { UploadPanel } from "@/components/documents/upload-panel";
import { useAuth } from "@/lib/auth-context";
import type { DocumentItem, KnowledgeBase } from "@/lib/api/client";

export default function KnowledgeBaseDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { accessToken, client } = useAuth();
  const [knowledgeBase, setKnowledgeBase] = useState<KnowledgeBase | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }

    async function load() {
      const [kb, docs] = await Promise.all([
        client.request<KnowledgeBase>(`/api/knowledge-bases/${params.id}`),
        client.listDocuments(params.id),
      ]);
      setKnowledgeBase(kb);
      setDocuments(docs);
    }

    load().catch(() => router.replace("/knowledge-bases"));
  }, [accessToken, client, params.id, router]);

  useEffect(() => {
    if (!accessToken || documents.every((item) => item.status !== "queued" && item.status !== "running")) {
      return;
    }
    const timer = window.setInterval(async () => {
      const docs = await client.listDocuments(params.id);
      setDocuments(docs);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [accessToken, client, documents, params.id]);

  if (!knowledgeBase) {
    return <main className="px-6 py-10">加载中...</main>;
  }

  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <Link className="text-sm text-indigo-300" href="/knowledge-bases">
            ← 返回列表
          </Link>
          <h1 className="mt-2 text-3xl font-semibold">{knowledgeBase.name}</h1>
        </div>
        <Link
          className="button"
          href={`/knowledge-bases/${params.id}/chat`}
        >
          进入问答
        </Link>
      </div>

      <UploadPanel
        client={client}
        documents={documents}
        knowledgeBaseId={params.id}
        onDocumentsChange={setDocuments}
      />
    </main>
  );
}
