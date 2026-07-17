"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AdminShell } from "@/components/admin/admin-shell";
import { useAuth } from "@/lib/auth-context";
import type { UserRole } from "@/lib/api/client";

type AdminUser = {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
};

export default function AdminUsersPage() {
  const { accessToken, client, role, email } = useAuth();
  const router = useRouter();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  async function load() {
    const items = await client.listAdminUsers();
    setUsers(items);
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
    load().catch((loadError: unknown) => {
      setError(
        loadError instanceof Error ? loadError.message : "加载用户失败",
      );
    });
  }, [accessToken, client, role, router]);

  async function patchUser(
    userId: string,
    payload: { role?: UserRole; is_active?: boolean },
  ) {
    setBusyId(userId);
    setError(null);
    try {
      await client.updateAdminUser(userId, payload);
      await load();
    } catch (patchError) {
      setError(
        patchError instanceof Error ? patchError.message : "更新失败",
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <AdminShell>
      <h1 className="text-3xl font-semibold">用户管理</h1>
      <p className="mt-2 text-slate-400">
        启停账号、调整角色。不能停用或降级自己的管理员身份，也不能去掉最后一个活跃管理员。
      </p>
      {error ? <p className="mt-4 text-sm text-rose-400">{error}</p> : null}
      <div className="card mt-8 overflow-x-auto">
        <table className="w-full min-w-[36rem] text-left text-sm">
          <thead>
            <tr className="border-b border-slate-700 text-slate-400">
              <th className="px-3 py-2">邮箱</th>
              <th className="px-3 py-2">角色</th>
              <th className="px-3 py-2">状态</th>
              <th className="px-3 py-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => {
              const isSelf = user.email === email;
              return (
                <tr key={user.id} className="border-b border-slate-800">
                  <td className="px-3 py-3">
                    {user.email}
                    {isSelf ? (
                      <span className="ml-2 text-xs text-slate-500">我</span>
                    ) : null}
                  </td>
                  <td className="px-3 py-3">
                    <select
                      className="input max-w-[8rem] py-1"
                      disabled={busyId === user.id || isSelf}
                      value={user.role}
                      onChange={(event) =>
                        void patchUser(user.id, {
                          role: event.target.value as UserRole,
                        })
                      }
                    >
                      <option value="user">user</option>
                      <option value="admin">admin</option>
                    </select>
                  </td>
                  <td className="px-3 py-3">
                    {user.is_active ? "激活" : "停用"}
                  </td>
                  <td className="px-3 py-3">
                    <button
                      className="button bg-slate-700 hover:bg-slate-600"
                      disabled={busyId === user.id || isSelf}
                      type="button"
                      onClick={() =>
                        void patchUser(user.id, {
                          is_active: !user.is_active,
                        })
                      }
                    >
                      {user.is_active ? "停用" : "启用"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </AdminShell>
  );
}
