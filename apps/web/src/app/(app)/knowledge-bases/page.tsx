"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/lib/auth-context";
import type { KnowledgeBase } from "@/lib/api/client";

export default function KnowledgeBasesPage() {
  const router = useRouter();
  const { accessToken, client, email, clearSession } = useAuth();
  const [items, setItems] = useState<KnowledgeBase[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    client
      .listKnowledgeBases()
      .then(setItems)
      .catch((loadError) =>
        setError(loadError instanceof Error ? loadError.message : "加载失败"),
      );
  }, [accessToken, client, router]);

  async function createKnowledgeBase() {
    if (!name.trim()) {
      return;
    }
    const created = await client.createKnowledgeBase({ name: name.trim() });
    setItems((current) => [...current, created]);
    setName("");
  }

  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-semibold">知识库</h1>
          <p className="text-slate-400">{email}</p>
        </div>
        <div className="flex gap-3">
          <Link className="button bg-slate-700 hover:bg-slate-600" href="/settings">
            模型设置
          </Link>
          <button
            className="button bg-slate-700 hover:bg-slate-600"
            onClick={() => {
              clearSession();
              router.push("/login");
            }}
            type="button"
          >
            退出
          </button>
        </div>
      </div>

      <div className="card mb-6 flex gap-3">
        <input
          className="input"
          placeholder="新建知识库名称"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <button className="button" onClick={createKnowledgeBase} type="button">
          创建
        </button>
      </div>

      {error ? <p className="mb-4 text-rose-400">{error}</p> : null}

      <div className="grid gap-4 md:grid-cols-2">
        {items.map((item) => (
          <Link
            key={item.id}
            className="card transition hover:border-indigo-500"
            href={`/knowledge-bases/${item.id}`}
          >
            <h2 className="text-xl font-medium">{item.name}</h2>
            <p className="mt-2 text-sm text-slate-400">
              {item.description || "暂无描述"}
            </p>
          </Link>
        ))}
      </div>
    </main>
  );
}
