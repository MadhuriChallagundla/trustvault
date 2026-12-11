import { createContext, useCallback, useContext, useEffect, useState } from "react";
import api, { clearCsrfToken } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    try {
      const resp = await api.get("/auth/me");
      setUser(resp.data.user);
      return resp.data.user;
    } catch {
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = async (identifier, password) => {
    clearCsrfToken();
    const resp = await api.post("/auth/login", { identifier, password });
    // Session rotated on server during login; clear CSRF cache so next mutation fetches fresh token
    clearCsrfToken();
    setUser(resp.data.user);
    return resp.data.user;
  };

  const register = async (username, email, password) => {
    const resp = await api.post("/auth/register", { username, email, password });
    return resp.data.user;
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      clearCsrfToken();
      setUser(null);
    }
  };

  const updateProfile = async (payload) => {
    const resp = await api.patch("/auth/me", payload);
    setUser(resp.data.user);
    return resp.data.user;
  };

  return (
    <AuthContext.Provider
      value={{ user, loading, login, register, logout, updateProfile, refreshUser }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
