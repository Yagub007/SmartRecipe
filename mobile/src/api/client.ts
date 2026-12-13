import { tokenStorage } from '@/auth/tokenStorage';

import { API_URL } from './config';

const API_HOST = API_URL.replace(/^https?:\/\//, '').replace(/\/api$/, '');

export class ApiError extends Error {
  status: number;
  fieldErrors: Record<string, string[]>;

  constructor(status: number, message: string, fieldErrors: Record<string, string[]> = {}) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }

  firstFieldError(field: string): string | undefined {
    return this.fieldErrors[field]?.[0];
  }
}

type Json = Record<string, unknown> | unknown[];

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: Json;
  query?: Record<string, string | number | boolean | null | undefined>;
  auth?: boolean;
  timeoutMs?: number;
}

let onSessionExpired: (() => void) | null = null;
export function setSessionExpiredHandler(handler: (() => void) | null) {
  onSessionExpired = handler;
}

let refreshInFlight: Promise<string | null> | null = null;

/** Single-flight refresh: concurrent 401s share one refresh request. */
export async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async () => {
    const refresh = await tokenStorage.getRefresh();
    if (!refresh) return null;
    try {
      const res = await fetchWithTimeout(`${API_URL}/auth/refresh/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ refresh }),
      }, 15000);
      if (!res.ok) {
        if (res.status === 400 || res.status === 401) await tokenStorage.clear();
        return null;
      }
      const data = (await res.json()) as { access: string; refresh?: string };
      tokenStorage.setAccess(data.access);
      if (data.refresh) await tokenStorage.setRefresh(data.refresh);
      return data.access;
    } catch {
      return null; // network error: keep the refresh token, let the caller surface the error
    }
  })();
  try {
    return await refreshInFlight;
  } finally {
    refreshInFlight = null;
  }
}

async function fetchWithTimeout(url: string, init: RequestInit, timeoutMs: number): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } catch (e) {
    if ((e as Error).name === 'AbortError') {
      throw new ApiError(0, 'Сервер не відповів вчасно. Спробуйте ще раз.');
    }
    throw new ApiError(0, `Не вдалося зʼєднатися з сервером ${API_HOST}. Перевірте, що бекенд запущено, а телефон у тій самій Wi-Fi мережі.`);
  } finally {
    clearTimeout(timer);
  }
}

function buildUrl(path: string, query?: RequestOptions['query']) {
  const url = `${API_URL}${path.startsWith('/') ? path : `/${path}`}`;
  if (!query) return url;
  const params = Object.entries(query)
    .filter(([, v]) => v !== undefined && v !== null && v !== '')
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
  return params.length ? `${url}?${params.join('&')}` : url;
}

async function parseError(res: Response): Promise<ApiError> {
  let detail = 'Щось пішло не так. Спробуйте пізніше.';
  let errors: Record<string, string[]> = {};
  try {
    const data = await res.json();
    if (typeof data?.detail === 'string') detail = data.detail;
    if (data?.errors && typeof data.errors === 'object') {
      errors = Object.fromEntries(
        Object.entries(data.errors as Record<string, unknown>).map(([k, v]) => [k, Array.isArray(v) ? v.map(String) : [String(v)]]),
      );
    }
  } catch {
    if (res.status >= 500) detail = 'Помилка сервера. Спробуйте пізніше.';
  }
  return new ApiError(res.status, detail, errors);
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, auth = true, timeoutMs = 20000 } = opts;
  const doFetch = (token: string | null) =>
    fetchWithTimeout(buildUrl(path, query), {
      method,
      headers: {
        Accept: 'application/json',
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(auth && token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    }, timeoutMs);

  let token = auth ? tokenStorage.getAccess() : null;
  if (auth && !token) token = await refreshAccessToken();
  let res = await doFetch(token);
  if (res.status === 401 && auth) {
    const fresh = await refreshAccessToken();
    if (fresh) {
      res = await doFetch(fresh);
    }
    if (res.status === 401) {
      onSessionExpired?.();
      throw new ApiError(401, 'Сесія завершилась. Увійдіть знову.');
    }
  }
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function isNetworkError(e: unknown): boolean {
  return e instanceof ApiError && e.status === 0;
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  return 'Щось пішло не так. Спробуйте ще раз.';
}
