"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from "react";

import { ApiClient, type UserRole } from "@/lib/api/client";

type AuthContextValue = {
  accessToken: string | null;
  email: string | null;
  role: UserRole | null;
  client: ApiClient;
  setSession: (token: string, email: string, role: UserRole) => void;
  clearSession: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [email, setEmail] = useState<string | null>(null);
  const [role, setRole] = useState<UserRole | null>(null);

  const clearSession = useCallback(() => {
    setAccessToken(null);
    setEmail(null);
    setRole(null);
  }, []);

  const client = useMemo(
    () =>
      new ApiClient({
        getAccessToken: () => accessToken,
        setAccessToken: (token) => setAccessToken(token),
        onUnauthorized: clearSession,
      }),
    [accessToken, clearSession],
  );

  const value = useMemo(
    () => ({
      accessToken,
      email,
      role,
      client,
      setSession: (token: string, userEmail: string, userRole: UserRole) => {
        setAccessToken(token);
        setEmail(userEmail);
        setRole(userRole);
      },
      clearSession,
    }),
    [accessToken, email, role, client, clearSession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth 必须在 AuthProvider 内使用");
  }
  return context;
}
