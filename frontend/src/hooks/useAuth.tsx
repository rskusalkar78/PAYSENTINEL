import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import {
  getStoredAccessToken,
  paysentinelApi,
  setStoredAccessToken,
} from "@/services/api";
import type { LoginRequest, RegisterRequest, UserProfile } from "@/types/api";

interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoadingAuth: boolean;
  login: (payload: LoginRequest) => Promise<void>;
  register: (payload: RegisterRequest) => Promise<UserProfile>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(() => getStoredAccessToken());
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoadingAuth, setIsLoadingAuth] = useState<boolean>(true);

  useEffect(() => {
    const existingToken = getStoredAccessToken();
    if (!existingToken) {
      setIsLoadingAuth(false);
      return;
    }
    paysentinelApi
      .getMe()
      .then((profile) => {
        setUser(profile);
        setToken(existingToken);
      })
      .catch(() => {
        setStoredAccessToken(null);
        setToken(null);
        setUser(null);
      })
      .finally(() => setIsLoadingAuth(false));
  }, []);

  const login = useCallback(async (payload: LoginRequest) => {
    const res = await paysentinelApi.login(payload);
    setStoredAccessToken(res.access_token);
    setToken(res.access_token);
    setUser(res.user);
  }, []);

  const register = useCallback(async (payload: RegisterRequest) => {
    return paysentinelApi.register(payload);
  }, []);

  const logout = useCallback(async () => {
    try {
      await paysentinelApi.logout();
    } catch {
      // Ignore network/expiry errors during client-side token discard
    } finally {
      setStoredAccessToken(null);
      setToken(null);
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: Boolean(user && token),
        isLoadingAuth,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
