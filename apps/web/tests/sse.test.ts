import { describe, expect, it, vi } from "vitest";

import { readSseStream } from "@/lib/api/sse";

describe("readSseStream", () => {
  it("parses token and citations events", async () => {
    const payload = [
      'event: token\ndata: {"text":"你"}\n\n',
      'event: token\ndata: {"text":"好"}\n\n',
      'event: citations\ndata: {"items":[{"document_name":"guide.md","locator":"第 1 页","quoted_text":"Phoenix"}]}\n\n',
      "event: done\ndata: {}\n\n",
    ].join("");

    const response = new Response(
      new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode(payload));
          controller.close();
        },
      }),
    );

    const events = [];
    for await (const event of readSseStream(response)) {
      events.push(event);
    }

    expect(events.map((item) => item.event)).toEqual([
      "token",
      "token",
      "citations",
      "done",
    ]);
    expect(events[2].data.items).toHaveLength(1);
  });
});

describe("ApiClient refresh lock", () => {
  it("only refreshes once for concurrent 401 responses", async () => {
    vi.resetModules();
    const refresh = vi.fn(async () =>
      Response.json({ access_token: "new-token", user: { id: "1", email: "a@b.c" } }),
    );
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/auth/refresh")) {
          return refresh();
        }
        if (init?.headers && new Headers(init.headers).get("Authorization") === "Bearer new-token") {
          return Response.json({ ok: true });
        }
        return new Response("Unauthorized", { status: 401 });
      }),
    );

    const { ApiClient } = await import("@/lib/api/client");
    let token: string | null = "expired";
    const client = new ApiClient({
      getAccessToken: () => token,
      setAccessToken: (value) => {
        token = value;
      },
      onUnauthorized: () => undefined,
    });

    await Promise.all([
      client.request("/api/knowledge-bases"),
      client.request("/api/knowledge-bases"),
    ]);

    expect(refresh).toHaveBeenCalledTimes(1);
  });
});
