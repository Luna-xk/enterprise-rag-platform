"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AdminShell } from "@/components/admin/admin-shell";
import { useAuth } from "@/lib/auth-context";
import type { KnowledgeBase } from "@/lib/api/client";

export default function AdminKnowledgeBasesPage() {
  const { accessToken, client, role } = useAuth();
  const router = useRouter();
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [chunkSize, setChunkSize] = useState(800);
  const [overlap, setOverlap] = useState(120);
  const [isPublic, setIsPublic] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    const items = await client.listKnowledgeBases();
    setBases(items);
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
    load().catch(() => undefined);
  }, [accessToken, client, role, router]);

  async function onCreate(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await client.createKnowledgeBase({
        name,
        category: category || undefined,
        chunk_size: chunkSize,
        overlap,
        is_public: isPublic,
      });
      setName("");
      setCategory("");
      setIsPublic(false);
      await load();
    } catch (createError) {
      setError(
        createError instanceof Error ? createError.message : "创建失败",
      );
    }
  }

  return (
    <AdminShell>
      <h1 className="text-3xl font-semibold">知识库</h1>
      <p className="mt-2 text-slate-400">
        配置切片参数与公开演示库，供管理端运营与用户端客服检索。
      </p>

      <form className="card mt-8 grid gap-3 md:grid-cols-2" onSubmit={onCreate}>
        <input
          className="input"
          placeholder="知识库名称"
          value={name}
          onChange={(event) => setName(event.target.value)}
          required
        />
        <input
          className="input"
          placeholder="分类（可选）"
          value={category}
          onChange={(event) => setCategory(event.target.value)}
        />
        <label className="text-sm text-slate-300">
          chunk_size
          <input
            className="input mt-1"
            type="number"
            min={100}
            value={chunkSize}
            onChange={(event) => setChunkSize(Number(event.target.value))}
          />
        </label>
        <label className="text-sm text-slate-300">
          overlap
          <input
            className="input mt-1"
            type="number"
            min={0}
            value={overlap}
            onChange={(event) => setOverlap(Number(event.target.value))}
          />
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-300">
          <input
            type="checkbox"
            checked={isPublic}
            onChange={(event) => setIsPublic(event.target.checked)}
          />
          设为公开演示库（登录用户可检索）
        </label>
        <div className="flex items-end">
          <button className="button" type="submit">
            创建知识库
          </button>
        </div>
        {error ? (
          <p className="text-sm text-rose-400 md:col-span-2">{error}</p>
        ) : null}
      </form>

      <div className="mt-8 space-y-3">
        {bases.map((base) => (
          <Link
            key={base.id}
            className="card block hover:border-indigo-500"
            href={`/admin/knowledge-bases/${base.id}`}
          >
            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="text-lg font-medium">{base.name}</p>
                <p className="mt-1 text-sm text-slate-400">
                  {base.category || "未分类"} · chunk {base.chunk_size}/
                  {base.overlap}
                  {base.is_public ? " · 公开" : ""}
                </p>
              </div>
              <span className="text-sm text-indigo-300">管理 →</span>
            </div>
          </Link>
        ))}
      </div>
    </AdminShell>
  );
}
