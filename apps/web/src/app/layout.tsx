import "./globals.css";

import type { Metadata } from "next";

import { AuthProvider } from "@/lib/auth-context";

export const metadata: Metadata = {
  title: "Enterprise RAG Platform",
  description: "私有知识库与带引用流式问答",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen bg-slate-950 text-slate-100">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
