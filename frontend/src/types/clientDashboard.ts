export type ClientSection =
  | 'dashboard'
  | 'inventario'
  | 'almacenes'
  | 'movimientos'
  | 'reportes'
  | 'trabajadores'
  | 'suscripcion';

export type ClientPlanTier = 'basic' | 'professional';

export type PreviewPlanMode = 'real' | ClientPlanTier;

export type PreviewRoleMode = 'real' | 'admin' | 'worker';

export interface ClientPlanCapabilities {
  advancedStats: boolean;
  advancedReports: boolean;
  advancedWorkers: boolean;
  maxWarehouses: number;
  pdfReports: boolean;
  csvExport: boolean;
}

export interface ClientPlanSpec {
  id: ClientPlanTier | 'enterprise';
  name: string;
  priceMonthlyUsd: number;
  compareAtUsd: number;
  maxUsers: number;
  maxProducts: number;
  maxWarehouses: number;
  tagline: string;
  features: string[];
  capabilities: ClientPlanCapabilities;
}

export interface ClientNavItem {
  id: ClientSection;
  label: string;
  shortLabel: string;
  route: string;
  subtitle: string;
  adminOnly?: boolean;
}

export interface SaasUsagePayload {
  company?: {
    id: string;
    name: string;
    active?: boolean;
    plan_id: string;
    cycle?: string;
    starts?: string;
    expires?: string;
    status?: string;
  };
  plan?: {
    id: string;
    name: string;
    tagline?: string;
    price_monthly_usd?: number;
    compare_at_usd?: number;
    users: number;
    products: number;
    warehouses: number;
    benefits?: string[];
  };
  capabilities?: {
    advanced_stats?: boolean;
    advanced_reports?: boolean;
    pdf_reports?: boolean;
    csv_export?: boolean;
    advanced_workers?: boolean;
  };
  limits?: {
    users?: number;
    products?: number;
    warehouses?: number;
  };
  used?: {
    users?: number;
    products?: number;
    warehouses?: number;
  };
}

export type WarehouseStatus = 'Operativo' | 'Alta ocupación' | 'En ajuste';

export interface DemoWarehouse {
  id: string;
  locationKey: string;
  name: string;
  code: string;
  address: string;
  manager: string;
  capacity: number;
  status: WarehouseStatus;
  total?: number;
  disponibles?: number;
  alquiler?: number;
  mantenimiento?: number;
}

export interface DemoMonthlyTrendPoint {
  month: string;
  movements: number;
  availabilityPct: number;
}
