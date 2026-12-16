import axios from 'axios';

function resolveApiBaseUrl(): string {
  const envUrl = (import.meta.env.VITE_API_URL as string | undefined)?.trim().replace(/\/$/, '') || '';
  if (!envUrl || envUrl.includes('localhost') || envUrl.includes('127.0.0.1')) {
    return '';
  }
  return envUrl;
}

export const API_BASE_URL = resolveApiBaseUrl();

const ACCESS_TOKEN_STORAGE_KEY = 'tg_access_token';
const SESSION_HINT_STORAGE_KEY = 'tg_session_hint';
export const AUTH_EXPIRED_EVENT = 'tg:auth-expired';

function readStoredAccessToken(): string | null {
  try {
    if (typeof window !== 'undefined' && window.sessionStorage) {
      const val = window.sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY);
      return val && val.trim() ? val : null;
    }
  } catch {
    // ignore storage access errors
  }
  return null;
}

let inMemoryAccessToken: string | null = readStoredAccessToken();

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
  try {
    if (typeof window !== 'undefined' && window.sessionStorage) {
      if (token) {
        window.sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, token);
      } else {
        window.sessionStorage.removeItem(ACCESS_TOKEN_STORAGE_KEY);
      }
    }
  } catch {
    // ignore storage access errors
  }
}

export function getAccessToken(): string | null {
  if (!inMemoryAccessToken) {
    inMemoryAccessToken = readStoredAccessToken();
  }
  return inMemoryAccessToken;
}

export function clearStoredSession(): void {
  setAccessToken(null);
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.removeItem(SESSION_HINT_STORAGE_KEY);
    }
  } catch {
    // ignore storage access errors
  }
}

function notifyAuthExpired(): void {
  clearStoredSession();
  try {
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
  } catch {
    // ignore event errors
  }
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
});

api.interceptors.request.use((config) => {
  const token = getAccessToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export interface RefreshSessionResult {
  access_token: string;
  user: unknown;
}

let refreshingPromise: Promise<RefreshSessionResult | null> | null = null;

export function refreshAccessSession(): Promise<RefreshSessionResult | null> {
  if (!refreshingPromise) {
    refreshingPromise = axios
      .post<RefreshSessionResult>(`${API_BASE_URL}/api/auth/refresh`, {}, {withCredentials: true})
      .then((res) => {
        const token = res.data?.access_token ?? null;
        if (!token) return null;
        setAccessToken(token);
        return res.data;
      })
      .catch(() => null)
      .finally(() => {
        refreshingPromise = null;
      });
  }
  return refreshingPromise;
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (
      error.response?.status === 401 &&
      original &&
      !original._retry &&
      !original.url?.includes('/api/auth/login') &&
      !original.url?.includes('/api/auth/register') &&
      !original.url?.includes('/api/auth/refresh')
    ) {
      original._retry = true;
      const hadAuthHeader = Boolean(original.headers?.Authorization || getAccessToken());
      const refreshed = await refreshAccessSession();
      if (refreshed?.access_token) {
        original.headers.Authorization = `Bearer ${refreshed.access_token}`;
        return api(original);
      }
      if (hadAuthHeader) {
        notifyAuthExpired();
      }
    }
    return Promise.reject(error);
  }
);

export function buildWsUrl(token: string): string {
  if (API_BASE_URL) {
    const wsBase = API_BASE_URL.replace(/^http/, 'ws');
    return `${wsBase}/ws/notifications?token=${encodeURIComponent(token)}`;
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws/notifications?token=${encodeURIComponent(token)}`;
}

const FIELD_LABELS: Record<string, string> = {
  full_name: 'Full name',
  email: 'Email address',
  mobile: 'Mobile number',
  password: 'Password',
  new_password: 'New password',
  current_password: 'Current password',
  address: 'Address',
  identifier: 'Email or mobile',
};

function formatFieldLabel(loc?: unknown[]): string {
  if (!Array.isArray(loc) || loc.length === 0) return '';
  const raw = loc.filter((part) => part !== 'body' && part !== 'query' && part !== 'path').slice(-1)[0];
  if (typeof raw !== 'string' || !raw.trim()) return '';
  if (FIELD_LABELS[raw]) return FIELD_LABELS[raw];
  return raw.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function extractApiError(err: unknown, fallback: string): string {
  const axiosErr = err as {
    code?: string;
    message?: string;
    request?: unknown;
    response?: {status?: number; data?: {detail?: unknown; message?: unknown; error?: unknown}};
  };

  const status = axiosErr?.response?.status;
  const data = axiosErr?.response?.data;
  const detail = data?.detail;

  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim();
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((entry) => {
        const item = entry as {loc?: unknown[]; msg?: string};
        const rawMsg = typeof item?.msg === 'string' ? item.msg.replace(/^Value error,\s*/i, '').trim() : '';
        if (!rawMsg) return '';
        const label = formatFieldLabel(item?.loc);
        return label && !rawMsg.toLowerCase().startsWith(label.toLowerCase()) ? `${label}: ${rawMsg}` : rawMsg;
      })
      .filter(Boolean);
    if (messages.length > 0) {
      return messages.join(' ');
    }
  }

  if (typeof data?.message === 'string' && data.message.trim()) {
    return data.message.trim();
  }
  if (typeof data?.error === 'string' && data.error.trim()) {
    return data.error.trim();
  }

  if (typeof status === 'number' && status >= 500) {
    return `Server or database error (HTTP ${status}). Verify the backend API and PostgreSQL connection.`;
  }

  if (!axiosErr?.response && (axiosErr?.request || axiosErr?.code === 'ERR_NETWORK')) {
    return 'Unable to reach the TREE GUARD server. Check that the backend API is running and CORS/proxy settings allow this origin.';
  }

  return fallback;
}

export async function downloadPrivateFile(url: string, fallbackName: string): Promise<void> {
  const res = await api.get(url, {responseType: 'blob'});
  const blobUrl = window.URL.createObjectURL(new Blob([res.data]));
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = fallbackName || 'treeguard-file';
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}

