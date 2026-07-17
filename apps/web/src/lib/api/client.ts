export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") ||
  "http://127.0.0.1:8000";

export type TokenResponse = {
  access_token: string;
  user: { id: string; email: string };
};

export type KnowledgeBase = {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
};

export type DocumentItem = {
  id: string;
  original_name: string;
  status: string;
  error_message: string | null;
  job_id: string;
  created_at: string;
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
    if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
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

  listKnowledgeBases() {
    return this.request<KnowledgeBase[]>("/api/knowledge-bases");
  }

  createKnowledgeBase(name: string, description?: string) {
    return this.request<KnowledgeBase>("/api/knowledge-bases", {
      method: "POST",
      body: JSON.stringify({ name, description }),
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
}
