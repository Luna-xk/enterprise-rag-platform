"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { SupportChatbot } from "@/components/chat/support-chatbot";
import { useAuth } from "@/lib/auth-context";

export default function HomePage() {
  const { accessToken, email, role, clearSession, client, setSession } =
    useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!accessToken || role) return;
    client
      .me()
      .then((user) => {
        setSession(accessToken, user.email, user.role);
        if (user.role === "admin") {
          router.replace("/admin");
        }
      })
      .catch(() => undefined);
  }, [accessToken, client, role, router, setSession]);

  useEffect(() => {
    if (role === "admin") {
      router.replace("/admin");
    }
  }, [role, router]);

  return (
    <main className="relative min-h-screen overflow-hidden bg-slate-950">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,_rgba(99,102,241,0.25),_transparent_55%)]" />
      <div className="relative mx-auto flex min-h-screen max-w-4xl flex-col justify-center gap-8 px-6 py-16">
        <div className="flex items-center justify-between gap-4">
          <p className="text-sm tracking-wide text-indigo-300">
            Enterprise RAG Platform
          </p>
          {accessToken ? (
            <div className="flex items-center gap-3 text-sm">
              <Link className="text-slate-400 hover:text-indigo-300" href="/profile">
                {email}
              </Link>
              {role === "admin" ? (
                <Link className="text-indigo-300" href="/admin">
                  管理端
                </Link>
              ) : null}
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
          ) : (
            <div className="flex gap-3">
              <Link className="button" href="/login">
                登录
              </Link>
              <Link
                className="button bg-slate-700 hover:bg-slate-600"
                href="/register"
              >
                注册
              </Link>
            </div>
          )}
        </div>

        <section>
          <h1 className="text-4xl font-semibold leading-tight md:text-5xl">
            私有知识库上的
            <span className="text-indigo-300"> 可信问答</span>
          </h1>
          <p className="mt-4 max-w-2xl text-lg text-slate-300">
            文档摄取、混合检索、SSE 流式回答与引用溯源。管理端运营流水线，用户端一键咨询。
          </p>
          {!accessToken ? (
            <div className="mt-8 flex gap-3">
              <Link className="button" href="/register">
                开始体验
              </Link>
              <Link
                className="button bg-slate-700 hover:bg-slate-600"
                href="/login"
              >
                已有账号
              </Link>
            </div>
          ) : (
            <p className="mt-8 text-slate-400">
              点击右下角「AI 客服」选择知识库提问，回答会附带引用片段。
            </p>
          )}
        </section>

        <section className="grid gap-4 md:grid-cols-3">
          {[
            {
              title: "混合检索",
              desc: "全文 + 向量 + RRF，支持相似度阈值过滤",
            },
            {
              title: "可观测流水线",
              desc: "解析 / 切分 / 向量化分步查看与重跑",
            },
            {
              title: "双角色体验",
              desc: "Admin 运营后台，User 客服弹窗问答",
            },
          ].map((item) => (
            <div key={item.title} className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
              <p className="font-medium">{item.title}</p>
              <p className="mt-2 text-sm text-slate-400">{item.desc}</p>
            </div>
          ))}
        </section>
      </div>
      <SupportChatbot />
    </main>
  );
}
