"use client";

import { useState } from "react";

import type { ApiClient, DocumentItem } from "@/lib/api/client";

type UploadPanelProps = {
  client: ApiClient;
  knowledgeBaseId: string;
  documents: DocumentItem[];
  onDocumentsChange: (documents: DocumentItem[]) => void;
};

export function UploadPanel({
  client,
  knowledgeBaseId,
  documents,
  onDocumentsChange,
}: UploadPanelProps) {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const created = await client.uploadDocument(knowledgeBaseId, file);
      onDocumentsChange([...documents, created]);
    } catch (uploadError) {
      setError(
        uploadError instanceof Error ? uploadError.message : "上传失败",
      );
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  }

  async function retry(jobId: string) {
    await client.retryJob(jobId);
    const refreshed = await client.listDocuments(knowledgeBaseId);
    onDocumentsChange(refreshed);
  }

  return (
    <div className="space-y-6">
      <div className="card">
        <h2 className="text-lg font-medium">上传文档</h2>
        <p className="mt-2 text-sm text-slate-400">
          支持 PDF、DOCX、Markdown、TXT
        </p>
        <input
          className="mt-4 block w-full text-sm"
          disabled={uploading}
          type="file"
          onChange={onUpload}
        />
        {error ? <p className="mt-3 text-sm text-rose-400">{error}</p> : null}
      </div>

      <div className="card">
        <h2 className="mb-4 text-lg font-medium">文档状态</h2>
        <ul className="space-y-3">
          {documents.map((document) => (
            <li
              key={document.id}
              className="rounded-lg border border-slate-800 px-4 py-3"
            >
              <div className="flex items-center justify-between gap-4">
                <div>
                  <p className="font-medium">{document.original_name}</p>
                  <p className="text-sm text-slate-400">
                    状态：{document.status}
                  </p>
                  {document.error_message ? (
                    <p className="mt-1 text-sm text-rose-400">
                      {document.error_message}
                    </p>
                  ) : null}
                </div>
                {document.status === "failed" ? (
                  <button
                    className="button bg-slate-700 hover:bg-slate-600"
                    onClick={() => retry(document.job_id)}
                    type="button"
                  >
                    重试
                  </button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
