"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/lib/auth-context";

type ModelSettings = {
  chat_model: string;
  embedding_model: string;
  rerank_enabled: boolean;
  final_top_k: number;
  similarity_threshold: number;
};

export default function SettingsPage() {
  const router = useRouter();
  const { accessToken, client } = useAuth();
  const [settings, setSettings] = useState<ModelSettings | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    client
      .request<ModelSettings>("/api/model-settings")
      .then(setSettings)
      .catch(() => router.replace("/login"));
  }, [accessToken, client, router]);

  async function save() {
    if (!settings) {
      return;
    }
    const updated = await client.request<ModelSettings>("/api/model-settings", {
      method: "PUT",
      body: JSON.stringify(settings),
    });
    setSettings(updated);
    setMessage("设置已保存");
  }

  if (!settings) {
    return <main className="px-6 py-10">加载中...</main>;
  }

  return (
    <main className="mx-auto max-w-3xl px-6 py-10">
      <Link className="text-sm text-indigo-300" href="/knowledge-bases">
        ← 返回知识库
      </Link>
      <div className="card mt-4 space-y-4">
        <h1 className="text-2xl font-semibold">模型设置</h1>
        <p className="text-sm text-slate-400">
          本地 Ollama 默认填写：Chat 用 <code>qwen2.5:3b</code>，Embedding 用{" "}
          <code>nomic-embed-text</code>（文本输入框，手动改后点保存）。
        </p>
        <label className="block space-y-2">
          <span>Chat 模型</span>
          <input
            className="input"
            placeholder="qwen2.5:3b"
            value={settings.chat_model}
            onChange={(event) =>
              setSettings({ ...settings, chat_model: event.target.value })
            }
          />
        </label>
        <label className="block space-y-2">
          <span>Embedding 模型</span>
          <input
            className="input"
            placeholder="nomic-embed-text"
            value={settings.embedding_model}
            onChange={(event) =>
              setSettings({ ...settings, embedding_model: event.target.value })
            }
          />
        </label>
        <label className="flex items-center gap-2">
          <input
            checked={settings.rerank_enabled}
            type="checkbox"
            onChange={(event) =>
              setSettings({ ...settings, rerank_enabled: event.target.checked })
            }
          />
          启用重排
        </label>
        <label className="block space-y-2">
          <span>相似度阈值 ({settings.similarity_threshold})</span>
          <input
            className="input"
            type="number"
            min={0}
            max={1}
            step={0.05}
            value={settings.similarity_threshold}
            onChange={(event) =>
              setSettings({
                ...settings,
                similarity_threshold: Number(event.target.value),
              })
            }
          />
        </label>
        <button className="button" onClick={() => void save()} type="button">
          保存
        </button>
        {message ? <p className="text-sm text-emerald-400">{message}</p> : null}
      </div>
    </main>
  );
}
