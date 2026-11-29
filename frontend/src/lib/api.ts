import {
  ADMIN_CONFIG,
  AUTH_TOKEN_STORAGE_KEY,
  REFRESH_TOKEN_STORAGE_KEY,
} from '@/config/site';
import { extractApiErrorMessage } from './apiErrors';

export { extractApiErrorMessage } from './apiErrors';

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

type RefreshResult = { token: string } | { error: 'unauthenticated' | 'network' | 'aborted' };

let refreshPromise: Promise<RefreshResult> | null = null;
let sessionAbortController = new AbortController();
let sessionEpoch = 0;

/** Cancela todas las peticiones en vuelo pertenecientes a la sesión anterior. */
export function abortSessionRequests(): void {
  sessionEpoch += 1;
  refreshPromise = null;
  sessionAbortController.abort(createAbortError());
  sessionAbortController = new AbortController();
}

export function isAbortError(error: unknown): boolean {
  if (
    (error instanceof DOMException && error.name === 'AbortError') ||
    (error instanceof Error && error.name === 'AbortError')
  ) {
    return true;
  }
  const message =
    typeof error === 'string'
      ? error
      : error && typeof error === 'object' && 'message' in error && typeof error.message === 'string'
        ? error.message
        : '';
  const normalized = message.toLowerCase();
  return normalized.includes('signal is aborted') || normalized.includes('aborterror') || normalized.includes('cancelada por cambio de sesión');
}

function createAbortError(): DOMException {
  return new DOMException('La petición fue cancelada por cambio de sesión.', 'AbortError');
}

function combineSignals(sessionSignal: AbortSignal, externalSignal?: AbortSignal | null): AbortSignal {
  if (!externalSignal) return sessionSignal;
  if (typeof AbortSignal !== 'undefined' && typeof AbortSignal.any === 'function') {
    return AbortSignal.any([sessionSignal, externalSignal]);
  }
  const merged = new AbortController();
  const forward = () => merged.abort();
  if (sessionSignal.aborted || externalSignal.aborted) {
    merged.abort();
  } else {
    sessionSignal.addEventListener('abort', forward, { once: true });
    externalSignal.addEventListener('abort', forward, { once: true });
  }
  return merged.signal;
}

function readTokenWithStorage(key: string): { token: string; storage: Storage } | null {
  const local = window.localStorage.getItem(key);
  if (local) return { token: local, storage: window.localStorage };
  const session = window.sessionStorage.getItem(key);
  if (session) return { token: session, storage: window.sessionStorage };
  return null;
}

function clearAuthTokens() {
  for (const storage of [window.localStorage, window.sessionStorage]) {
    storage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    storage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
  }
}

function dispatchUnauthorized() {
  window.dispatchEvent(new Event('inventory:unauthorized'));
}

/**
 * Renueva el access token usando el refresh token guardado.
 * Varias peticiones que reciban 401 a la vez comparten la misma renovación.
 */
async function refreshAccessToken(epoch: number): Promise<RefreshResult> {
  if (refreshPromise) return refreshPromise;
  const signal = sessionAbortController.signal;

  refreshPromise = (async (): Promise<RefreshResult> => {
    try {
      const response = await fetch(`${ADMIN_CONFIG.apiUrl}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({}),
        signal,
      });
      if (epoch !== sessionEpoch || signal.aborted) {
        return { error: 'aborted' };
      }
      if (!response.ok) {
        clearAuthTokens();
        return { error: 'unauthenticated' };
      }

      const payload = (await response.json()) as {
        accessToken?: string;
        refreshToken?: string;
      };
      if (epoch !== sessionEpoch || signal.aborted) {
        return { error: 'aborted' };
      }
      if (!payload.accessToken) {
        clearAuthTokens();
        return { error: 'unauthenticated' };
      }

      return { token: payload.accessToken };
    } catch (error) {
      if (epoch !== sessionEpoch || isAbortError(error)) {
        return { error: 'aborted' };
      }
      // Error de red: no se cierra la sesión; la siguiente petición reintenta.
      return { error: 'network' };
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  return request<T>(path, init, true);
}

/** Descarga un archivo binario (por ejemplo un PDF) usando la sesión actual. */
export async function apiDownload(path: string, filename: string, init: RequestInit = {}): Promise<void> {
  return download(path, filename, init, true);
}

async function download(path: string, filename: string, init: RequestInit, canRefresh: boolean): Promise<void> {
  if (!ADMIN_CONFIG.apiUrl) throw new Error('VITE_API_URL no está configurada.');

  const epoch = sessionEpoch;
  const signal = combineSignals(sessionAbortController.signal, init.signal);
  const token = readTokenWithStorage(AUTH_TOKEN_STORAGE_KEY)?.token ?? null;
  const headers = new Headers(init.headers);
  if (token) headers.set('Authorization', `Bearer ${token}`);

  const response = await fetch(`${ADMIN_CONFIG.apiUrl}${path}`, {
    ...init,
    headers,
    credentials: 'include',
    signal,
  });
  if (epoch !== sessionEpoch) throw createAbortError();

  if (response.status === 401) {
    if (canRefresh) {
      const refreshed = await refreshAccessToken(epoch);
      if (epoch !== sessionEpoch || ('error' in refreshed && refreshed.error === 'aborted')) {
        throw createAbortError();
      }
      if ('token' in refreshed) return download(path, filename, init, false);
      if (refreshed.error === 'unauthenticated') dispatchUnauthorized();
    } else {
      dispatchUnauthorized();
    }
  }

  if (!response.ok) {
    let message = `Error ${response.status}`;
    try {
      message = extractApiErrorMessage(await response.json(), message);
    } catch {
      // La respuesta no contiene JSON.
    }
    throw new ApiError(message, response.status);
  }

  const blob = await response.blob();
  if (epoch !== sessionEpoch) throw createAbortError();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

async function request<T>(path: string, init: RequestInit, canRefresh: boolean): Promise<T> {
  if (!ADMIN_CONFIG.apiUrl) throw new Error('VITE_API_URL no está configurada.');

  const epoch = sessionEpoch;
  const signal = combineSignals(sessionAbortController.signal, init.signal);
  const token = readTokenWithStorage(AUTH_TOKEN_STORAGE_KEY)?.token ?? null;
  const headers = new Headers(init.headers);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json');

  const response = await fetch(`${ADMIN_CONFIG.apiUrl}${path}`, {
    ...init,
    headers,
    credentials: 'include',
    signal,
  });
  if (epoch !== sessionEpoch) throw createAbortError();

  if (response.status === 401) {
    if (canRefresh) {
      const refreshed = await refreshAccessToken(epoch);
      if (epoch !== sessionEpoch || ('error' in refreshed && refreshed.error === 'aborted')) {
        throw createAbortError();
      }
      if ('token' in refreshed) return request<T>(path, init, false);
      if (refreshed.error === 'unauthenticated') dispatchUnauthorized();
      // Si falló la red, se conserva la sesión y se informa el 401 original.
    } else {
      dispatchUnauthorized();
    }
  }

  if (!response.ok) {
    const fallback =
      response.status === 401
        ? 'Sesión inválida o vencida'
        : response.status === 403
          ? 'No tienes permisos para esta acción'
          : `Error ${response.status}`;
    let message = fallback;
    try {
      message = extractApiErrorMessage(await response.json(), fallback);
    } catch {
      // La respuesta no contiene JSON.
    }
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  const data = (await response.json()) as T;
  if (epoch !== sessionEpoch) throw createAbortError();
  return data;
}
