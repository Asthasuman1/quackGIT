
"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  getCurrentUser,
  getGitHubLoginUrl,
  getGitLabLoginUrl,
  logout as logoutRequest,
  type AuthUser,
  type AuthProvider as Provider,
} from "./auth";

interface AuthContextValue {
  user: AuthUser | null;
  provider: Provider | null;
  authenticated: boolean;
  loading: boolean;
  loginWithGitHub: () => void;
  loginWithGitLab: () => void;
  logout: () => Promise<void>;
  refreshAuth: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(
  undefined
);

export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [provider, setProvider] = useState<Provider | null>(null);
  const [authenticated, setAuthenticated] = useState(false);
  const [loading, setLoading] = useState(true);

  const refreshAuth = useCallback(async () => {
    try {
      const result = await getCurrentUser();

      setAuthenticated(result.authenticated);
      setUser(result.user);
      setProvider(result.authenticated ? result.provider : null);
    } catch {
      setAuthenticated(false);
      setUser(null);
      setProvider(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

  const loginWithGitHub = () => {
    window.location.assign(getGitHubLoginUrl());
  };

  const loginWithGitLab = () => {
    window.location.assign(getGitLabLoginUrl());
  };

  const logout = async () => {
    try {
      await logoutRequest();
    } finally {
      setAuthenticated(false);
      setUser(null);
      setProvider(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        provider,
        authenticated,
        loading,
        loginWithGitHub,
        loginWithGitLab,
        logout,
        refreshAuth,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error(
      "useAuth must be used inside AuthProvider"
    );
  }

  return context;
}
