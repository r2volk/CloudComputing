export type OwnerSection =
  | 'general'
  | 'empresas'
  | 'planes'
  | 'suscripciones'
  | 'estadisticas'
  | 'seguridad'
  | 'configuracion';

export type PlanId = 'basic' | 'professional' | 'enterprise';

export type CompanyStatus = 'Activa' | 'Suspendida' | 'En prueba';

export type SubscriptionStatus = 'Activa' | 'Vencida' | 'Suspendida';

export interface OwnerNavItem {
  id: OwnerSection;
  label: string;
  shortLabel: string;
  route: string;
  subtitle: string;
}

export interface DemoPlanConfig {
  id: PlanId;
  name: string;
  tagline: string;
  priceMonthlyUsd: number;
  compareAtUsd: number;
  maxUsers: number;
  maxProducts: number;
  maxWarehouses: number;
  popular?: boolean;
  benefits: string[];
}

export interface DemoCompany {
  id: string;
  name: string;
  code: string;
  adminName: string;
  adminEmail: string;
  adminUsername?: string;
  planId: PlanId;
  cycle: 'monthly' | 'annual';
  rawStatus: string;
  rawActive: boolean;
  status: CompanyStatus;
  subscriptionStatus: SubscriptionStatus;
  registeredAt: string;
  contractedAt: string;
  expiresAt: string;
  autoRenew: boolean;
  usersUsed: number;
  productsUsed: number;
  warehousesUsed: number;
}

export interface DemoSubscriptionEvent {
  id: string;
  companyName: string;
  companyCode: string;
  type: 'Renovación' | 'Cambio de plan' | 'Alta inicial' | 'Suspensión' | 'Reactivación' | 'Actualización' | string;
  detail: string;
  date: string;
  amountUsd?: number;
}

export interface DemoSimulatedPayment {
  id: string;
  reference: string;
  companyName: string;
  companyCode: string;
  planName: string;
  amountUsd: number;
  date: string;
  method: string;
  status: 'Aprobado (simulado)' | 'Pendiente' | 'Rechazado (simulado)' | string;
}

export interface DemoMonthlyMetric {
  month: string;
  mrrUsd: number | null;
  mrrKnownUsd?: number;
  mrrComplete?: boolean;
  legacyMissingCount?: number;
  companiesTotal: number;
  newCompanies: number;
  churned: number;
}

export interface DemoAccessAttempt {
  id: string;
  timestamp: string;
  actor: string;
  scope: 'Propietario SaaS' | 'Portal Empresarial' | string;
  companyCode: string;
  ip: string;
  location: string;
  result: 'Exitoso' | 'Bloqueado' | 'Contraseña inválida' | string;
}

export interface DemoAdminAudit {
  id: string;
  timestamp: string;
  actor: string;
  action: string;
  detail?: string;
  target: string;
  category: 'Empresas' | 'Planes' | 'Suscripciones' | 'Seguridad' | 'Configuración' | string;
}

export interface OwnerRuntimeStatus {
  apiStatus: string;
  databaseBackend: string;
  databaseConnected: boolean;
  companiesTotal: number;
  tenantsReachable: number;
  eventsCount: number;
  backupsSupported: boolean;
}

export interface OwnerStatsSummary {
  companies: number;
  active: number;
  suspended: number;
  activeSubscriptions: number;
  expiredSubscriptions: number;
  suspendedSubscriptions: number;
  users: number;
  products: number;
  warehouses: number;
  mrrUsd: number;
  arrUsd: number;
  arpuUsd: number;
  historicalMrrComplete?: boolean;
  legacyMrrMissingMonths?: string[];
  monthlySeries: DemoMonthlyMetric[];
}

export interface DemoActivityItem {
  id: string;
  title: string;
  detail: string;
  timeAgo: string;
  tone: 'info' | 'success' | 'warning';
}

export interface DemoOwnerSettings {
  platformName: string;
  supportEmail: string;
  billingCurrency: 'USD';
  trialDays: number;
  allowSelfSignup: boolean;
  enforceMfaForOwners: boolean;
  maintenanceBanner: boolean;
  notifyNewSignup: boolean;
  notifyPaymentFailure: boolean;
  notifyQuotaThreshold: boolean;
  notifySecurityAlerts: boolean;
}

export type ContactInquiryStatus = 'new' | 'reviewed' | 'contacted' | 'archived';

export interface OwnerContactInquiry {
  id: number;
  reference: string;
  createdAt: string | null;
  name: string;
  company: string;
  email: string;
  planId: string;
  planName: string;
  message: string;
  status: ContactInquiryStatus;
  ownerNotes: string;
}

export interface OwnerBackupRun {
  id: string;
  startedAt: string | null;
  finishedAt: string | null;
  durationSeconds: number;
  triggerType: string;
  actor: string;
  backendType: string;
  status: string;
  integrityStatus: string;
  verifiedAt: string | null;
  totalSizeBytes: number;
  databasesCount: number;
  photosCount: number;
  manifestSha256: string;
  databasesIncluded: string[];
}

export interface OwnerRecoveryDrill {
  id: string;
  executedAt: string | null;
  backupId: string;
  environment: string;
  status: string;
  backupDurationSeconds: number;
  restoreDurationSeconds: number;
  rtoObservedSeconds: number;
  rtoTargetMinutes: number;
  rpoTargetMinutes: number;
  rpoObservedLostRecords: number;
  companiesRestored: number;
  photosRestored: number;
  verifiedSql: boolean;
  verifiedApi: boolean;
  verifiedUi: boolean;
  notes: string;
}

export interface OwnerBackupOverview {
  supported: boolean;
  restorePolicy: string;
  retentionPolicy: {
    keepCount: number;
    keepDays: number;
  };
  rtoTargetMinutes: number;
  rpoTargetMinutes: number;
  lastBackup: OwnerBackupRun | null;
  lastSuccessfulBackup: OwnerBackupRun | null;
  history: OwnerBackupRun[];
  lastRecoveryDrill: OwnerRecoveryDrill | null;
}
