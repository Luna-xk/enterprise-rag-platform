"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

import { AdminShell } from "@/components/admin/admin-shell";
import { useAuth } from "@/lib/auth-context";
import type { KnowledgeBase } from "@/lib/api/client";

export default function AdminHomePage() {
  const { accessToken, client, role } = useAuth();
  const router = useRouter();
  const [bases, setBases] = useState<KnowledgeBase[]>([]);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role === "user") {
      router.replace("/");
      return;
    }
    client.listKnowledgeBases().then(setBases).catch(() => undefined);
  }, [accessToken, client, role, router]);

  return (
    <AdminShell>
      <h1 className="text-3xl font-semibold">管理概览</h1>
      <p className="mt-2 text-slate-400">
        运营知识库流水线：上传 → 解析 → 切分 → 向量化 → 检索调试。
      </p>
      <div className="mt-8 grid gap-4 md:grid-cols-3">
        <div className="card">
          <p className="text-sm text-slate-400">知识库数量</p>
          <p className="mt-2 text-3xl font-semibold">{bases.length}</p>
        </div>
        <Link className="card hover:border-indigo-500" href="/admin/knowledge-bases">
          <p className="text-lg font-medium">知识库管理</p>
          <p className="mt-2 text-sm text-slate-400">配置切片参数与文档流水线</p>
        </Link>
        <Link className="card hover:border-indigo-500" href="/admin/retrieval-debug">
          <p className="text-lg font-medium">检索调试台</p>
          <p className="mt-2 text-sm text-slate-400">TopK / 阈值 / 命中片段</p>
        </Link>
      </div>
    </AdminShell>
  );
}
