import type { ClientPlanSpec } from '@/types/clientDashboard';
import type { EnterpriseNavItem } from '@/types/enterpriseDashboard';

export const ENTERPRISE_PLAN_SPEC: ClientPlanSpec = {
  id: 'enterprise',
  name: 'Empresarial',
  priceMonthlyUsd: 200,
  compareAtUsd: 300,
  maxUsers: 50,
  maxProducts: 15000,
  maxWarehouses: 10,
  tagline: 'Consola corporativa multi-sede con analítica ejecutiva, centro de alertas y gobierno de accesos.',
  features: [
    'Hasta 50 usuarios simultáneos con matriz de roles y permisos',
    'Hasta 15,000 productos registrados con importación y exportación masiva',
    'Hasta 10 almacenes y sedes regionales comparadas en vivo',
    'Analítica empresarial, valoración de activos y comparativa ejecutiva',
    'Centro de alertas operativas, auditoría continua y soporte prioritario',
  ],
  capabilities: {
    advancedStats: true,
    advancedReports: true,
    advancedWorkers: true,
    maxWarehouses: 10,
    pdfReports: true,
    csvExport: true,
  },
};

export const ENTERPRISE_NAV_ITEMS: EnterpriseNavItem[] = [
  {
    id: 'ejecutivo',
    label: 'Dashboard ejecutivo',
    shortLabel: 'Ejecutivo',
    route: '/empresa',
    subtitle: 'Indicadores ejecutivos, valor del inventario, distribución corporativa y pulso operativo.',
    group: 'operacion',
  },
  {
    id: 'inventario',
    label: 'Inventario',
    shortLabel: 'Inventario',
    route: '/empresa/inventario',
    subtitle: 'Catálogo completo de activos hasta 15,000 productos con operaciones masivas.',
    group: 'operacion',
  },
  {
    id: 'almacenes',
    label: 'Almacenes',
    shortLabel: 'Almacenes',
    route: '/empresa/almacenes',
    subtitle: 'Red corporativa de hasta 10 almacenes, ocupación comparativa y stock por sede.',
    group: 'operacion',
  },
  {
    id: 'movimientos',
    label: 'Movimientos',
    shortLabel: 'Movimientos',
    route: '/empresa/movimientos',
    subtitle: 'Auditoría detallada con filtros avanzados por rango de fechas, acción y módulo.',
    group: 'operacion',
  },
  {
    id: 'reportes',
    label: 'Reportes',
    shortLabel: 'Reportes',
    route: '/empresa/reportes',
    subtitle: 'Reportes operativos, exportación consolidada ejecutiva y comparativas por período.',
    group: 'inteligencia',
  },
  {
    id: 'analitica',
    label: 'Analítica empresarial',
    shortLabel: 'Analítica',
    route: '/empresa/analitica',
    subtitle: 'Valoración de activos, comparativa entre sedes, análisis por categoría y tendencias.',
    group: 'inteligencia',
  },
  {
    id: 'alertas',
    label: 'Centro de alertas',
    shortLabel: 'Alertas',
    route: '/empresa/alertas',
    subtitle: 'Incidencias técnicas, umbrales de cuota, vencimiento de plan y foco operativo.',
    group: 'inteligencia',
  },
  {
    id: 'trabajadores',
    label: 'Trabajadores',
    shortLabel: 'Equipo',
    route: '/empresa/trabajadores',
    subtitle: 'Hasta 50 cuentas empresariales, roles corporativos y matriz granular por módulo.',
    group: 'gobierno',
    adminOnly: true,
  },
  {
    id: 'seguridad',
    label: 'Seguridad y continuidad',
    shortLabel: 'Seguridad',
    route: '/empresa/seguridad',
    subtitle: 'Auditoría en vivo, gobierno de accesos y política de continuidad operativa.',
    group: 'gobierno',
    adminOnly: true,
  },
  {
    id: 'suscripcion',
    label: 'Mi suscripción',
    shortLabel: 'Suscripción',
    route: '/empresa/suscripcion',
    subtitle: 'Detalle del Plan Empresarial ($200 USD/mes), consumo de cuotas e historial.',
    group: 'gobierno',
    adminOnly: true,
  },
];

export const ENTERPRISE_LOCATION_KEYS: string[] = Array.from(
  { length: 10 },
  (_, index) => `Almacén ${index + 1}`,
);
