"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AdminShell } from "@/components/admin/admin-shell";
import { UploadPanel } from "@/components/documents/upload-panel";
import { useAuth } from "@/lib/auth-context";
import type { DocumentDetail, DocumentItem, KnowledgeBase } from "@/lib/api/client";

const STAGES = [
  { key: "parse", label: "解析" },
  { key: "chunk", label: "切分" },
  { key: "embed", label: "向量化" },
] as const;

function stageIndex(stage: string, status: string): number {
  if (status === "ready" || stage === "embed" || stage === "done") return 3;
  if (stage === "chunk" || stage === "chunking") return 2;
  if (stage === "parse" || stage === "parsing" || stage === "running") return 1;
  return 0;
}

export default function AdminKnowledgeBaseDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { accessToken, client, role } = useAuth();
  const [knowledgeBase, setKnowledgeBase] = useState<KnowledgeBase | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [details, setDetails] = useState<Record<string, DocumentDetail>>({});
  const [busyId, setBusyId] = useState<string | null>(null);

  async function load() {
    const [kb, docs] = await Promise.all([
      client.request<KnowledgeBase>(`/api/knowledge-bases/${params.id}`),
      client.listDocuments(params.id),
    ]);
    setKnowledgeBase(kb);
    setDocuments(docs);
    const detailEntries = await Promise.all(
      docs.map(async (doc) => {
        try {
          const detail = await client.getDocumentDetail(doc.id);
          return [doc.id, detail] as const;
        } catch {
          return null;
        }
      }),
    );
    const next: Record<string, DocumentDetail> = {};
    for (const entry of detailEntries) {
      if (entry) next[entry[0]] = entry[1];
    }
    setDetails(next);
  }

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role === "user") {
      router.replace("/");
      return;
    }
    load().catch(() => router.replace("/admin/knowledge-bases"));
  }, [accessToken, client, params.id, role, router]);

  useEffect(() => {
    const pending = documents.some(
      (item) => item.status === "queued" || item.status === "running",
    );
    if (!accessToken || !pending) return;
    const timer = window.setInterval(() => {
      load().catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [accessToken, documents, params.id]);

  async function runStage(
    documentId: string,
    action: "reparse" | "rechunk" | "reembed",
  ) {
    setBusyId(documentId);
    try {
      if (action === "reparse") await client.reparseDocument(documentId);
      if (action === "rechunk") await client.rechunkDocument(documentId);
      if (action === "reembed") await client.reembedDocument(documentId);
      await load();
    } finally {
      setBusyId(null);
    }
  }

  if (!knowledgeBase) {
    return (
      <AdminShell>
        <p>加载中...</p>
      </AdminShell>
    );
  }

  return (
    <AdminShell>
      <Link className="text-sm text-indigo-300" href="/admin/knowledge-bases">
        ← 返回知识库列表
      </Link>
      <div className="mt-3 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold">{knowledgeBase.name}</h1>
          <p className="mt-2 text-slate-400">
            {knowledgeBase.category || "未分类"} · chunk{" "}
            {knowledgeBase.chunk_size}/{knowledgeBase.overlap}
            {knowledgeBase.is_public ? " · 公开演示库" : ""}
          </p>
        </div>
      </div>

      <div className="mt-8">
        <UploadPanel
          client={client}
          documents={documents}
          knowledgeBaseId={params.id}
          onDocumentsChange={setDocuments}
        />
      </div>

      <div className="mt-8 space-y-4">
        <h2 className="text-xl font-semibold">文档流水线</h2>
        {documents.map((doc) => {
          const detail = details[doc.id];
          const current = stageIndex(detail?.stage || "", doc.status);
          return (
            <div key={doc.id} className="card space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <Link
                    className="text-lg font-medium text-indigo-200 hover:underline"
                    href={`/admin/knowledge-bases/${params.id}/documents/${doc.id}`}
                  >
                    {doc.original_name}
                  </Link>
                  <p className="mt-1 text-sm text-slate-400">
                    状态 {doc.status}
                    {detail
                      ? ` · 片段 ${detail.segment_count} · 进度 ${detail.progress}%`
                      : ""}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    className="button bg-slate-700 hover:bg-slate-600"
                    disabled={busyId === doc.id}
                    type="button"
                    onClick={() => void runStage(doc.id, "reparse")}
                  >
                    重跑解析
                  </button>
                  <button
                    className="button bg-slate-700 hover:bg-slate-600"
                    disabled={busyId === doc.id}
                    type="button"
                    onClick={() => void runStage(doc.id, "rechunk")}
                  >
                    重跑切分
                  </button>
                  <button
                    className="button bg-slate-700 hover:bg-slate-600"
                    disabled={busyId === doc.id}
                    type="button"
                    onClick={() => void runStage(doc.id, "reembed")}
                  >
                    重跑向量化
                  </button>
                </div>
              </div>
              <ol className="flex flex-wrap gap-3">
                {STAGES.map((stage, index) => {
                  const done = current > index;
                  const active = current === index && doc.status === "running";
                  return (
                    <li
                      key={stage.key}
                      className={`rounded-lg border px-3 py-2 text-sm ${
                        done
                          ? "border-emerald-500/50 text-emerald-300"
                          : active
                            ? "border-indigo-400 text-indigo-200"
                            : "border-slate-700 text-slate-500"
                      }`}
                    >
                      {index + 1}. {stage.label}
                    </li>
                  );
                })}
              </ol>
              {doc.error_message ? (
                <p className="text-sm text-rose-400">{doc.error_message}</p>
              ) : null}
            </div>
          );
        })}
      </div>
    </AdminShell>
  );
}
