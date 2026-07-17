import Link from "next/link";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center gap-6 px-6">
      <div className="card">
        <h1 className="text-3xl font-semibold">Enterprise RAG Platform</h1>
        <p className="mt-3 text-slate-300">
          面向作品集展示的私有知识库：文档摄取、混合检索、SSE 流式问答与引用溯源。
        </p>
        <div className="mt-6 flex gap-3">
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
      </div>
    </main>
  );
}
