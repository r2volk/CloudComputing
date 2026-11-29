import { PLATFORM_ADMIN_LABEL } from '@/config/site';
import type { AuthSession } from '@/hooks/useAuth';

export type DashboardRoute = '/admin' | '/app' | '/empresa';

export function resolveDashboardRoute(session: AuthSession): DashboardRoute {
  if (session.owner) {
    return '/admin';
  }
  if (session.planId === 'enterprise') {
    return '/empresa';
  }
  return '/app';
}

export function describeSessionTarget(session: AuthSession): {
  badge: string;
  destinationLabel: string;
  route: DashboardRoute;
} {
  const route = resolveDashboardRoute(session);
  if (route === '/admin') {
    return {
      badge: PLATFORM_ADMIN_LABEL,
      destinationLabel: 'Panel de administración de Stockvia',
      route,
    };
  }
  if (route === '/empresa') {
    return {
      badge: session.companyName ? `${session.companyName} · Empresarial` : 'Plan Empresarial',
      destinationLabel: 'Dashboard empresarial',
      route,
    };
  }
  const planLabel = session.planId === 'professional' ? 'Profesional' : 'Básico';
  return {
    badge: session.companyName ? `${session.companyName} · ${planLabel}` : `Plan ${planLabel}`,
    destinationLabel: 'Dashboard de empresa',
    route,
  };
}
