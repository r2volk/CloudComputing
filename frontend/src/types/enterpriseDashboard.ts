export type EnterpriseSection =
  | 'ejecutivo'
  | 'inventario'
  | 'almacenes'
  | 'movimientos'
  | 'reportes'
  | 'trabajadores'
  | 'analitica'
  | 'alertas'
  | 'seguridad'
  | 'suscripcion';

export type EnterpriseNavGroup = 'operacion' | 'inteligencia' | 'gobierno';

export interface EnterpriseNavItem {
  id: EnterpriseSection;
  label: string;
  shortLabel: string;
  route: string;
  subtitle: string;
  group: EnterpriseNavGroup;
  adminOnly?: boolean;
}

export type EnterpriseWarehouseStatus = 'Operativo' | 'Alta ocupación' | 'En ajuste';

export interface EnterpriseWarehouse {
  id: string;
  locationKey: string;
  name: string;
  code: string;
  region: string;
  address: string;
  manager: string;
  capacity: number;
  status: EnterpriseWarehouseStatus;
  total?: number;
  disponibles?: number;
  alquiler?: number;
  mantenimiento?: number;
}

export interface BulkCsvValidationError {
  row: number;
  sku: string;
  error: string;
}

export interface BulkCsvPreviewRow {
  row: number;
  sku: string;
  qr: string;
  categoria: string;
  marca: string;
  descripcion: string;
  ubicacion: string;
  estado: string;
  precio: number;
}

export interface BulkCsvValidationResult {
  total_rows: number;
  valid_count: number;
  error_count: number;
  duplicate_count: number;
  can_commit: boolean;
  quota_exceeded: boolean;
  quota: {
    current: number;
    limit: number;
    remaining: number;
    projected: number;
  };
  errors: BulkCsvValidationError[];
  preview: BulkCsvPreviewRow[];
}

export interface EnterprisePeriodComparison {
  period: '30d' | '90d' | '180d';
  days: number;
  movements_current: number;
  movements_previous: number;
  movements_delta_pct: number | null;
  assets_added_current: number;
  assets_added_previous: number;
  value_added_current: number;
  value_added_previous: number;
  has_previous_data: boolean;
  top_warehouses: Array<{
    name: string;
    location_key: string;
    count: number;
    capacity: number;
  }>;
}

export type AlertSeverity = 'Crítica' | 'Atención' | 'Informativa';
export type AlertCategory = 'Incidencias' | 'Capacidad' | 'Suscripción' | 'Operativa';

export interface EnterpriseAlertItem {
  id: string;
  severity: AlertSeverity;
  category: AlertCategory;
  title: string;
  detail: string;
  action_route?: string | null;
  action_label?: string | null;
  is_read: boolean;
  read_by?: string | null;
  read_at?: string | null;
}

export interface EnterpriseEvolutionPoint {
  month: string;
  movements: number;
  assets_added?: number;
  availability_pct?: number | null;
  cumulative_value_pen?: number | null;
  verified_value_pen?: number | null;
  reconciled_value_pen?: number | null;
  valuation_source?: 'verified' | 'reconciled' | null;
  reconciled_legacy?: boolean;
}

export interface EnterpriseAnalyticsPayload {
  total_assets: number;
  available_assets: number;
  rented_assets: number;
  incident_assets: number;
  availability_pct: number;
  total_valuation_pen: number;
  by_category: Array<{
    category_id: string;
    category: string;
    count: number;
    available: number;
    total_value_pen: number;
  }>;
  by_status: Array<{ status: string; count: number }>;
  by_warehouse: Array<{
    code: string;
    name: string;
    region: string;
    location_key: string;
    used: number;
    available: number;
    capacity: number;
    occupancy_pct: number;
  }>;
  top_assets: Array<{
    id: string;
    sku: string;
    marca: string;
    descripcion: string;
    categoria_id: string;
    categoria: string;
    ubicacion: string;
    estado: string;
    precio: number;
  }>;
  monthly_evolution: EnterpriseEvolutionPoint[];
  has_history: boolean;
  history_complete?: boolean;
  legacy_reconciled_assets?: number;
  legacy_reconciled_value_pen?: number;
  history_notice?: string | null;
  categories: Array<{ id: string; label: string }>;
  warehouses: string[];
}

export interface EnterpriseSecurityPayload {
  company_id: string;
  isolation_mode: string;
  access_events: Array<{
    id: string;
    occurred_at: string;
    category: string;
    actor: string;
    action: string;
    detail: string;
    ip: string;
    device: string;
    result: string;
  }>;
  audit_events: Array<{
    id: string;
    fecha: string;
    usuario: string;
    modulo: string;
    accion: string;
    elemento: string;
    detalle: string;
    ip: string;
    dispositivo: string;
  }>;
  backups: {
    status: string;
    supported_in_plan: boolean;
    message: string;
    rto_target_minutes?: number;
    rpo_target_minutes?: number;
    last_backup?: {
      backup_id: string;
      created_at: string | null;
      duration_seconds: number;
      status: string;
      integrity_status: string;
      verified_at: string | null;
      size_bytes: number;
      photos_count: number;
      referenced_photos: number;
      missing_referenced_photos: number;
      sql_sha256: string;
      photos_sha256: string;
    } | null;
    last_recovery_drill?: {
      status: string;
      executed_at: string | null;
      rto_observed_seconds: number;
      rto_target_minutes: number;
      rpo_target_minutes: number;
      rpo_observed_lost_records: number;
    } | null;
    snapshots: Array<{
      backup_id: string;
      created_at: string | null;
      duration_seconds: number;
      status: string;
      integrity_status: string;
      verified_at: string | null;
      size_bytes: number;
      photos_count: number;
      referenced_photos: number;
      missing_referenced_photos: number;
      sql_sha256: string;
      photos_sha256: string;
    }>;
  };
}

export interface EnterpriseSubscriptionRevision {
  id: number;
  created_at: string | null;
  event_type: string;
  plan_id: string;
  plan_name: string;
  cycle: string;
  starts: string | null;
  expires: string | null;
  status: string;
  amount_usd: number;
  payment_reference: string;
  payment_method: string;
  payment_status: string;
  detail: string;
}
