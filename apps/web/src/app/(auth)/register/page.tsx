"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/lib/auth-context";

export default function RegisterPage() {
  const router = useRouter();
  const { client, setSession } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const result = await client.register(email, password);
      setSession(
        result.access_token,
        result.user.email,
        result.user.role,
      );
      router.push(result.user.role === "admin" ? "/admin" : "/");
    } catch (submitError) {
      setError(
        submitError instanceof Error ? submitError.message : "注册失败",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md items-center px-6">
      <form className="card w-full space-y-4" onSubmit={onSubmit}>
        <h1 className="text-2xl font-semibold">注册</h1>
        <input
          className="input"
          placeholder="邮箱"
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
        />
        <input
          className="input"
          placeholder="密码（至少 8 位）"
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
        />
        {error ? <p className="text-sm text-rose-400">{error}</p> : null}
        <button className="button w-full" disabled={loading} type="submit">
          {loading ? "注册中..." : "创建账号"}
        </button>
        <p className="text-sm text-slate-400">
          已有账号？{" "}
          <Link className="text-indigo-300" href="/login">
            去登录
          </Link>
        </p>
      </form>
    </main>
  );
}
