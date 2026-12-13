import { useQueryClient } from '@tanstack/react-query';
import { createContext, type PropsWithChildren, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { api, refreshAccessToken, setSessionExpiredHandler } from '@/api/client';
import type { AuthResponse, User } from '@/api/types';

import { tokenStorage } from './tokenStorage';

type Status = 'loading' | 'authenticated' | 'unauthenticated';

interface AuthContextValue {
  status: Status;
  user: User | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (name: string, email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  setUser: (user: User) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: PropsWithChildren) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<Status>('loading');
  const [user, setUser] = useState<User | null>(null);

  const finishAuth = useCallback(async (data: AuthResponse) => {
    tokenStorage.setAccess(data.access);
    await tokenStorage.setRefresh(data.refresh);
    setUser(data.user);
    setStatus('authenticated');
  }, []);

  const resetSession = useCallback(async () => {
    await tokenStorage.clear();
    queryClient.clear();
    setUser(null);
    setStatus('unauthenticated');
  }, [queryClient]);

  // Restore the session from the Keychain on launch.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const refresh = await tokenStorage.getRefresh();
      if (!refresh) {
        if (!cancelled) setStatus('unauthenticated');
        return;
      }
      const access = await refreshAccessToken();
      if (!access) {
        // Either the token was rejected (and cleared) or the server is unreachable.
        const stillHasToken = await tokenStorage.getRefresh();
        if (!cancelled) setStatus(stillHasToken ? 'authenticated' : 'unauthenticated');
        if (stillHasToken) {
          api<User>('/users/me/').then((u) => !cancelled && setUser(u)).catch(() => undefined);
        }
        return;
      }
      try {
        const me = await api<User>('/users/me/');
        if (!cancelled) {
          setUser(me);
          setStatus('authenticated');
        }
      } catch {
        if (!cancelled) setStatus('unauthenticated');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setSessionExpiredHandler(() => {
      void resetSession();
    });
    return () => setSessionExpiredHandler(null);
  }, [resetSession]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      setUser,
      signIn: async (email, password) => {
        const data = await api<AuthResponse>('/auth/login/', { method: 'POST', body: { email, password }, auth: false });
        await finishAuth(data);
      },
      signUp: async (name, email, password) => {
        const data = await api<AuthResponse>('/auth/register/', { method: 'POST', body: { name, email, password }, auth: false });
        await finishAuth(data);
      },
      signOut: async () => {
        const refresh = await tokenStorage.getRefresh();
        try {
          if (refresh) await api('/auth/logout/', { method: 'POST', body: { refresh }, timeoutMs: 5000 });
        } catch {
          // Logging out locally must always succeed.
        }
        await resetSession();
      },
    }),
    [status, user, finishAuth, resetSession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
