export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") ||
  "http://127.0.0.1:8000";

export type UserRole = "admin" | "user";

export type TokenResponse = {
  access_token: string;
  user: { id: string; email: string; role: UserRole };
};

export type KnowledgeBase = {
  id: string;
  name: string;
  description: string | null;
  category: string | null;
  chunk_size: number;
  overlap: number;
  is_public: boolean;
  created_at: string;
  updated_at: string;
};

export type DocumentItem = {
  id: string;
  knowledge_base_id: string;
  original_name: string;
  status: string;
  error_message: string | null;
  job_id: string;
  created_at: string;
};

export type DocumentDetail = DocumentItem & {
  parsed_text: string | null;
  segment_count: number;
  stage: string;
  progress: number;
};

export type SegmentItem = {
  id: string;
  document_id: string;
  content: string;
  page_number: number | null;
  section_title: string | null;
  start_char: number;
  end_char: number;
  has_embedding: boolean;
};

export type Conversation = {
  id: string;
  knowledge_base_id: string;
  title: string;
  created_at: string;
};

export type Citation = {
  document_name: string;
  locator: string;
  quoted_text: string;
  chunk_id: string | null;
};

export type MessageItem = {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  citations: Citation[];
  created_at: string;
};

export type ModelSettings = {
  chat_model: string;
  embedding_model: string;
  rerank_model: string | null;
  temperature: number;
  vector_top_k: number;
  fts_top_k: number;
  final_top_k: number;
  rerank_enabled: boolean;
  similarity_threshold: number;
};

export type RetrievalHit = {
  chunk_id: string;
  document_id: string;
  document_name: string;
  locator: string;
  content_preview: string;
  score: number;
  source: "fts" | "vector" | "rrf";
};

type ApiClientOptions = {
  getAccessToken: () => string | null;
  setAccessToken: (token: string | null) => void;
  onUnauthorized: () => void;
};

export class ApiClient {
  private refreshPromise: Promise<string | null> | null = null;

  constructor(private readonly options: ApiClientOptions) {}

  private async refreshAccessToken(): Promise<string | null> {
    if (!this.refreshPromise) {
      this.refreshPromise = (async () => {
        const response = await fetch(`${API_BASE}/api/auth/refresh`, {
          method: "POST",
          credentials: "include",
        });
        if (!response.ok) {
          this.options.setAccessToken(null);
          this.options.onUnauthorized();
          return null;
        }
        const payload = (await response.json()) as TokenResponse;
        this.options.setAccessToken(payload.access_token);
        return payload.access_token;
      })().finally(() => {
        this.refreshPromise = null;
      });
    }
    return this.refreshPromise;
  }

  async request<T>(
    path: string,
    init: RequestInit = {},
    retry = true,
  ): Promise<T> {
    const headers = new Headers(init.headers);
    const token = this.options.getAccessToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    if (
      init.body &&
      !(init.body instanceof FormData) &&
      !headers.has("Content-Type")
    ) {
      headers.set("Content-Type", "application/json");
    }

    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });

    if (response.status === 401 && retry) {
      const refreshed = await this.refreshAccessToken();
      if (refreshed) {
        return this.request<T>(path, init, false);
      }
    }

    if (!response.ok) {
      const detail = await response.text();
      throw new Error(detail || `请求失败 (${response.status})`);
    }

    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  }

  register(email: string, password: string) {
    return this.request<TokenResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  login(email: string, password: string) {
    return this.request<TokenResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  me() {
    return this.request<{
      id: string;
      email: string;
      role: UserRole;
      is_active: boolean;
    }>("/api/auth/me");
  }

  changePassword(currentPassword: string, newPassword: string) {
    return this.request<void>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    });
  }

  listKnowledgeBases(includePublic = false) {
    const query = includePublic ? "?include_public=true" : "";
    return this.request<KnowledgeBase[]>(`/api/knowledge-bases${query}`);
  }

  createKnowledgeBase(payload: {
    name: string;
    description?: string;
    category?: string;
    chunk_size?: number;
    overlap?: number;
    is_public?: boolean;
  }) {
    return this.request<KnowledgeBase>("/api/knowledge-bases", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateKnowledgeBase(
    id: string,
    payload: Partial<{
      name: string;
      description: string | null;
      category: string | null;
      chunk_size: number;
      overlap: number;
      is_public: boolean;
    }>,
  ) {
    return this.request<KnowledgeBase>(`/api/knowledge-bases/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  listDocuments(knowledgeBaseId: string) {
    return this.request<DocumentItem[]>(
      `/api/knowledge-bases/${knowledgeBaseId}/documents`,
    );
  }

  uploadDocument(knowledgeBaseId: string, file: File) {
    const form = new FormData();
    form.append("file", file);
    return this.request<DocumentItem>(
      `/api/knowledge-bases/${knowledgeBaseId}/documents`,
      { method: "POST", body: form },
    );
  }

  getDocumentDetail(documentId: string) {
    return this.request<DocumentDetail>(`/api/documents/${documentId}/detail`);
  }

  listSegments(documentId: string) {
    return this.request<SegmentItem[]>(
      `/api/documents/${documentId}/segments`,
    );
  }

  reparseDocument(documentId: string) {
    return this.request(`/api/documents/${documentId}/reparse`, {
      method: "POST",
    });
  }

  rechunkDocument(documentId: string) {
    return this.request(`/api/documents/${documentId}/rechunk`, {
      method: "POST",
    });
  }

  reembedDocument(documentId: string) {
    return this.request(`/api/documents/${documentId}/reembed`, {
      method: "POST",
    });
  }

  retryJob(jobId: string) {
    return this.request(`/api/jobs/${jobId}/retry`, { method: "POST" });
  }

  createConversation(knowledgeBaseId: string, title?: string) {
    return this.request<Conversation>("/api/conversations", {
      method: "POST",
      body: JSON.stringify({ knowledge_base_id: knowledgeBaseId, title }),
    });
  }

  listMessages(conversationId: string) {
    return this.request<MessageItem[]>(
      `/api/conversations/${conversationId}/messages`,
    );
  }

  getModelSettings() {
    return this.request<ModelSettings>("/api/model-settings");
  }

  updateModelSettings(payload: Partial<ModelSettings>) {
    return this.request<ModelSettings>("/api/model-settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  retrievalDebug(payload: {
    knowledge_base_id: string;
    query: string;
    final_top_k?: number;
    similarity_threshold?: number;
  }) {
    return this.request<{
      query: string;
      final_top_k: number;
      similarity_threshold: number;
      hits: RetrievalHit[];
    }>("/api/retrieval/debug", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  listAdminUsers() {
    return this.request<
      Array<{ id: string; email: string; role: string; is_active: boolean }>
    >("/api/admin/users");
  }

  updateAdminUser(
    userId: string,
    payload: { role?: UserRole; is_active?: boolean },
  ) {
    return this.request<{
      id: string;
      email: string;
      role: string;
      is_active: boolean;
    }>(`/api/admin/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }
}
