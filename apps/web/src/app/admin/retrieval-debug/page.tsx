"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AdminShell } from "@/components/admin/admin-shell";
import { useAuth } from "@/lib/auth-context";
import type { KnowledgeBase, RetrievalHit } from "@/lib/api/client";

export default function RetrievalDebugPage() {
  const { accessToken, client, role } = useAuth();
  const router = useRouter();
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [kbId, setKbId] = useState("");
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(5);
  const [threshold, setThreshold] = useState(0.2);
  const [hits, setHits] = useState<RetrievalHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  async function onSearch(event: React.FormEvent) {
    event.preventDefault();
    if (!kbId || !query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const result = await client.retrievalDebug({
        knowledge_base_id: kbId,
        query: query.trim(),
        final_top_k: topK,
        similarity_threshold: threshold,
      });
      setHits(result.hits);
    } catch (searchError) {
      setError(
        searchError instanceof Error ? searchError.message : "检索失败",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <AdminShell>
      <h1 className="text-3xl font-semibold">检索调试台</h1>
      <p className="mt-2 text-slate-400">
        调整 TopK 与相似度阈值，查看混合检索命中片段与分数。
      </p>

      <form className="card mt-8 space-y-4" onSubmit={onSearch}>
        <select
          className="input"
          value={kbId}
          onChange={(event) => setKbId(event.target.value)}
        >
          {bases.map((base) => (
            <option key={base.id} value={base.id}>
              {base.name}
              {base.is_public ? "（公开）" : ""}
            </option>
          ))}
        </select>
        <input
          className="input"
          placeholder="输入检索问题"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          required
        />
        <div className="grid gap-4 md:grid-cols-2">
          <label className="text-sm text-slate-300">
            TopK：{topK}
            <input
              className="mt-2 w-full"
              type="range"
              min={1}
              max={20}
              value={topK}
              onChange={(event) => setTopK(Number(event.target.value))}
            />
          </label>
          <label className="text-sm text-slate-300">
            相似度阈值：{threshold.toFixed(2)}
            <input
              className="mt-2 w-full"
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={threshold}
              onChange={(event) => setThreshold(Number(event.target.value))}
            />
          </label>
        </div>
        <button className="button" disabled={loading} type="submit">
          {loading ? "检索中..." : "执行检索"}
        </button>
        {error ? <p className="text-sm text-rose-400">{error}</p> : null}
      </form>

      <div className="mt-8 space-y-3">
        {hits.map((hit) => (
          <div key={hit.chunk_id} className="card">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-medium">
                {hit.document_name} · {hit.locator}
              </p>
              <div className="flex items-center gap-3 text-sm">
                <span className="rounded border border-slate-700 px-2 py-0.5 text-slate-300">
                  {hit.source}
                </span>
                <span className="text-indigo-300">
                  score {(hit.score * 100).toFixed(1)}%
                </span>
              </div>
            </div>
            <div className="mt-3 h-2 overflow-hidden rounded bg-slate-800">
              <div
                className="h-full bg-indigo-500"
                style={{ width: `${Math.min(100, hit.score * 100)}%` }}
              />
            </div>
            <p className="mt-3 text-sm text-slate-300">{hit.content_preview}</p>
          </div>
        ))}
        {!loading && hits.length === 0 ? (
          <p className="text-slate-400">暂无命中，可降低阈值或换查询重试。</p>
        ) : null}
      </div>
    </AdminShell>
  );
}
