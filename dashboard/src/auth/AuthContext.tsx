import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { ApiError, fetchCurrentUser } from "../services/api";
import type { CurrentUser } from "../types/api";

interface AuthContextValue {
  token: string | null;
  user: CurrentUser | null;
  loading: boolean;
  sessionError: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  retrySession: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);
const TOKEN_KEY = "rescuelpulse_access_token";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(
    localStorage.getItem(TOKEN_KEY),
  );
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loading, setLoading] = useState(Boolean(token));
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    if (!token) {
      setUser(null);
      setLoading(false);
      setSessionError(null);
      return () => {
        active = false;
      };
    }

    setLoading(true);
    setSessionError(null);
    void fetchCurrentUser(token)
      .then((currentUser) => {
        if (active) setUser(currentUser);
      })
      .catch((caught: unknown) => {
        if (!active) return;
        if (caught instanceof ApiError && [401, 403].includes(caught.status)) {
          localStorage.removeItem(TOKEN_KEY);
          setToken(null);
          setUser(null);
          return;
        }
        setSessionError("Could not validate your session. Check your connection and retry.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [token, retry]);

  useEffect(() => {
    const expireSession = () => {
      localStorage.removeItem(TOKEN_KEY);
      setToken(null);
      setUser(null);
    };
    window.addEventListener("rescuelpulse:auth-expired", expireSession);
    return () =>
      window.removeEventListener("rescuelpulse:auth-expired", expireSession);
  }, []);

  const value = useMemo<AuthContextValue>(() => ({
    token,
    user,
    loading,
    sessionError,
    login: async (email, password) => {
      const response = await fetch(
        `${(import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "")}/api/v1/auth/login`,
        {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ email, password }),
        },
      );
      if (!response.ok) {
        throw new Error("Login failed. Check your credentials.");
      }
      const payload = await response.json() as { access_token: string };
      localStorage.setItem(TOKEN_KEY, payload.access_token);
      setToken(payload.access_token);
      setLoading(true);
    },
    logout: () => {
      localStorage.removeItem(TOKEN_KEY);
      setToken(null);
      setUser(null);
      setSessionError(null);
    },
    retrySession: () => setRetry((current) => current + 1),
  }), [loading, sessionError, token, user]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
