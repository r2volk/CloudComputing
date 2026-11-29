import {
  Activity,
  ArrowRight,
  Building2,
  CreditCard,
  DollarSign,
  TrendingUp,
} from 'lucide-react';
import {
  DualAnalyticsChart,
  PlanDonutChart,
  SparklineMini,
} from '@/components/owner/OwnerCharts';
import {
  AvatarInitials,
  CompanyStatusBadge,
  KpiTile,
  OwnerCard,
  PlanBadge,
  computeMonthlyRevenueUsd,
} from '@/components/owner/OwnerPrimitives';
import type {
  DemoActivityItem,
  DemoCompany,
  DemoMonthlyMetric,
  DemoPlanConfig,
  OwnerSection,
} from '@/types/ownerDashboard';

interface OverviewSectionProps {
  companies: DemoCompany[];
  plans: DemoPlanConfig[];
  monthlyMetrics: DemoMonthlyMetric[];
  recentActivity: DemoActivityItem[];
  onNavigateSection: (section: OwnerSection, route: string) => void;
}

const PLAN_COLORS: Record<string, string> = {
  basic: '#10B981',
  professional: '#8B5CF6',
  enterprise: '#3B82F6',
};

export function OverviewSection({
  companies,
  plans,
  monthlyMetrics,
  recentActivity,
  onNavigateSection,
}: OverviewSectionProps) {
  const totalCompanies = companies.length;
  const activeCompanies = companies.filter((c) => c.status === 'Activa').length;
  const trialCompanies = companies.filter((c) => c.status === 'En prueba').length;
  const suspendedCompanies = companies.filter((c) => c.status === 'Suspendida').length;
  const activeSubscriptions = companies.filter((c) => c.subscriptionStatus === 'Activa').length;

  const mrrUsd = computeMonthlyRevenueUsd(companies, plans);
  const arrUsd = mrrUsd * 12;
  const arpuUsd =
    activeSubscriptions > 0 ? Math.round(mrrUsd / activeSubscriptions) : 0;
  const retentionPct = Math.round(
    (activeSubscriptions / Math.max(totalCompanies, 1)) * 100,
  );

  const planSlices = plans.map((plan) => {
    const matching = companies.filter((c) => c.planId === plan.id);
    const activeRevenue = matching
      .filter((c) => c.status === 'Activa' && c.subscriptionStatus === 'Activa')
      .reduce((acc) => acc + plan.priceMonthlyUsd, 0);
    return {
      label: plan.name,
      count: matching.length,
      revenueUsd: activeRevenue,
      color: PLAN_COLORS[plan.id] ?? '#3B82F6',
    };
  });

  const liveMetrics = monthlyMetrics;
  const latestMetric = liveMetrics[liveMetrics.length - 1];
  const prevMetric = liveMetrics.length >= 2 ? liveMetrics[liveMetrics.length - 2] : null;
  const mrrDeltaLabel =
    prevMetric && typeof prevMetric.mrrUsd === 'number' && prevMetric.mrrUsd > 0
      ? `${mrrUsd >= prevMetric.mrrUsd ? '+' : ''}${Math.round(((mrrUsd - prevMetric.mrrUsd) / prevMetric.mrrUsd) * 100)}%`
      : 'Ciclo actual';
  const newCompaniesLabel = latestMetric
    ? `+${latestMetric.newCompanies} en ${latestMetric.month}`
    : 'Sin altas aún';

  const mrrSeries = liveMetrics
    .map((m) => m.mrrUsd)
    .filter((v): v is number => typeof v === 'number');
  const companySeries = liveMetrics.map((m) => m.companiesTotal);

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Page header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Dashboard general del SaaS
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            Supervisión global del negocio, ingresos simulados por suscripción y actividad multiempresa.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => onNavigateSection('planes', '/admin/planes')}
            className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#1B1E26] px-4 py-2 text-sm font-medium text-[#E2E5EC] transition-colors hover:border-[#3D4354] hover:bg-[#222631]"
          >
            Configurar planes
          </button>
          <button
            type="button"
            onClick={() => onNavigateSection('empresas', '/admin/empresas')}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-500"
          >
            Ver empresas
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Row 1: 4-column KPI Bento */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiTile
          label="Ingresos mensuales (MRR)"
          value={`$${mrrUsd.toLocaleString('en-US')}`}
          delta={mrrDeltaLabel}
          deltaTone={
            prevMetric && typeof prevMetric.mrrUsd === 'number'
              ? mrrUsd >= prevMetric.mrrUsd
                ? 'positive'
                : 'warning'
              : 'neutral'
          }
          hint={`ARR estimado: $${arrUsd.toLocaleString('en-US')} USD / año`}
          icon={<DollarSign className="h-4 w-4" />}
          footerExtra={<SparklineMini values={mrrSeries} color="#3B82F6" />}
          accent
        />

        <KpiTile
          label="Empresas registradas"
          value={String(totalCompanies)}
          delta={newCompaniesLabel}
          deltaTone={totalCompanies > 0 ? 'positive' : 'neutral'}
          hint={`${activeCompanies} activas · ${trialCompanies} prueba · ${suspendedCompanies} susp.`}
          icon={<Building2 className="h-4 w-4" />}
          footerExtra={
            <div className="flex h-2 w-full overflow-hidden rounded-full bg-[#252932]">
              <div
                className="bg-emerald-500"
                style={{ width: `${(activeCompanies / Math.max(totalCompanies, 1)) * 100}%` }}
              />
              <div
                className="bg-amber-400"
                style={{ width: `${(trialCompanies / Math.max(totalCompanies, 1)) * 100}%` }}
              />
              <div
                className="bg-rose-500"
                style={{ width: `${(suspendedCompanies / Math.max(totalCompanies, 1)) * 100}%` }}
              />
            </div>
          }
        />

        <KpiTile
          label="Suscripciones activas"
          value={`${activeSubscriptions} / ${totalCompanies}`}
          delta={`${retentionPct}%`}
          deltaTone="neutral"
          hint="Cuentas al día en facturación simulada"
          icon={<CreditCard className="h-4 w-4" />}
          footerExtra={
            <div className="h-2 w-full overflow-hidden rounded-full bg-[#252932]">
              <div
                className="h-full rounded-full bg-violet-500"
                style={{ width: `${retentionPct}%` }}
              />
            </div>
          }
        />

        <KpiTile
          label="Ticket promedio (ARPU)"
          value={`$${arpuUsd}`}
          delta="USD / mes"
          deltaTone="neutral"
          hint="Ingreso medio por suscripción activa"
          icon={<TrendingUp className="h-4 w-4" />}
          footerExtra={<SparklineMini values={companySeries} color="#10B981" />}
        />
      </section>

      {/* Row 2: 12-col Analytics Bento */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <OwnerCard className="xl:col-span-8">
          <DualAnalyticsChart data={liveMetrics} mrrUsd={mrrUsd} arrUsd={arrUsd} />
        </OwnerCard>

        <OwnerCard
          title="Distribución por plan"
          subtitle="Cartera actual de empresas e ingresos por nivel"
          className="xl:col-span-4"
          action={
            <button
              type="button"
              onClick={() => onNavigateSection('planes', '/admin/planes')}
              className="cursor-pointer text-xs font-medium text-blue-400 hover:text-blue-300"
            >
              Ver planes →
            </button>
          }
        >
          <PlanDonutChart items={planSlices} />
        </OwnerCard>
      </div>

      {/* Row 3: 12-col Companies snapshot table + Activity feed */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <OwnerCard
          title="Empresas recientes y uso de catálogo"
          subtitle="Últimas cuentas registradas y consumo respecto a su plan"
          className="xl:col-span-7"
          action={
            <button
              type="button"
              onClick={() => onNavigateSection('empresas', '/admin/empresas')}
              className="cursor-pointer text-xs font-medium text-blue-400 hover:text-blue-300"
            >
              Ver directorio completo →
            </button>
          }
        >
          <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
            <table className="w-full min-w-[600px] border-collapse text-left">
              <thead>
                <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                  <th className="px-4 py-3">Empresa</th>
                  <th className="px-4 py-3">Plan</th>
                  <th className="px-4 py-3">Estado</th>
                  <th className="px-4 py-3">Productos</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#252932] text-sm">
                {companies.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-10 text-center text-sm text-[#949AA8]">
                      Aún no existen empresas registradas en el catálogo SaaS.
                    </td>
                  </tr>
                ) : (
                  companies.slice(0, 5).map((company) => {
                  const plan = plans.find((p) => p.id === company.planId) ?? plans[0];
                  const prodPct = Math.min(
                    100,
                    Math.round((company.productsUsed / Math.max(plan?.maxProducts ?? 1, 1)) * 100),
                  );
                  return (
                    <tr
                      key={company.id}
                      className="transition-colors hover:bg-[#1E212A]"
                    >
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-3">
                          <AvatarInitials
                            name={company.name}
                            tone={
                              company.planId === 'enterprise'
                                ? 'blue'
                                : company.planId === 'professional'
                                  ? 'violet'
                                  : 'emerald'
                            }
                          />
                          <div>
                            <p className="font-medium text-[#F4F5F7]">{company.name}</p>
                            <p className="text-xs text-[#949AA8]">{company.adminName}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5">
                        <PlanBadge planId={company.planId} plans={plans} />
                      </td>
                      <td className="px-4 py-3.5">
                        <CompanyStatusBadge status={company.status} />
                      </td>
                      <td className="px-4 py-3.5">
                        <div className="w-36 space-y-1.5">
                          <div className="flex justify-between text-xs text-[#C4C8D4] tabular-nums">
                            <span>{company.productsUsed.toLocaleString('en-US')}</span>
                            <span className="text-[#949AA8]">{prodPct}%</span>
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#252932]">
                            <div
                              className="h-full rounded-full bg-blue-500"
                              style={{ width: `${prodPct}%` }}
                            />
                          </div>
                        </div>
                      </td>
                    </tr>
                  );
                }))}
              </tbody>
            </table>
          </div>
        </OwnerCard>

        <OwnerCard
          title="Actividad reciente"
          subtitle="Eventos administrativos y suscripciones"
          className="xl:col-span-5"
          action={<Activity className="h-4 w-4 text-blue-400" />}
        >
          {recentActivity.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[#2A2E37] bg-[#14161B] px-4 py-10 text-center text-sm text-[#949AA8]">
              No se registran eventos recientes en el catálogo todavía.
            </div>
          ) : (
            <ul className="space-y-3">
              {recentActivity.slice(0, 5).map((item) => {
                const dotTone =
                  item.tone === 'success'
                    ? 'bg-emerald-400'
                    : item.tone === 'warning'
                      ? 'bg-amber-400'
                      : 'bg-blue-400';

                return (
                  <li
                    key={item.id}
                    className="flex items-start gap-3 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5"
                  >
                    <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${dotTone}`} />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-sm font-medium text-[#F4F5F7]">{item.title}</p>
                        <span className="text-xs text-[#949AA8]">{item.timeAgo}</span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-[#B4BAC6]">
                        {item.detail}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </OwnerCard>
      </div>
    </div>
  );
}
