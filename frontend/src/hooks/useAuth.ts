import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ADMIN_CONFIG,
  AUTH_SESSION_STORAGE_KEY,
  AUTH_STORAGE_KEY,
  AUTH_TOKEN_STORAGE_KEY,
  REFRESH_TOKEN_STORAGE_KEY,
} from '@/config/site';
import { abortSessionRequests, apiRequest } from '@/lib/api';
import { loginErrorMessage } from '@/lib/apiErrors';
import type { AdminSection, UsuarioRol } from '@/types';

export type TenantPlanId = 'basic' | 'professional' | 'enterprise';

export interface LoginCredentials {
  usuario: string;
  password: string;
  remember: boolean;
}

export interface LoginResult {
  ok: boolean;
  error?: string;
  user?: AuthSession;
}

export interface AuthSession {
  owner?: boolean;
  id: string;
  email: string;
  usuario: string;
  nombre: string;
  rol: UsuarioRol;
  telefono: string;
  modulos: AdminSection[];
  superAdmin: boolean;
  companyId?: string;
  companyName?: string;
  planId?: TenantPlanId;
}

interface AuthResponse {
  accessToken: string;
  refreshToken: string;
  user: AuthSession;
}

interface UsageCompanyResponse {
  company?: {
    id?: string;
    name?: string;
    plan_id?: string;
  };
}

const EMPTY_SESSION: AuthSession = {
  id: '',
  email: '',
  usuario: '',
  nombre: '',
  rol: 'Administrador',
  telefono: '',
  modulos: [],
  superAdmin: false,
};

const SESSION_KEYS = [
  AUTH_STORAGE_KEY,
  AUTH_SESSION_STORAGE_KEY,
  AUTH_TOKEN_STORAGE_KEY,
  REFRESH_TOKEN_STORAGE_KEY,
];

/** Lee de localStorage o, si la sesión es solo de esta pestaña, de sessionStorage. */
function readStored(key: string): string | null {
  return window.localStorage.getItem(key) ?? window.sessionStorage.getItem(key);
}

function readSession(): AuthSession {
  try {
    const stored = readStored(AUTH_SESSION_STORAGE_KEY);
    return stored ? (JSON.parse(stored) as AuthSession) : EMPTY_SESSION;
  } catch {
    return EMPTY_SESSION;
  }
}

/** Elimina la sesión de ambos almacenes. */
function clearStoredSession() {
  for (const storage of [window.localStorage, window.sessionStorage]) {
    for (const key of SESSION_KEYS) storage.removeItem(key);
  }
}

function normalizePlanId(planId?: string): TenantPlanId | undefined {
  if (planId === 'basic' || planId === 'professional' || planId === 'enterprise') {
    return planId;
  }
  return undefined;
}

async function enrichSessionWithPlan(user: AuthSession): Promise<AuthSession> {
  if (user.owner) return user;
  try {
    const usage = await apiRequest<UsageCompanyResponse>('/saas/usage');
    if (usage.company) {
      return {
        ...user,
        companyId: usage.company.id,
        companyName: usage.company.name,
        planId: normalizePlanId(usage.company.plan_id),
      };
    }
  } catch {
    // Si no está disponible el resumen SaaS, se conserva la sesión base sin bloquear el acceso.
  }
  return user;
}

export function useAuth() {
  const [session, setSession] = useState<AuthSession>(readSession);
  const [isAuthenticated, setIsAuthenticated] = useState(
    () => Boolean(readSession().id),
  );
  const isAuthenticatedRef = useRef(isAuthenticated);
  isAuthenticatedRef.current = isAuthenticated;
  const authGenerationRef = useRef(0);

  const logout = useCallback(() => {
    const hadSession =
      isAuthenticatedRef.current || Boolean(readStored(AUTH_SESSION_STORAGE_KEY));
    isAuthenticatedRef.current = false;
    authGenerationRef.current += 1;
    // Cancela las peticiones en vuelo de la sesión saliente antes de limpiar cookies/estado.
    abortSessionRequests();
    clearStoredSession();
    setIsAuthenticated(false);
    setSession(EMPTY_SESSION);

    if (hadSession && ADMIN_CONFIG.apiUrl) {
      // Revoca la cookie HttpOnly una sola vez; si ya expiró, la sesión local se cierra igual.
      void fetch(`${ADMIN_CONFIG.apiUrl}/auth/logout`, {
        method: 'POST',
        credentials: 'include',
        keepalive: true,
      }).catch(() => undefined);
    }
  }, []);

  // Cualquier 401 de la API cierra la sesión local.
  useEffect(() => {
    window.addEventListener('inventory:unauthorized', logout);
    return () => window.removeEventListener('inventory:unauthorized', logout);
  }, [logout]);

  // Valida el token guardado contra el servidor y refresca módulos, rol y plan.
  useEffect(() => {
    if (!readStored(AUTH_SESSION_STORAGE_KEY)) return;
    const gen = authGenerationRef.current;
    apiRequest<AuthSession>('/auth/me')
      .then((user) => enrichSessionWithPlan(user))
      .then((enrichedUser) => {
        if (gen !== authGenerationRef.current) return;
        const target = window.localStorage.getItem(AUTH_SESSION_STORAGE_KEY)
          ? window.localStorage
          : window.sessionStorage;
        target.setItem(AUTH_SESSION_STORAGE_KEY, JSON.stringify(enrichedUser));
        setSession((current) => {
          const same =
            current.id === enrichedUser.id &&
            current.usuario === enrichedUser.usuario &&
            current.nombre === enrichedUser.nombre &&
            current.email === enrichedUser.email &&
            current.rol === enrichedUser.rol &&
            current.owner === enrichedUser.owner &&
            current.planId === enrichedUser.planId &&
            current.companyId === enrichedUser.companyId &&
            current.companyName === enrichedUser.companyName &&
            current.superAdmin === enrichedUser.superAdmin &&
            current.modulos.join(',') === enrichedUser.modulos.join(',');
          return same ? current : enrichedUser;
        });
        setIsAuthenticated(true);
      })
      .catch(() => {
        /* Un 401 dispara inventory:unauthorized; abortos o fallos de red no rompen sesión nueva. */
      });
  }, []);

  const authenticate = useCallback(async (credentials: LoginCredentials): Promise<LoginResult> => {
    const { usuario, password, remember } = credentials;
    if (!usuario.trim() || !password) {
      return { ok: false, error: 'Todos los campos son obligatorios.' };
    }
    if (usuario.trim().length < 2) {
      return { ok: false, error: 'El usuario debe tener al menos 2 caracteres.' };
    }
    if (password.length < 8) {
      return { ok: false, error: 'La contraseña debe tener al menos 8 caracteres.' };
    }
    if (!ADMIN_CONFIG.apiUrl) {
      return { ok: false, error: 'La URL del backend no está configurada (VITE_API_URL).' };
    }

    try {
      // Cierra cualquier petición pendiente de una sesión previa antes de autenticar otra cuenta.
      abortSessionRequests();
      authGenerationRef.current += 1;
      const loginGen = authGenerationRef.current;

      const response = await fetch(`${ADMIN_CONFIG.apiUrl}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ usuario: usuario.trim(), password }),
      });

      let payload: unknown = null;
      try {
        payload = await response.json();
      } catch {
        // La respuesta no contiene JSON.
      }

      if (!response.ok) {
        return { ok: false, error: loginErrorMessage(response.status, payload) };
      }

      const sessionPayload = payload as Partial<AuthResponse> | null;
      if (!sessionPayload?.user || !sessionPayload.accessToken || !sessionPayload.refreshToken) {
        return { ok: false, error: 'La respuesta del servidor no contiene una sesión válida.' };
      }

      const enrichedUser = await enrichSessionWithPlan(sessionPayload.user);
      if (loginGen !== authGenerationRef.current) {
        return { ok: false, error: 'La sesión cambió durante el inicio de sesión.' };
      }

      const target = remember ? window.localStorage : window.sessionStorage;
      const other = remember ? window.sessionStorage : window.localStorage;
      for (const key of SESSION_KEYS) other.removeItem(key);

      target.setItem(AUTH_STORAGE_KEY, 'true');
      target.setItem(AUTH_SESSION_STORAGE_KEY, JSON.stringify(enrichedUser));
      // Los tokens viven únicamente en cookies HttpOnly. Se eliminan restos de
      // versiones anteriores del panel.
      target.removeItem(AUTH_TOKEN_STORAGE_KEY);
      target.removeItem(REFRESH_TOKEN_STORAGE_KEY);

      isAuthenticatedRef.current = true;
      setSession(enrichedUser);
      setIsAuthenticated(true);
      return { ok: true, user: enrichedUser };
    } catch {
      return { ok: false, error: 'No se pudo conectar con el servidor. Verifica que la API esté disponible.' };
    }
  }, []);

  const updateSession = useCallback((patch: Partial<AuthSession>) => {
    setSession((prev) => {
      const next = { ...prev, ...patch };
      for (const storage of [window.localStorage, window.sessionStorage]) {
        if (storage.getItem(AUTH_SESSION_STORAGE_KEY)) {
          storage.setItem(AUTH_SESSION_STORAGE_KEY, JSON.stringify(next));
        }
      }
      return next;
    });
  }, []);

  return { isAuthenticated, session, authenticate, logout, updateSession };
}
