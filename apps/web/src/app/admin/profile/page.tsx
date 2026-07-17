"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AdminShell } from "@/components/admin/admin-shell";
import { useAuth } from "@/lib/auth-context";
import type { UserRole } from "@/lib/api/client";

export default function AdminProfilePage() {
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
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role === "user") {
      router.replace("/profile");
      return;
    }
    client.me().then(setProfile).catch(() => undefined);
  }, [accessToken, client, role, router]);

  async function onChangePassword(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      await client.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setMessage("密码已更新，请使用新密码重新登录");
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
    <AdminShell>
      <h1 className="text-3xl font-semibold">个人中心</h1>
      <p className="mt-2 text-slate-400">查看账号信息并修改登录密码。</p>

      <div className="card mt-8 space-y-2 text-sm">
        <p>
          <span className="text-slate-400">邮箱：</span>
          {profile?.email || email}
        </p>
        <p>
          <span className="text-slate-400">角色：</span>
          {profile?.role || role}
        </p>
        <p>
          <span className="text-slate-400">状态：</span>
          {profile?.is_active === false ? "停用" : "激活"}
        </p>
      </div>

      <form className="card mt-6 max-w-md space-y-4" onSubmit={onChangePassword}>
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
        {message ? <p className="text-sm text-emerald-400">{message}</p> : null}
        {error ? <p className="text-sm text-rose-400">{error}</p> : null}
      </form>
    </AdminShell>
  );
}
