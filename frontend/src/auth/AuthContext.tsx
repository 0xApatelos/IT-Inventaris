import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { AuthStatus } from "../api/types";
import { api } from "../api/client";

interface AuthContextValue {
  status: AuthStatus | null;
  loading: boolean;
  refresh: () => Promise<void>;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      setStatus(await api.get<AuthStatus>("/api/auth/status"));
    } catch {
      // The backend is unreachable; the pages show their own error states.
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const markUnauthenticated = () =>
      setStatus((current) =>
        current
          ? { ...current, authenticated: false, username: null, display_name: null }
          : current,
      );
    window.addEventListener("auth:unauthenticated", markUnauthenticated);
    return () => window.removeEventListener("auth:unauthenticated", markUnauthenticated);
  }, [refresh]);

  const login = useCallback(
    async (username: string, password: string) => {
      await api.post("/api/auth/login", { username, password });
      await refresh();
    },
    [refresh],
  );

  const logout = useCallback(async () => {
    await api.post("/api/auth/logout");
    await refresh();
  }, [refresh]);

  const value = useMemo(
    () => ({ status, loading, refresh, login, logout }),
    [status, loading, refresh, login, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}
