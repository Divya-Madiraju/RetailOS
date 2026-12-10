import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  apiRequest,
  clearStoredTokens,
  getStoredRefreshToken,
  getStoredToken,
  setStoredTokens,
} from "../api/client";
import type { TokenPair, User } from "../types/api";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string, orgSlug?: string, mfaCode?: string) => Promise<void>;
  registerOrg: (payload: {
    organization_name: string;
    organization_slug: string;
    admin_email: string;
    admin_full_name: string;
    admin_password: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const loadMe = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const me = await apiRequest<User>("/auth/me");
      setUser(me);
    } catch {
      clearStoredTokens();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMe();
  }, [loadMe]);

  const login = async (
    email: string,
    password: string,
    orgSlug?: string,
    mfaCode?: string
  ) => {
    const pair = await apiRequest<TokenPair>("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email,
        password,
        organization_slug: orgSlug || undefined,
        mfa_code: mfaCode || undefined,
      }),
    });
    setStoredTokens(pair.access_token, pair.refresh_token);
    setUser(pair.user);
  };

  const registerOrg = async (payload: {
    organization_name: string;
    organization_slug: string;
    admin_email: string;
    admin_full_name: string;
    admin_password: string;
  }) => {
    const pair = await apiRequest<TokenPair>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setStoredTokens(pair.access_token, pair.refresh_token);
    setUser(pair.user);
  };

  const logout = async () => {
    const refresh = getStoredRefreshToken();
    if (refresh) {
      try {
        await apiRequest("/auth/logout", {
          method: "POST",
          body: JSON.stringify({ refresh_token: refresh }),
        });
      } catch {
        // Ignore network errors on logout
      }
    }
    clearStoredTokens();
    setUser(null);
  };

  const hasPermission = (perm: string) => {
    if (!user) return false;
    return user.is_superuser || user.permissions.includes(perm);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, registerOrg, logout, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
