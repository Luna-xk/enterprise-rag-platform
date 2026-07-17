"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AdminShell } from "@/components/admin/admin-shell";
import { useAuth } from "@/lib/auth-context";

type AdminUser = {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
};

export default function AdminUsersPage() {
  const { accessToken, client, role } = useAuth();
  const router = useRouter();
  const [users, setUsers] = useState<AdminUser[]>([]);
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
    client
      .listAdminUsers()
      .then(setUsers)
      .catch((loadError: unknown) => {
        setError(
          loadError instanceof Error ? loadError.message : "加载用户失败",
        );
      });
  }, [accessToken, client, role, router]);

  return (
    <AdminShell>
      <h1 className="text-3xl font-semibold">用户列表</h1>
      <p className="mt-2 text-slate-400">只读查看系统用户（邮箱、角色、激活状态）。</p>
      {error ? <p className="mt-4 text-sm text-rose-400">{error}</p> : null}
      <div className="card mt-8 overflow-x-auto">
        <table className="w-full min-w-[30rem] text-left text-sm">
          <thead>
            <tr className="border-b border-slate-700 text-slate-400">
              <th className="px-3 py-2">邮箱</th>
              <th className="px-3 py-2">角色</th>
              <th className="px-3 py-2">状态</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.id} className="border-b border-slate-800">
                <td className="px-3 py-3">{user.email}</td>
                <td className="px-3 py-3">{user.role}</td>
                <td className="px-3 py-3">
                  {user.is_active ? "激活" : "停用"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AdminShell>
  );
}
