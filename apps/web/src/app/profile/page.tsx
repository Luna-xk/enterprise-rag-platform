"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { SupportChatbot } from "@/components/chat/support-chatbot";
import { useAuth } from "@/lib/auth-context";
import type { UserRole } from "@/lib/api/client";

export default function UserProfilePage() {
  const { accessToken, client, email, role, clearSession } = useAuth();
  const router = useRouter();
  const [profile, setProfile] = useState<{
    id: string;
    email: string;
    role: UserRole;
    is_active: boolean;
  } | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role === "admin") {
      router.replace("/admin/profile");
      return;
    }
    client.me().then(setProfile).catch(() => undefined);
  }, [accessToken, client, role, router]);

  async function onChangePassword(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await client.changePassword(currentPassword, newPassword);
      clearSession();
      router.push("/login");
    } catch (saveError) {
      setError(
        saveError instanceof Error ? saveError.message : "修改密码失败",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="mx-auto min-h-screen max-w-2xl px-6 py-10">
      <div className="mb-6 flex items-center justify-between">
        <Link className="text-sm text-indigo-300" href="/">
          ← 返回首页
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
      <h1 className="text-3xl font-semibold">个人中心</h1>
      <div className="card mt-8 space-y-2 text-sm">
        <p>
          <span className="text-slate-400">邮箱：</span>
          {profile?.email || email}
        </p>
        <p>
          <span className="text-slate-400">角色：</span>
          {profile?.role || role || "user"}
        </p>
      </div>
      <form className="card mt-6 space-y-4" onSubmit={onChangePassword}>
        <h2 className="text-lg font-medium">修改密码</h2>
        <input
          className="input"
          type="password"
          placeholder="当前密码"
          value={currentPassword}
          onChange={(event) => setCurrentPassword(event.target.value)}
          required
        />
        <input
          className="input"
          type="password"
          placeholder="新密码（至少 8 位）"
          value={newPassword}
          onChange={(event) => setNewPassword(event.target.value)}
          minLength={8}
          required
        />
        <button className="button" disabled={saving} type="submit">
          {saving ? "提交中..." : "更新密码"}
        </button>
        {error ? <p className="text-sm text-rose-400">{error}</p> : null}
      </form>
      <SupportChatbot />
    </main>
  );
}
