import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  api,
  clearStoredToken,
  getStoredToken,
  registerUnauthorizedHandler,
  setStoredToken,
} from "../api/client";
import type { User, UserRole } from "../types/api";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  justSignedOut: boolean;
  clearSignedOut: () => void;
  login: (email: string, password: string) => Promise<User>;
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    role: UserRole;
  }) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [justSignedOut, setJustSignedOut] = useState<boolean>(false);

  const clearSignedOut = useCallback(() => {
    setJustSignedOut(false);
  }, []);

  const logout = useCallback(() => {
    clearStoredToken();
    setJustSignedOut(true);
    setUser(null);
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(logout);
  }, [logout]);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setLoading(false);
      return;
    }

    let cancelled = false;
    api
      .me()
      .then((profile) => {
        if (!cancelled) {
          setUser(profile);
        }
      })
      .catch(() => {
        if (!cancelled) {
          clearStoredToken();
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.login({ email, password });
    setStoredToken(res.access_token);
    setJustSignedOut(false);
    setUser(res.user);
    return res.user;
  }, []);

  const register = useCallback(
    async (payload: {
      email: string;
      full_name: string;
      password: string;
      role: UserRole;
    }) => {
      const res = await api.register(payload);
      setStoredToken(res.access_token);
      setJustSignedOut(false);
      setUser(res.user);
      return res.user;
    },
    []
  );

  const value = useMemo(
    () => ({
      user,
      loading,
      justSignedOut,
      clearSignedOut,
      login,
      register,
      logout,
    }),
    [user, loading, justSignedOut, clearSignedOut, login, register, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}
