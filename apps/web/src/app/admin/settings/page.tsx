"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AdminShell } from "@/components/admin/admin-shell";
import { useAuth } from "@/lib/auth-context";
import type { ModelSettings } from "@/lib/api/client";

export default function AdminSettingsPage() {
  const { accessToken, client, role } = useAuth();
  const router = useRouter();
  const [settings, setSettings] = useState<ModelSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role === "user") {
      router.replace("/");
      return;
    }
    client.getModelSettings().then(setSettings).catch(() => undefined);
  }, [accessToken, client, role, router]);

  async function onSave(event: React.FormEvent) {
    event.preventDefault();
    if (!settings) return;
    setSaving(true);
    setMessage(null);
    try {
      const updated = await client.updateModelSettings(settings);
      setSettings(updated);
      setMessage("已保存");
    } catch (saveError) {
      setMessage(
        saveError instanceof Error ? saveError.message : "保存失败",
      );
    } finally {
      setSaving(false);
    }
  }

  if (!settings) {
    return (
      <AdminShell>
        <p>加载中...</p>
      </AdminShell>
    );
  }

  return (
    <AdminShell>
      <h1 className="text-3xl font-semibold">模型与检索设置</h1>
      <form className="card mt-8 grid gap-4 md:grid-cols-2" onSubmit={onSave}>
        <label className="text-sm text-slate-300">
          Chat 模型
          <input
            className="input mt-1"
            value={settings.chat_model}
            onChange={(event) =>
              setSettings({ ...settings, chat_model: event.target.value })
            }
          />
        </label>
        <label className="text-sm text-slate-300">
          Embedding 模型
          <input
            className="input mt-1"
            value={settings.embedding_model}
            onChange={(event) =>
              setSettings({ ...settings, embedding_model: event.target.value })
            }
          />
        </label>
        <label className="text-sm text-slate-300">
          Temperature
          <input
            className="input mt-1"
            type="number"
            step={0.1}
            min={0}
            max={2}
            value={settings.temperature}
            onChange={(event) =>
              setSettings({
                ...settings,
                temperature: Number(event.target.value),
              })
            }
          />
        </label>
        <label className="text-sm text-slate-300">
          similarity_threshold
          <input
            className="input mt-1"
            type="number"
            step={0.05}
            min={0}
            max={1}
            value={settings.similarity_threshold}
            onChange={(event) =>
              setSettings({
                ...settings,
                similarity_threshold: Number(event.target.value),
              })
            }
          />
        </label>
        <label className="text-sm text-slate-300">
          vector_top_k
          <input
            className="input mt-1"
            type="number"
            min={1}
            value={settings.vector_top_k}
            onChange={(event) =>
              setSettings({
                ...settings,
                vector_top_k: Number(event.target.value),
              })
            }
          />
        </label>
        <label className="text-sm text-slate-300">
          fts_top_k
          <input
            className="input mt-1"
            type="number"
            min={1}
            value={settings.fts_top_k}
            onChange={(event) =>
              setSettings({
                ...settings,
                fts_top_k: Number(event.target.value),
              })
            }
          />
        </label>
        <label className="text-sm text-slate-300">
          final_top_k
          <input
            className="input mt-1"
            type="number"
            min={1}
            value={settings.final_top_k}
            onChange={(event) =>
              setSettings({
                ...settings,
                final_top_k: Number(event.target.value),
              })
            }
          />
        </label>
        <div className="flex items-end gap-3">
          <button className="button" disabled={saving} type="submit">
            {saving ? "保存中..." : "保存"}
          </button>
          {message ? (
            <span className="text-sm text-slate-400">{message}</span>
          ) : null}
        </div>
      </form>
    </AdminShell>
  );
}
