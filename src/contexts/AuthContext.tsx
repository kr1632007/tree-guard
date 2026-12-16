import React, {createContext, useCallback, useContext, useEffect, useRef, useState} from 'react';
import {
  api,
  AUTH_EXPIRED_EVENT,
  buildWsUrl,
  clearStoredSession,
  getAccessToken,
  refreshAccessSession,
  setAccessToken,
} from '../services/api';

export type RoleCode =
  | 'CITIZEN'
  | 'VAO'
  | 'TAHSILDAR'
  | 'FOREST_OFFICER'
  | 'SUB_COLLECTOR'
  | 'ADMIN';

export interface UserProfile {
  id: number;
  full_name: string;
  email: string;
  mobile: string;
  address?: string | null;
  designation?: string | null;
  department?: string | null;
  jurisdiction_id?: number | null;
  is_active: boolean;
  roles: RoleCode[];
}

export interface LiveNotification {
  id: number;
  application_id?: number | null;
  notification_type: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at?: string | null;
}

export interface DomainUpdateEvent {
  event: 'domain_update';
  entity: string;
  action: string;
  application_id?: number | null;
  application_code?: string | null;
  mode?: string;
  timestamp: string;
}

export type WsConnectionStatus = 'connected' | 'connecting' | 'disconnected';

type DomainUpdateListener = (evt: DomainUpdateEvent) => void;

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  notifications: LiveNotification[];
  unreadCount: number;
  wsStatus: WsConnectionStatus;
  lastDomainEvent: DomainUpdateEvent | null;
  login: (identifier: string, password: string, rememberMe?: boolean) => Promise<UserProfile>;
  registerCitizen: (payload: {
    full_name: string;
    email: string;
    mobile: string;
    password: string;
    address?: string;
  }) => Promise<UserProfile>;
  setAuthenticatedSession: (token: string, profile: UserProfile) => void;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  refreshNotifications: () => Promise<void>;
  markNotificationRead: (id: number) => Promise<void>;
  markAllNotificationsRead: () => Promise<void>;
  subscribeDomainUpdates: (listener: DomainUpdateListener) => () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function getDashboardRouteForRole(roles: RoleCode[]): string {
  if (roles.includes('ADMIN')) return '/admin/dashboard';
  if (roles.includes('SUB_COLLECTOR')) return '/authority/dashboard';
  if (roles.includes('FOREST_OFFICER')) return '/forest/dashboard';
  if (roles.includes('TAHSILDAR')) return '/tahsildar/dashboard';
  if (roles.includes('VAO')) return '/vao/dashboard';
  return '/citizen/dashboard';
}

const SESSION_HINT_KEY = 'tg_session_hint';

function readSessionHint(): boolean {
  try {
    return typeof window !== 'undefined' && window.localStorage?.getItem(SESSION_HINT_KEY) === '1';
  } catch {
    return false;
  }
}

function writeSessionHint(): void {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.setItem(SESSION_HINT_KEY, '1');
    }
  } catch {
    // ignore storage access errors in restricted iframes
  }
}

export function AuthProvider({children}: {children: React.ReactNode}) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [notifications, setNotifications] = useState<LiveNotification[]>([]);
  const [wsStatus, setWsStatus] = useState<WsConnectionStatus>('disconnected');
  const [lastDomainEvent, setLastDomainEvent] = useState<DomainUpdateEvent | null>(null);
  const domainListenersRef = useRef<Set<DomainUpdateListener>>(new Set());

  const refreshNotifications = useCallback(async () => {
    if (!getAccessToken()) return;
    try {
      const res = await api.get<LiveNotification[]>('/api/notifications');
      setNotifications(res.data);
    } catch {
      // ignore transient fetch errors
    }
  }, []);

  useEffect(() => {
    const handleAuthExpired = () => {
      setUser(null);
      setNotifications([]);
      setWsStatus('disconnected');
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    return () => {
      window.removeEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    };
  }, []);

  useEffect(() => {
    let active = true;
    const hasHint = readSessionHint();
    const existingToken = getAccessToken();
    if (!hasHint && !existingToken) {
      setLoading(false);
      return;
    }
    (async () => {
      try {
        const refreshed = await refreshAccessSession();
        if (!active) return;
        if (refreshed?.access_token && refreshed.user) {
          setAccessToken(refreshed.access_token);
          setUser(refreshed.user as UserProfile);
          return;
        }
        // Fallback when 3P refresh cookie is blocked in cross-site iframes but sessionStorage has a valid JWT
        const token = getAccessToken();
        if (token) {
          const meRes = await api.get<UserProfile>('/api/auth/me');
          if (!active) return;
          writeSessionHint();
          setUser(meRes.data);
          return;
        }
        clearStoredSession();
        setUser(null);
      } catch {
        if (!active) return;
        clearStoredSession();
        setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const token = getAccessToken();
    if (!user || !token) {
      setWsStatus('disconnected');
      return;
    }

    refreshNotifications();

    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let disposed = false;
    let attempts = 0;

    const connect = () => {
      if (disposed) return;
      const latestToken = getAccessToken();
      if (!latestToken) {
        setWsStatus('disconnected');
        return;
      }
      setWsStatus('connecting');
      try {
        ws = new WebSocket(buildWsUrl(latestToken));
        ws.onopen = () => {
          attempts = 0;
          setWsStatus('connected');
        };
        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            if (data.event === 'notification') {
              setNotifications((prev) => [
                {
                  id: data.id,
                  application_id: data.application_id,
                  notification_type: data.notification_type,
                  title: data.title,
                  message: data.message,
                  is_read: false,
                  created_at: data.created_at,
                },
                ...prev.filter((n) => n.id !== data.id),
              ]);
            } else if (data.event === 'domain_update') {
              const evt = data as DomainUpdateEvent;
              setLastDomainEvent(evt);
              domainListenersRef.current.forEach((fn) => {
                try {
                  fn(evt);
                } catch {
                  // isolate listener failure
                }
              });
            }
          } catch {
            // ignore malformed JSON frames
          }
        };
        ws.onclose = () => {
          if (disposed) return;
          setWsStatus('disconnected');
          attempts += 1;
          const backoffMs = Math.min(15000, 1500 * Math.pow(1.5, Math.min(attempts, 5)));
          reconnectTimer = window.setTimeout(connect, backoffMs);
        };
        ws.onerror = () => {
          ws?.close();
        };
      } catch {
        setWsStatus('disconnected');
      }
    };

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, [user, refreshNotifications]);

  const setAuthenticatedSession = useCallback((token: string, profile: UserProfile) => {
    writeSessionHint();
    setAccessToken(token);
    setUser(profile);
  }, []);

  const login = async (identifier: string, password: string, rememberMe = true) => {
    const res = await api.post('/api/auth/login', {
      identifier,
      password,
      remember_me: rememberMe,
    });
    setAuthenticatedSession(res.data.access_token, res.data.user);
    return res.data.user as UserProfile;
  };

  const registerCitizen = async (payload: {
    full_name: string;
    email: string;
    mobile: string;
    password: string;
    address?: string;
  }) => {
    const res = await api.post('/api/auth/register', payload);
    return res.data.user as UserProfile;
  };

  const logout = async () => {
    try {
      await api.post('/api/auth/logout');
    } catch {
      // ignore logout transport errors
    } finally {
      clearStoredSession();
      setUser(null);
      setNotifications([]);
      setWsStatus('disconnected');
    }
  };

  const refreshProfile = useCallback(async () => {
    if (!getAccessToken()) return;
    const res = await api.get<UserProfile>('/api/auth/me');
    setUser(res.data);
  }, []);

  const markNotificationRead = async (id: number) => {
    await api.post(`/api/notifications/${id}/read`);
    setNotifications((prev) => prev.map((n) => (n.id === id ? {...n, is_read: true} : n)));
  };

  const markAllNotificationsRead = async () => {
    await api.post('/api/notifications/read-all');
    setNotifications((prev) => prev.map((n) => ({...n, is_read: true})));
  };

  const subscribeDomainUpdates = useCallback((listener: DomainUpdateListener) => {
    domainListenersRef.current.add(listener);
    return () => {
      domainListenersRef.current.delete(listener);
    };
  }, []);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        notifications,
        unreadCount,
        wsStatus,
        lastDomainEvent,
        login,
        registerCitizen,
        setAuthenticatedSession,
        logout,
        refreshProfile,
        refreshNotifications,
        markNotificationRead,
        markAllNotificationsRead,
        subscribeDomainUpdates,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}

export function useRealtimeRefresh(entities: string[], onRefresh: () => void) {
  const {subscribeDomainUpdates} = useAuth();
  const refreshRef = useRef(onRefresh);
  refreshRef.current = onRefresh;
  const entityKey = entities.join(',');

  useEffect(() => {
    const allowed = new Set(entityKey ? entityKey.split(',') : []);
    return subscribeDomainUpdates((evt) => {
      if (allowed.size === 0 || allowed.has(evt.entity)) {
        refreshRef.current();
      }
    });
  }, [entityKey, subscribeDomainUpdates]);
}
