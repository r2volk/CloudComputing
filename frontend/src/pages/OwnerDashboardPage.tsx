import { useCallback, useEffect, useMemo, useState } from 'react';
import '@/styles/owner-shadcn-dark.css';
import { OwnerShell } from '@/components/owner/OwnerShell';
import { CompaniesSection } from '@/components/owner/sections/CompaniesSection';
import { OverviewSection } from '@/components/owner/sections/OverviewSection';
import { PlansSection } from '@/components/owner/sections/PlansSection';
import { SecuritySection } from '@/components/owner/sections/SecuritySection';
import { SettingsSection } from '@/components/owner/sections/SettingsSection';
import { StatisticsSection } from '@/components/owner/sections/StatisticsSection';
import { SubscriptionsSection } from '@/components/owner/sections/SubscriptionsSection';
import { useToast } from '@/context/ToastContext';
import { DEFAULT_OWNER_SETTINGS, OWNER_NAV_ITEMS } from '@/data/ownerDashboardDemo';
import type { AuthSession } from '@/hooks/useAuth';
import {
  changeOwnerPassword,
  createOwnerCompany,
  fetchOwnerDashboardSnapshot,
  saveOwnerPlan,
  saveOwnerProfile,
  saveOwnerSettings,
  triggerOwnerBackup,
  updateOwnerCompany,
  updateOwnerContactInquiry,
  verifyOwnerBackup,
} from '@/lib/ownerApi';
import type {
  ContactInquiryStatus,
  DemoAccessAttempt,
  DemoActivityItem,
  DemoAdminAudit,
  DemoCompany,
  DemoMonthlyMetric,
  DemoOwnerSettings,
  DemoPlanConfig,
  DemoSimulatedPayment,
  DemoSubscriptionEvent,
  OwnerBackupOverview,
  OwnerContactInquiry,
  OwnerRuntimeStatus,
  OwnerSection,
  PlanId,
} from '@/types/ownerDashboard';

interface OwnerDashboardPageProps {
  session: AuthSession;
  pathname: string;
  onNavigate: (to: string, options?: { replace?: boolean }) => void;
  onLogout: () => void;
  onSessionUpdated?: (patch: Partial<AuthSession>) => void;
}

const ROUTE_SECTION_MAP = new Map<string, OwnerSection>(
  OWNER_NAV_ITEMS.map((item) => [item.route, item.id]),
);

function parseOwnerSection(pathname: string): OwnerSection {
  const normalized = pathname.replace(/\/+$/, '') || '/admin';
  return ROUTE_SECTION_MAP.get(normalized) ?? 'general';
}

function addOneMonthIso(isoDate: string): string {
  const base = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(base.getTime())) {
    const fallback = new Date();
    fallback.setMonth(fallback.getMonth() + 1);
    return fallback.toISOString().slice(0, 10);
  }
  base.setMonth(base.getMonth() + 1);
  return base.toISOString().slice(0, 10);
}

/**
 * Phase 3.2 SaaS Owner Admin Console connected end-to-end with FastAPI & MySQL.
 */
export function OwnerDashboardPage({
  session,
  pathname,
  onNavigate,
  onLogout,
  onSessionUpdated,
}: OwnerDashboardPageProps) {
  const { notify } = useToast();
  const activeSection = parseOwnerSection(pathname);

  const [companies, setCompanies] = useState<DemoCompany[]>([]);
  const [plans, setPlans] = useState<DemoPlanConfig[]>([]);
  const [subEvents, setSubEvents] = useState<DemoSubscriptionEvent[]>([]);
  const [payments, setPayments] = useState<DemoSimulatedPayment[]>([]);
  const [monthlyMetrics, setMonthlyMetrics] = useState<DemoMonthlyMetric[]>([]);
  const [accessLogs, setAccessLogs] = useState<DemoAccessAttempt[]>([]);
  const [auditLogs, setAuditLogs] = useState<DemoAdminAudit[]>([]);
  const [runtimeStatus, setRuntimeStatus] = useState<OwnerRuntimeStatus | null>(null);
  const [backupsOverview, setBackupsOverview] = useState<OwnerBackupOverview | null>(null);
  const [busyBackup, setBusyBackup] = useState(false);
  const [settings, setSettings] = useState<DemoOwnerSettings>(DEFAULT_OWNER_SETTINGS);
  const [contactInquiries, setContactInquiries] = useState<OwnerContactInquiry[]>([]);

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [busyCompanyId, setBusyCompanyId] = useState<string | null>(null);
  const [quickSearch, setQuickSearch] = useState('');
  const [createCompanySignal, setCreateCompanySignal] = useState(0);

  const refreshAll = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const snapshot = await fetchOwnerDashboardSnapshot();
      setPlans(snapshot.plans);
      setCompanies(snapshot.companies);
      setSubEvents(snapshot.events);
      setPayments(snapshot.payments);
      setMonthlyMetrics(snapshot.stats.monthlySeries);
      setAccessLogs(snapshot.accessLogs);
      setAuditLogs(snapshot.auditLogs);
      setRuntimeStatus(snapshot.runtimeStatus);
      setBackupsOverview(snapshot.backups);
      setSettings(snapshot.settings);
      setContactInquiries(snapshot.contactInquiries);
      setLoadError('');
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : 'No se pudo cargar la información de administración desde el servidor.';
      setLoadError(msg);
      if (silent) notify(msg);
    } finally {
      if (!silent) setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    void refreshAll(false);
  }, [refreshAll]);

  const activeSubCount = companies.filter((c) => c.subscriptionStatus === 'Activa').length;

  const recentActivity: DemoActivityItem[] = useMemo(() => {
    if (auditLogs.length > 0) {
      return auditLogs.slice(0, 6).map((item) => ({
        id: item.id,
        title: item.action,
        detail: item.detail || `${item.category} · ${item.target} (${item.actor})`,
        timeAgo: item.timestamp,
        tone: item.action.toLowerCase().includes('suspend')
          ? 'warning'
          : item.action.toLowerCase().includes('registrad') ||
              item.action.toLowerCase().includes('alta') ||
              item.action.toLowerCase().includes('renova') ||
              item.action.toLowerCase().includes('reactiva')
            ? 'success'
            : 'info',
      }));
    }
    return subEvents.slice(0, 6).map((evt) => ({
      id: evt.id,
      title: `${evt.type}: ${evt.companyName}`,
      detail: evt.detail,
      timeAgo: evt.date,
      tone:
        evt.type === 'Suspensión'
          ? 'warning'
          : evt.type === 'Alta inicial' || evt.type === 'Renovación' || evt.type === 'Reactivación'
            ? 'success'
            : 'info',
    }));
  }, [auditLogs, subEvents]);

  const handleSelectSection = (_section: OwnerSection, route: string) => {
    onNavigate(route);
  };

  const handleTopSearchSubmit = (query: string) => {
    setQuickSearch(query);
    if (activeSection !== 'empresas' && query.trim()) {
      onNavigate('/admin/empresas');
    }
  };

  const handleQuickCreateCompany = () => {
    if (activeSection !== 'empresas') {
      onNavigate('/admin/empresas');
    }
    setCreateCompanySignal((prev) => prev + 1);
  };

  const handleCreateCompany = async (payload: {
    name: string;
    code: string;
    adminName: string;
    adminUsername: string;
    adminEmail: string;
    adminPassword: string;
    planId: PlanId;
    status: 'Activa' | 'Suspendida';
  }) => {
    await createOwnerCompany({
      id: payload.code,
      name: payload.name,
      plan_id: payload.planId,
      admin: payload.adminUsername,
      admin_full_name: payload.adminName,
      email: payload.adminEmail,
      password: payload.adminPassword,
      status: payload.status === 'Suspendida' ? 'suspended' : 'active',
    });
    await refreshAll(true);
    notify(`Empresa "${payload.name}" creada y aprovisionada en MySQL.`);
  };

  const handleUpdateCompany = async (
    companyId: string,
    payload: {
      name: string;
      adminName: string;
      adminEmail: string;
      planId: PlanId;
      status: 'Activa' | 'Suspendida';
    },
  ) => {
    const existing = companies.find((c) => c.id === companyId);
    if (!existing) return;
    const isSuspending = payload.status === 'Suspendida';
    await updateOwnerCompany(companyId, {
      name: payload.name,
      active: !isSuspending,
      plan_id: payload.planId,
      cycle: existing.cycle,
      starts: existing.contractedAt,
      expires: existing.expiresAt,
      status: isSuspending ? 'suspended' : 'active',
      admin_name: payload.adminName,
      admin_email: payload.adminEmail,
    });
    await refreshAll(true);
    notify(`Cambios guardados para "${payload.name}".`);
  };

  const handleToggleCompanyStatus = async (company: DemoCompany) => {
    if (busyCompanyId) return;
    const reactivating = company.status === 'Suspendida';
    setBusyCompanyId(company.id);
    try {
      await updateOwnerCompany(company.id, {
        name: company.name,
        active: reactivating,
        plan_id: company.planId,
        cycle: company.cycle,
        starts: company.contractedAt,
        expires: company.expiresAt,
        status: reactivating ? 'active' : 'suspended',
        event_type: reactivating ? 'Reactivación' : 'Suspensión',
        event_detail: reactivating
          ? 'Acceso y suscripción reactivados por el administrador de plataforma.'
          : 'Cuenta suspendida preventivamente desde la consola administrativa.',
      });
      await refreshAll(true);
      notify(`${company.name} ${reactivating ? 'reactivada' : 'suspendida'} correctamente.`);
    } catch (err) {
      notify(
        err instanceof Error ? err.message : 'No se pudo actualizar el estado de la empresa.',
      );
    } finally {
      setBusyCompanyId(null);
    }
  };

  const handleSavePlan = async (updatedPlan: DemoPlanConfig) => {
    await saveOwnerPlan(updatedPlan);
    await refreshAll(true);
    notify(`Plan "${updatedPlan.name}" guardado en MySQL y sincronizado con la web pública.`);
  };

  const handleSimulateRenewal = async (company: DemoCompany) => {
    if (busyCompanyId) return;
    const plan = plans.find((p) => p.id === company.planId);
    const todayIso = new Date().toISOString().slice(0, 10);
    const baseExpiry = company.expiresAt >= todayIso ? company.expiresAt : todayIso;
    const nextExpiry = addOneMonthIso(baseExpiry);

    setBusyCompanyId(company.id);
    try {
      await updateOwnerCompany(company.id, {
        name: company.name,
        active: true,
        plan_id: company.planId,
        cycle: company.cycle,
        starts: company.contractedAt,
        expires: nextExpiry,
        status: 'active',
        event_type: 'Renovación',
        event_detail: `Renovación mensual simulada (${plan?.name ?? company.planId}) extendida hasta ${nextExpiry}.`,
        simulate_payment: true,
        payment_method: 'Simulación Stockvia · Renovación manual',
      });
      await refreshAll(true);
      notify(`Renovación simulada registrada hasta ${nextExpiry} para ${company.name}.`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'No se pudo registrar la renovación simulada.');
    } finally {
      setBusyCompanyId(null);
    }
  };

  const handleChangeCompanyPlan = async (company: DemoCompany, nextPlanId: PlanId) => {
    if (company.planId === nextPlanId) return;
    const prevPlan = plans.find((p) => p.id === company.planId);
    const nextPlan = plans.find((p) => p.id === nextPlanId);

    setBusyCompanyId(company.id);
    try {
      await updateOwnerCompany(company.id, {
        name: company.name,
        active: company.rawActive,
        plan_id: nextPlanId,
        cycle: company.cycle,
        starts: company.contractedAt,
        expires: company.expiresAt,
        status:
          company.rawStatus === 'suspended' ||
          company.rawStatus === 'cancelled' ||
          company.rawStatus === 'expired'
            ? company.rawStatus
            : 'active',
        event_type: 'Cambio de plan',
        event_detail: `Actualización de ${prevPlan?.name ?? company.planId} a ${nextPlan?.name ?? nextPlanId}.`,
        simulate_payment: true,
        payment_method: 'Simulación Stockvia · Cambio de plan',
      });
      await refreshAll(true);
      notify(`${company.name} actualizada al plan ${nextPlan?.name ?? nextPlanId}.`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'No se pudo cambiar el plan de la empresa.');
      throw err;
    } finally {
      setBusyCompanyId(null);
    }
  };

  const handleSaveProfile = async (payload: { nombre: string; email: string }) => {
    const saved = await saveOwnerProfile(payload);
    onSessionUpdated?.({ nombre: saved.nombre, email: saved.email });
    await refreshAll(true);
    notify('Perfil del administrador de plataforma guardado correctamente.');
  };

  const handleChangePassword = async (payload: {
    currentPassword: string;
    newPassword: string;
  }) => {
    await changeOwnerPassword({
      current_password: payload.currentPassword,
      new_password: payload.newPassword,
    });
    await refreshAll(true);
    notify('Contraseña de administración actualizada de forma segura.');
  };

  const handleUpdateContactInquiryStatus = async (
    inquiryId: number,
    status: ContactInquiryStatus,
  ) => {
    const updated = await updateOwnerContactInquiry(inquiryId, { status });
    setContactInquiries((prev) => prev.map((item) => (item.id === inquiryId ? updated : item)));
    notify(`Solicitud ${updated.reference} actualizada.`);
  };

  const handleSaveSettings = async (updated: DemoOwnerSettings) => {
    try {
      const saved = await saveOwnerSettings(updated);
      setSettings(saved);
      await refreshAll(true);
      notify('Configuración global guardada en MySQL.');
    } catch (err) {
      notify(
        err instanceof Error ? err.message : 'No se pudieron guardar los ajustes globales.',
      );
    }
  };

  return (
    <OwnerShell
      session={session}
      activeSection={activeSection}
      companyCount={companies.length}
      activeSubCount={activeSubCount}
      searchQuery={quickSearch}
      onSearchSubmit={handleTopSearchSubmit}
      onQuickCreateCompany={handleQuickCreateCompany}
      onSelectSection={handleSelectSection}
      onOpenPublicHome={() => onNavigate('/')}
      onLogout={onLogout}
    >
      {loadError && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          <span>{loadError}</span>
          <button
            type="button"
            onClick={() => void refreshAll(false)}
            className="cursor-pointer rounded-lg border border-rose-400/40 bg-rose-500/20 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500/30"
          >
            Reintentar
          </button>
        </div>
      )}

      {loading && companies.length === 0 && plans.length === 0 ? (
        <div className="rounded-xl border border-[#2A2E37] bg-[#181A20] p-10 text-center text-sm text-[#949AA8]">
          Cargando catálogo de Stockvia…
        </div>
      ) : (
        <>
          {activeSection === 'general' && (
            <OverviewSection
              companies={companies}
              plans={plans}
              monthlyMetrics={monthlyMetrics}
              recentActivity={recentActivity}
              onNavigateSection={handleSelectSection}
            />
          )}

          {activeSection === 'empresas' && (
            <CompaniesSection
              companies={companies}
              plans={plans}
              contactInquiries={contactInquiries}
              externalSearchQuery={quickSearch}
              createSignal={createCompanySignal}
              busyCompanyId={busyCompanyId}
              onCreateCompany={handleCreateCompany}
              onUpdateCompany={handleUpdateCompany}
              onToggleCompanyStatus={handleToggleCompanyStatus}
              onUpdateContactInquiryStatus={handleUpdateContactInquiryStatus}
            />
          )}

          {activeSection === 'planes' && (
            <PlansSection plans={plans} companies={companies} onSavePlan={handleSavePlan} />
          )}

          {activeSection === 'suscripciones' && (
            <SubscriptionsSection
              companies={companies}
              plans={plans}
              events={subEvents}
              payments={payments}
              busyCompanyId={busyCompanyId}
              onSimulateRenewal={handleSimulateRenewal}
              onChangeCompanyPlan={handleChangeCompanyPlan}
              onToggleCompanyStatus={handleToggleCompanyStatus}
            />
          )}

          {activeSection === 'estadisticas' && (
            <StatisticsSection
              companies={companies}
              plans={plans}
              monthlyMetrics={monthlyMetrics}
            />
          )}

          {activeSection === 'seguridad' && (
            <SecuritySection
              accessLogs={accessLogs}
              auditLogs={auditLogs}
              runtimeStatus={runtimeStatus}
              backups={backupsOverview}
              busyBackup={busyBackup}
              onRunBackup={async () => {
                setBusyBackup(true);
                try {
                  const res = await triggerOwnerBackup();
                  notify(`Respaldo ${res.backup_id} completado y verificado`);
                  await refreshAll(true);
                } catch (err) {
                  notify(err instanceof Error ? err.message : 'Error ejecutando respaldo.');
                } finally {
                  setBusyBackup(false);
                }
              }}
              onVerifyBackup={async (backupId) => {
                setBusyBackup(true);
                try {
                  const res = await verifyOwnerBackup(backupId);
                  notify(
                    res.verified
                      ? `Integridad SHA-256 verificada para ${res.backup_id}`
                      : `Advertencia de integridad en ${res.backup_id}`,
                  );
                  await refreshAll(true);
                } catch (err) {
                  notify(err instanceof Error ? err.message : 'Error verificando respaldo.');
                } finally {
                  setBusyBackup(false);
                }
              }}
            />
          )}

          {activeSection === 'configuracion' && (
            <SettingsSection
              session={session}
              settings={settings}
              onSaveProfile={handleSaveProfile}
              onChangePassword={handleChangePassword}
              onSaveSettings={handleSaveSettings}
            />
          )}
        </>
      )}
    </OwnerShell>
  );
}
