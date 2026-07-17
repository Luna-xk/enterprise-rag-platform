"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AdminShell } from "@/components/admin/admin-shell";
import { useAuth } from "@/lib/auth-context";
import type { DocumentDetail, SegmentItem } from "@/lib/api/client";

export default function AdminDocumentDetailPage() {
  const params = useParams<{ id: string; docId: string }>();
  const router = useRouter();
  const { accessToken, client, role } = useAuth();
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [segments, setSegments] = useState<SegmentItem[]>([]);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role === "user") {
      router.replace("/");
      return;
    }
    Promise.all([
      client.getDocumentDetail(params.docId),
      client.listSegments(params.docId),
    ])
      .then(([doc, segs]) => {
        setDetail(doc);
        setSegments(segs);
      })
      .catch(() => router.replace(`/admin/knowledge-bases/${params.id}`));
  }, [accessToken, client, params.docId, params.id, role, router]);

  if (!detail) {
    return (
      <AdminShell>
        <p>加载中...</p>
      </AdminShell>
    );
  }

  return (
    <AdminShell>
      <Link
        className="text-sm text-indigo-300"
        href={`/admin/knowledge-bases/${params.id}`}
      >
        ← 返回文档流水线
      </Link>
      <h1 className="mt-3 text-3xl font-semibold">{detail.original_name}</h1>
      <p className="mt-2 text-slate-400">
        状态 {detail.status} · 阶段 {detail.stage} · 片段{" "}
        {detail.segment_count}
      </p>

      <section className="card mt-8">
        <h2 className="text-xl font-semibold">解析文本预览</h2>
        <pre className="mt-4 max-h-80 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-950/80 p-4 text-sm text-slate-300">
          {detail.parsed_text || "暂无解析文本（可点击重跑解析）"}
        </pre>
      </section>

      <section className="mt-8">
        <h2 className="text-xl font-semibold">片段列表</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[40rem] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-700 text-slate-400">
                <th className="px-3 py-2">页/章节</th>
                <th className="px-3 py-2">内容预览</th>
                <th className="px-3 py-2">向量</th>
              </tr>
            </thead>
            <tbody>
              {segments.map((segment) => (
                <tr
                  key={segment.id}
                  className="border-b border-slate-800 align-top"
                >
                  <td className="px-3 py-3 text-slate-400">
                    {segment.page_number != null
                      ? `p.${segment.page_number}`
                      : "—"}
                    {segment.section_title
                      ? ` · ${segment.section_title}`
                      : ""}
                  </td>
                  <td className="px-3 py-3">
                    {segment.content.slice(0, 180)}
                    {segment.content.length > 180 ? "…" : ""}
                  </td>
                  <td className="px-3 py-3">
                    {segment.has_embedding ? "已向量化" : "未向量化"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {segments.length === 0 ? (
            <p className="mt-4 text-slate-400">暂无片段</p>
          ) : null}
        </div>
      </section>
    </AdminShell>
  );
}
