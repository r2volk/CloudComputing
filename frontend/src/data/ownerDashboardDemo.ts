import type { DemoOwnerSettings, OwnerNavItem } from '@/types/ownerDashboard';

export const OWNER_NAV_ITEMS: OwnerNavItem[] = [
  {
    id: 'general',
    label: 'Dashboard general',
    shortLabel: 'General',
    route: '/admin',
    subtitle: 'Indicadores reales de Stockvia, ingresos simulados y pulso de cuentas.',
  },
  {
    id: 'empresas',
    label: 'Empresas clientes',
    shortLabel: 'Empresas',
    route: '/admin/empresas',
    subtitle: 'Directorio multiempresa, consumo por cuota y control del ciclo de vida.',
  },
  {
    id: 'planes',
    label: 'Planes',
    shortLabel: 'Planes',
    route: '/admin/planes',
    subtitle: 'Catálogo comercial persistente, precios mensuales, límites operativos y beneficios.',
  },
  {
    id: 'suscripciones',
    label: 'Suscripciones',
    shortLabel: 'Suscripciones',
    route: '/admin/suscripciones',
    subtitle: 'Vigencias, renovaciones, cambios de nivel e historial de cobros simulados.',
  },
  {
    id: 'estadisticas',
    label: 'Estadísticas',
    shortLabel: 'Estadísticas',
    route: '/admin/estadisticas',
    subtitle: 'Ingresos simulados, cartera de clientes y uso real de capacidad.',
  },
  {
    id: 'seguridad',
    label: 'Seguridad',
    shortLabel: 'Seguridad',
    route: '/admin/seguridad',
    subtitle: 'Auditoría administrativa, intentos de acceso y estado real de la plataforma.',
  },
  {
    id: 'configuracion',
    label: 'Configuración',
    shortLabel: 'Ajustes',
    route: '/admin/configuracion',
    subtitle: 'Perfil del administrador de plataforma, credenciales, parámetros globales y alertas.',
  },
];

export const DEFAULT_OWNER_SETTINGS: DemoOwnerSettings = {
  platformName: 'Gestión de Inventario',
  supportEmail: 'soporte@gestioninventario.cloud',
  billingCurrency: 'USD',
  trialDays: 14,
  allowSelfSignup: true,
  enforceMfaForOwners: false,
  maintenanceBanner: false,
  notifyNewSignup: true,
  notifyPaymentFailure: true,
  notifyQuotaThreshold: true,
  notifySecurityAlerts: true,
};
