"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/lib/auth-context";

export function AdminShell({ children }: { children: React.ReactNode }) {
  const { email, clearSession, role, accessToken } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role === "user") {
      router.replace("/");
    }
  }, [accessToken, role, router]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-800 bg-slate-950/80">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-6">
            <Link className="text-lg font-semibold" href="/admin">
              Admin
            </Link>
            <nav className="flex gap-4 text-sm text-slate-300">
              <Link href="/admin/knowledge-bases">知识库</Link>
              <Link href="/admin/retrieval-debug">检索调试</Link>
              <Link href="/admin/rag-test">问答测试</Link>
              <Link href="/admin/settings">模型设置</Link>
              <Link href="/admin/users">用户</Link>
              <Link href="/admin/profile">个人中心</Link>
            </nav>
          </div>
          <div className="flex items-center gap-3 text-sm">
            <Link className="text-slate-400 hover:text-indigo-300" href="/">
              用户端
            </Link>
            <Link className="text-slate-400 hover:text-indigo-300" href="/admin/profile">
              {email}
            </Link>
            <button
              className="button bg-slate-700 hover:bg-slate-600"
              type="button"
              onClick={() => {
                clearSession();
                router.push("/login");
              }}
            >
              退出
            </button>
          </div>
        </div>
      </header>
      <div className="mx-auto max-w-6xl px-6 py-8">{children}</div>
    </div>
  );
}
