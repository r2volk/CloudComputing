import { PLATFORM_ADMIN_LABEL, STOCKVIA } from '@/config/site';
import { apiRequest } from '@/lib/api';
import type {
  CompanyStatus,
  ContactInquiryStatus,
  DemoAccessAttempt,
  DemoAdminAudit,
  DemoCompany,
  DemoOwnerSettings,
  DemoPlanConfig,
  DemoSimulatedPayment,
  DemoSubscriptionEvent,
  OwnerBackupOverview,
  OwnerBackupRun,
  OwnerContactInquiry,
  OwnerRecoveryDrill,
  OwnerRuntimeStatus,
  OwnerStatsSummary,
  PlanId,
  SubscriptionStatus,
} from '@/types/ownerDashboard';

interface PlanApiDto {
  id: string;
  name: string;
  tagline?: string;
  price_monthly_usd: number;
  compare_at_usd?: number;
  users: number;
  products: number;
  warehouses: number;
  popular?: boolean;
  benefits?: string[];
}

interface CompanyApiDto {
  id: string;
  name: string;
  active: boolean;
  plan_id: string;
  cycle: string;
  starts: string;
  expires: string;
  status: string;
  created_at?: string;
  admin_name?: string;
  admin_email?: string;
  admin_username?: string;
  users_used?: number;
  products_used?: number;
  warehouses_used?: number;
}

interface SubscriptionsApiDto {
  events: Array<{
    id: string;
    company_id: string;
    company_name: string;
    type: string;
    detail: string;
    date: string;
    amount_usd: number | null;
  }>;
  payments: Array<{
    id: string;
    reference: string;
    company_id: string;
    company_name: string;
    plan_name: string;
    amount_usd: number;
    date: string;
    method: string;
    status: string;
  }>;
}

interface StatsApiDto {
  companies: number;
  active: number;
  suspended: number;
  active_subscriptions: number;
  expired_subscriptions: number;
  suspended_subscriptions: number;
  users: number;
  products: number;
  warehouses: number;
  mrr_usd: number;
  arr_usd: number;
  arpu_usd: number;
  monthly_series: Array<{
    month: string;
    mrr_usd: number | null;
    mrr_known_usd?: number;
    mrr_complete?: boolean;
    legacy_missing_count?: number;
    companies_total: number;
    new_companies: number;
    churned: number;
  }>;
  historical_mrr_complete?: boolean;
  legacy_mrr_missing_months?: string[];
}

interface BackupRunApiDto {
  id: string;
  started_at: string | null;
  finished_at: string | null;
  duration_seconds: number;
  trigger_type: string;
  actor: string;
  backend_type: string;
  status: string;
  integrity_status: string;
  verified_at: string | null;
  total_size_bytes: number;
  databases_count: number;
  photos_count: number;
  manifest_sha256: string;
  databases_included: string[];
}

interface RecoveryDrillApiDto {
  id: string;
  executed_at: string | null;
  backup_id: string;
  environment: string;
  status: string;
  backup_duration_seconds: number;
  restore_duration_seconds: number;
  rto_observed_seconds: number;
  rto_target_minutes: number;
  rpo_target_minutes: number;
  rpo_observed_lost_records: number;
  companies_restored: number;
  photos_restored: number;
  verified_sql: boolean;
  verified_api: boolean;
  verified_ui: boolean;
  notes: string;
}

interface SecurityApiDto {
  access_logs: Array<{
    id: string;
    timestamp: string;
    actor: string;
    scope: string;
    company_code: string;
    ip: string;
    device: string;
    result: string;
  }>;
  audit_logs: Array<{
    id: string;
    timestamp: string;
    actor: string;
    action: string;
    detail?: string;
    target: string;
    category: string;
  }>;
  runtime_status: {
    api_status: string;
    database_backend: string;
    database_connected: boolean;
    companies_total: number;
    tenants_reachable: number;
    events_count: number;
    backups_supported: boolean;
  };
  backups?: {
    supported: boolean;
    restore_policy: string;
    retention_policy: { keep_count: number; keep_days: number };
    rto_target_minutes: number;
    rpo_target_minutes: number;
    last_backup: BackupRunApiDto | null;
    last_successful_backup: BackupRunApiDto | null;
    history: BackupRunApiDto[];
    last_recovery_drill: RecoveryDrillApiDto | null;
  };
}

interface SettingsApiDto {
  platform_name: string;
  support_email: string;
  billing_currency: 'USD';
  trial_days: number;
  allow_self_signup: boolean;
  enforce_mfa_for_owners: boolean;
  maintenance_banner: boolean;
  notify_new_signup: boolean;
  notify_payment_failure: boolean;
  notify_quota_threshold: boolean;
  notify_security_alerts: boolean;
}

interface ContactInquiryApiDto {
  id: number;
  reference: string;
  created_at: string | null;
  name: string;
  company: string;
  email: string;
  plan_id: string;
  plan_name: string;
  message: string;
  status: string;
  owner_notes: string;
}

export interface OwnerDashboardSnapshot {
  plans: DemoPlanConfig[];
  companies: DemoCompany[];
  events: DemoSubscriptionEvent[];
  payments: DemoSimulatedPayment[];
  stats: OwnerStatsSummary;
  accessLogs: DemoAccessAttempt[];
  auditLogs: DemoAdminAudit[];
  runtimeStatus: OwnerRuntimeStatus;
  backups: OwnerBackupOverview;
  settings: DemoOwnerSettings;
  contactInquiries: OwnerContactInquiry[];
}

function mapBackupRun(dto: BackupRunApiDto): OwnerBackupRun {
  return {
    id: dto.id,
    startedAt: dto.started_at,
    finishedAt: dto.finished_at,
    durationSeconds: dto.duration_seconds,
    triggerType: dto.trigger_type,
    actor: dto.actor,
    backendType: dto.backend_type,
    status: dto.status,
    integrityStatus: dto.integrity_status,
    verifiedAt: dto.verified_at,
    totalSizeBytes: dto.total_size_bytes,
    databasesCount: dto.databases_count,
    photosCount: dto.photos_count,
    manifestSha256: dto.manifest_sha256,
    databasesIncluded: dto.databases_included ?? [],
  };
}

function mapRecoveryDrill(dto: RecoveryDrillApiDto | null): OwnerRecoveryDrill | null {
  if (!dto) return null;
  return {
    id: dto.id,
    executedAt: dto.executed_at,
    backupId: dto.backup_id,
    environment: dto.environment,
    status: dto.status,
    backupDurationSeconds: dto.backup_duration_seconds,
    restoreDurationSeconds: dto.restore_duration_seconds,
    rtoObservedSeconds: dto.rto_observed_seconds,
    rtoTargetMinutes: dto.rto_target_minutes,
    rpoTargetMinutes: dto.rpo_target_minutes,
    rpoObservedLostRecords: dto.rpo_observed_lost_records,
    companiesRestored: dto.companies_restored,
    photosRestored: dto.photos_restored,
    verifiedSql: dto.verified_sql,
    verifiedApi: dto.verified_api,
    verifiedUi: dto.verified_ui,
    notes: dto.notes,
  };
}

function mapBackupOverview(dto: SecurityApiDto['backups']): OwnerBackupOverview {
  return {
    supported: dto?.supported ?? true,
    restorePolicy:
      dto?.restore_policy ??
      'CLI administrativa controlada en entorno aislado (sin restauración destructiva en dashboard)',
    retentionPolicy: {
      keepCount: dto?.retention_policy?.keep_count ?? 14,
      keepDays: dto?.retention_policy?.keep_days ?? 30,
    },
    rtoTargetMinutes: dto?.rto_target_minutes ?? 15,
    rpoTargetMinutes: dto?.rpo_target_minutes ?? 60,
    lastBackup: dto?.last_backup ? mapBackupRun(dto.last_backup) : null,
    lastSuccessfulBackup: dto?.last_successful_backup ? mapBackupRun(dto.last_successful_backup) : null,
    history: (dto?.history ?? []).map(mapBackupRun),
    lastRecoveryDrill: mapRecoveryDrill(dto?.last_recovery_drill ?? null),
  };
}

export async function triggerOwnerBackup(): Promise<{ backup_id: string; verified: boolean }> {
  return apiRequest('/saas/backups/run', { method: 'POST' });
}

export async function verifyOwnerBackup(
  backupId: string,
): Promise<{ backup_id: string; verified: boolean; integrity_status: string }> {
  return apiRequest(`/saas/backups/${encodeURIComponent(backupId)}/verify`, { method: 'POST' });
}

function normalizePlanId(value: string): PlanId {
  if (value === 'professional' || value === 'enterprise') return value;
  return 'basic';
}

function deriveCompanyStatuses(c: CompanyApiDto): {
  status: CompanyStatus;
  subscriptionStatus: SubscriptionStatus;
} {
  const todayIso = new Date().toISOString().slice(0, 10);
  const suspended = !c.active || c.status === 'suspended' || c.status === 'cancelled';
  if (suspended) {
    return { status: 'Suspendida', subscriptionStatus: 'Suspendida' };
  }
  const expired = c.status === 'expired' || (Boolean(c.expires) && c.expires < todayIso);
  if (expired) {
    return { status: 'Activa', subscriptionStatus: 'Vencida' };
  }
  return { status: 'Activa', subscriptionStatus: 'Activa' };
}

function mapPlan(p: PlanApiDto): DemoPlanConfig {
  return {
    id: normalizePlanId(p.id),
    name: p.name,
    tagline: p.tagline ?? '',
    priceMonthlyUsd: p.price_monthly_usd ?? 0,
    compareAtUsd: p.compare_at_usd ?? 0,
    maxUsers: p.users,
    maxProducts: p.products,
    maxWarehouses: p.warehouses,
    popular: Boolean(p.popular),
    benefits: Array.isArray(p.benefits) ? p.benefits : [],
  };
}

function mapCompany(c: CompanyApiDto): DemoCompany {
  const { status, subscriptionStatus } = deriveCompanyStatuses(c);
  return {
    id: c.id,
    name: c.name,
    code: c.id,
    adminName: c.admin_name || 'Administrador principal',
    adminEmail: c.admin_email || '',
    adminUsername: c.admin_username || '',
    planId: normalizePlanId(c.plan_id),
    cycle: c.cycle === 'annual' ? 'annual' : 'monthly',
    rawStatus: c.status,
    rawActive: Boolean(c.active),
    status,
    subscriptionStatus,
    registeredAt: c.created_at || c.starts,
    contractedAt: c.starts,
    expiresAt: c.expires,
    autoRenew: c.active && c.status === 'active',
    usersUsed: c.users_used ?? 0,
    productsUsed: c.products_used ?? 0,
    warehousesUsed: c.warehouses_used ?? 0,
  };
}

function platformDisplayText(text: string): string {
  return text
    .replace(/propietario SaaS/gi, (label) =>
      label.startsWith('P') ? PLATFORM_ADMIN_LABEL : PLATFORM_ADMIN_LABEL.toLowerCase(),
    )
    .replace(/Simulación SaaS/g, `Simulación ${STOCKVIA.name}`)
    .replace(/Consola Propietario/g, 'Consola de administración');
}

function mapSettings(s: SettingsApiDto): DemoOwnerSettings {
  return {
    platformName: s.platform_name,
    supportEmail: s.support_email,
    billingCurrency: s.billing_currency || 'USD',
    trialDays: s.trial_days,
    allowSelfSignup: Boolean(s.allow_self_signup),
    enforceMfaForOwners: Boolean(s.enforce_mfa_for_owners),
    maintenanceBanner: Boolean(s.maintenance_banner),
    notifyNewSignup: Boolean(s.notify_new_signup),
    notifyPaymentFailure: Boolean(s.notify_payment_failure),
    notifyQuotaThreshold: Boolean(s.notify_quota_threshold),
    notifySecurityAlerts: Boolean(s.notify_security_alerts),
  };
}

function mapInquiry(dto: ContactInquiryApiDto): OwnerContactInquiry {
  const validStatus: ContactInquiryStatus =
    dto.status === 'reviewed' || dto.status === 'contacted' || dto.status === 'archived'
      ? dto.status
      : 'new';
  return {
    id: dto.id,
    reference: dto.reference,
    createdAt: dto.created_at,
    name: dto.name,
    company: dto.company,
    email: dto.email,
    planId: dto.plan_id,
    planName: dto.plan_name,
    message: dto.message,
    status: validStatus,
    ownerNotes: dto.owner_notes || '',
  };
}

export async function fetchOwnerDashboardSnapshot(): Promise<OwnerDashboardSnapshot> {
  const [plansDto, companiesDto, subsDto, statsDto, securityDto, settingsDto, inquiriesDto] =
    await Promise.all([
      apiRequest<PlanApiDto[]>('/saas/plans'),
      apiRequest<CompanyApiDto[]>('/saas/companies'),
      apiRequest<SubscriptionsApiDto>('/saas/subscriptions'),
      apiRequest<StatsApiDto>('/saas/stats'),
      apiRequest<SecurityApiDto>('/saas/security'),
      apiRequest<SettingsApiDto>('/saas/settings'),
      apiRequest<ContactInquiryApiDto[]>('/saas/contact-inquiries').catch(() => [] as ContactInquiryApiDto[]),
    ]);

  return {
    plans: plansDto.map(mapPlan),
    companies: companiesDto.map(mapCompany),
    events: subsDto.events.map((evt) => ({
      id: evt.id,
      companyName: evt.company_name,
      companyCode: evt.company_id,
      type: evt.type,
      detail: platformDisplayText(evt.detail),
      date: evt.date,
      amountUsd: evt.amount_usd ?? undefined,
    })),
    payments: subsDto.payments.map((pay) => ({
      id: pay.id,
      reference: pay.reference,
      companyName: pay.company_name,
      companyCode: pay.company_id,
      planName: pay.plan_name,
      amountUsd: pay.amount_usd,
      date: pay.date,
      method: platformDisplayText(pay.method),
      status: pay.status,
    })),
    stats: {
      companies: statsDto.companies,
      active: statsDto.active,
      suspended: statsDto.suspended,
      activeSubscriptions: statsDto.active_subscriptions,
      expiredSubscriptions: statsDto.expired_subscriptions,
      suspendedSubscriptions: statsDto.suspended_subscriptions,
      users: statsDto.users,
      products: statsDto.products,
      warehouses: statsDto.warehouses,
      mrrUsd: statsDto.mrr_usd,
      arrUsd: statsDto.arr_usd,
      arpuUsd: statsDto.arpu_usd,
      historicalMrrComplete: statsDto.historical_mrr_complete ?? true,
      legacyMrrMissingMonths: statsDto.legacy_mrr_missing_months ?? [],
      monthlySeries: (statsDto.monthly_series ?? []).map((item) => ({
        month: item.month,
        mrrUsd: item.mrr_usd,
        mrrKnownUsd: item.mrr_known_usd,
        mrrComplete: item.mrr_complete ?? item.mrr_usd !== null,
        legacyMissingCount: item.legacy_missing_count ?? 0,
        companiesTotal: item.companies_total,
        newCompanies: item.new_companies,
        churned: item.churned,
      })),
    },
    accessLogs: securityDto.access_logs.map((entry) => ({
      id: entry.id,
      timestamp: entry.timestamp,
      actor: entry.actor,
      scope: platformDisplayText(entry.scope),
      companyCode: entry.company_code,
      ip: entry.ip,
      location: entry.device || 'Navegador',
      result: entry.result,
    })),
    auditLogs: securityDto.audit_logs.map((item) => ({
      id: item.id,
      timestamp: item.timestamp,
      actor: item.actor === 'Propietario SaaS' ? PLATFORM_ADMIN_LABEL : item.actor,
      action: item.action,
      detail: item.detail === undefined ? undefined : platformDisplayText(item.detail),
      target: item.target,
      category: item.category,
    })),
    runtimeStatus: {
      apiStatus: securityDto.runtime_status.api_status,
      databaseBackend: securityDto.runtime_status.database_backend,
      databaseConnected: securityDto.runtime_status.database_connected,
      companiesTotal: securityDto.runtime_status.companies_total,
      tenantsReachable: securityDto.runtime_status.tenants_reachable,
      eventsCount: securityDto.runtime_status.events_count,
      backupsSupported: securityDto.runtime_status.backups_supported,
    },
    backups: mapBackupOverview(securityDto.backups),
    settings: mapSettings(settingsDto),
    contactInquiries: inquiriesDto.map(mapInquiry),
  };
}

export async function updateOwnerContactInquiry(
  inquiryId: number,
  payload: { status: ContactInquiryStatus; ownerNotes?: string },
): Promise<OwnerContactInquiry> {
  const dto = await apiRequest<ContactInquiryApiDto>(`/saas/contact-inquiries/${inquiryId}`, {
    method: 'PATCH',
    body: JSON.stringify({
      status: payload.status,
      owner_notes: payload.ownerNotes ?? '',
    }),
  });
  return mapInquiry(dto);
}

export async function createOwnerCompany(payload: {
  id: string;
  name: string;
  plan_id: PlanId;
  admin: string;
  admin_full_name: string;
  email: string;
  password: string;
  status: 'active' | 'suspended';
}): Promise<DemoCompany> {
  const dto = await apiRequest<CompanyApiDto>('/saas/companies', {
    method: 'POST',
    body: JSON.stringify({
      ...payload,
      active: payload.status === 'active',
      cycle: 'monthly',
    }),
  });
  return mapCompany(dto);
}

export async function updateOwnerCompany(
  companyId: string,
  payload: {
    name: string;
    active: boolean;
    plan_id: PlanId;
    cycle: 'monthly' | 'annual';
    starts: string;
    expires: string;
    status: 'active' | 'suspended' | 'cancelled' | 'expired';
    admin_name?: string;
    admin_email?: string;
    event_type?: string;
    event_detail?: string;
    simulate_payment?: boolean;
    payment_method?: string;
  },
): Promise<DemoCompany> {
  const dto = await apiRequest<CompanyApiDto>(`/saas/companies/${encodeURIComponent(companyId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
  return mapCompany(dto);
}

export async function saveOwnerPlan(plan: DemoPlanConfig): Promise<void> {
  await apiRequest<{ ok: boolean }>(`/saas/plans/${encodeURIComponent(plan.id)}`, {
    method: 'PUT',
    body: JSON.stringify({
      name: plan.name,
      price_monthly_usd: plan.priceMonthlyUsd,
      compare_at_usd: plan.compareAtUsd,
      tagline: plan.tagline,
      popular: Boolean(plan.popular),
      benefits: plan.benefits,
      users: plan.maxUsers,
      products: plan.maxProducts,
      warehouses: plan.maxWarehouses,
    }),
  });
}

export async function saveOwnerSettings(settings: DemoOwnerSettings): Promise<DemoOwnerSettings> {
  const dto = await apiRequest<SettingsApiDto>('/saas/settings', {
    method: 'PUT',
    body: JSON.stringify({
      platform_name: settings.platformName,
      support_email: settings.supportEmail,
      billing_currency: settings.billingCurrency,
      trial_days: settings.trialDays,
      allow_self_signup: settings.allowSelfSignup,
      enforce_mfa_for_owners: settings.enforceMfaForOwners,
      maintenance_banner: settings.maintenanceBanner,
      notify_new_signup: settings.notifyNewSignup,
      notify_payment_failure: settings.notifyPaymentFailure,
      notify_quota_threshold: settings.notifyQuotaThreshold,
      notify_security_alerts: settings.notifySecurityAlerts,
    }),
  });
  return mapSettings(dto);
}

export async function saveOwnerProfile(payload: {
  nombre: string;
  email: string;
}): Promise<{ nombre: string; email: string; usuario: string; rol: string }> {
  return apiRequest('/saas/owner/profile', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function changeOwnerPassword(payload: {
  current_password: string;
  new_password: string;
}): Promise<{ ok: boolean }> {
  return apiRequest('/saas/owner/password', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}
