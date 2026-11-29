import {
  GrowthAreaChart,
  PlanDonutChart,
  RevenueBarChart,
} from '@/components/owner/OwnerCharts';
import {
  AvatarInitials,
  OwnerCard,
  PlanBadge,
} from '@/components/owner/OwnerPrimitives';
import type {
  DemoCompany,
  DemoMonthlyMetric,
  DemoPlanConfig,
} from '@/types/ownerDashboard';

interface StatisticsSectionProps {
  companies: DemoCompany[];
  plans: DemoPlanConfig[];
  monthlyMetrics: DemoMonthlyMetric[];
}

const PLAN_COLORS: Record<string, string> = {
  basic: '#10B981',
  professional: '#8B5CF6',
  enterprise: '#3B82F6',
};

export function StatisticsSection({
  companies,
  plans,
  monthlyMetrics,
}: StatisticsSectionProps) {
  const liveMetrics = monthlyMetrics;

  const planStats = plans.map((plan) => {
    const group = companies.filter((c) => c.planId === plan.id);
    const activeGroup = group.filter(
      (c) => c.status === 'Activa' && c.subscriptionStatus === 'Activa',
    );
    const revenueUsd = activeGroup.length * plan.priceMonthlyUsd;
    const avgProductPct =
      group.length > 0
        ? Math.round(
            (group.reduce((sum, c) => sum + c.productsUsed / plan.maxProducts, 0) /
              group.length) *
              100,
          )
        : 0;
    const avgUserPct =
      group.length > 0
        ? Math.round(
            (group.reduce((sum, c) => sum + c.usersUsed / plan.maxUsers, 0) /
              group.length) *
              100,
          )
        : 0;

    return {
      plan,
      totalCount: group.length,
      activeCount: activeGroup.length,
      revenueUsd,
      avgProductPct,
      avgUserPct,
    };
  });

  const slices = planStats.map((item) => ({
    label: item.plan.name,
    count: item.totalCount,
    revenueUsd: item.revenueUsd,
    color: PLAN_COLORS[item.plan.id] ?? '#3B82F6',
  }));

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Estadísticas del negocio SaaS
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Análisis de ingresos simulados, crecimiento de clientes y consumo de recursos por empresa.
        </p>
      </div>

      {/* Revenue + Growth */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <OwnerCard
          title="Ingresos simulados mensuales"
          subtitle="Ciclos mensuales registrados en el catálogo (USD)"
        >
          <RevenueBarChart data={liveMetrics} />
        </OwnerCard>

        <OwnerCard
          title="Crecimiento de empresas clientes"
          subtitle="Evolución acumulada de cuentas registradas"
        >
          <GrowthAreaChart data={liveMetrics} />
        </OwnerCard>
      </div>

      {/* Distribution + Plan Comparison */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <OwnerCard
          title="Distribución de suscripciones"
          subtitle="Peso relativo por nivel comercial"
          className="xl:col-span-4"
        >
          <PlanDonutChart items={slices} />
        </OwnerCard>

        <OwnerCard
          title="Comparativa entre planes"
          subtitle="Aporte al MRR simulado, cuotas y utilización promedio"
          className="xl:col-span-8"
        >
          <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
            <table className="w-full min-w-[600px] border-collapse text-left">
              <thead>
                <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                  <th className="px-4 py-3.5">Plan</th>
                  <th className="px-4 py-3.5">Tarifa</th>
                  <th className="px-4 py-3.5">Empresas</th>
                  <th className="px-4 py-3.5">MRR aportado</th>
                  <th className="px-4 py-3.5">Uso usuarios</th>
                  <th className="px-4 py-3.5">Uso productos</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#252932] text-sm">
                {planStats.map((row) => (
                  <tr key={row.plan.id} className="hover:bg-[#1E212A]">
                    <td className="px-4 py-4">
                      <PlanBadge planId={row.plan.id} plans={plans} />
                    </td>
                    <td className="px-4 py-4 font-mono text-xs font-semibold text-[#F4F5F7]">
                      ${row.plan.priceMonthlyUsd} USD
                    </td>
                    <td className="px-4 py-4 text-[#D5DAE4]">
                      {row.activeCount} activas / {row.totalCount} total
                    </td>
                    <td className="px-4 py-4 font-mono text-xs font-semibold text-emerald-300">
                      ${row.revenueUsd.toLocaleString('en-US')} USD
                    </td>
                    <td className="px-4 py-4 text-[#C4C8D4]">{row.avgUserPct}% promedio</td>
                    <td className="px-4 py-4 text-[#C4C8D4]">{row.avgProductPct}% promedio</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </OwnerCard>
      </div>

      {/* Resource consumption per company */}
      <OwnerCard
        title="Consumo de recursos por empresa"
        subtitle="Porcentaje de ocupación de usuarios, productos y almacenes respecto al plan contratado"
      >
        {companies.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[#2A2E37] bg-[#14161B] px-4 py-10 text-center text-sm text-[#949AA8]">
            Aún no hay empresas registradas para calcular el consumo de cuotas.
          </div>
        ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {companies.map((company) => {
            const plan = plans.find((p) => p.id === company.planId) ?? plans[0];
            const userPct = Math.min(
              100,
              Math.round((company.usersUsed / Math.max(plan?.maxUsers ?? 1, 1)) * 100),
            );
            const productPct = Math.min(
              100,
              Math.round((company.productsUsed / Math.max(plan?.maxProducts ?? 1, 1)) * 100),
            );
            const warehousePct = Math.min(
              100,
              Math.round((company.warehousesUsed / Math.max(plan?.maxWarehouses ?? 1, 1)) * 100),
            );

            return (
              <div
                key={company.id}
                className="space-y-4 rounded-xl border border-[#2A2E37] bg-[#1D2028] p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <AvatarInitials name={company.name} />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-[#F4F5F7]">
                        {company.name}
                      </p>
                      <p className="font-mono text-xs text-blue-400">{company.code}</p>
                    </div>
                  </div>
                  <PlanBadge planId={company.planId} plans={plans} />
                </div>

                <div className="space-y-2.5 text-xs">
                  <div>
                    <div className="flex justify-between text-[#C4C8D4]">
                      <span>Usuarios ({company.usersUsed}/{plan?.maxUsers ?? 0})</span>
                      <span className="font-semibold text-[#F4F5F7]">{userPct}%</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#252932]">
                      <div
                        className="h-full rounded-full bg-blue-500"
                        style={{ width: `${userPct}%` }}
                      />
                    </div>
                  </div>

                  <div>
                    <div className="flex justify-between text-[#C4C8D4]">
                      <span>
                        Productos ({company.productsUsed.toLocaleString('en-US')}/
                        {(plan?.maxProducts ?? 0).toLocaleString('en-US')})
                      </span>
                      <span className="font-semibold text-[#F4F5F7]">{productPct}%</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#252932]">
                      <div
                        className="h-full rounded-full bg-emerald-500"
                        style={{ width: `${productPct}%` }}
                      />
                    </div>
                  </div>

                  <div>
                    <div className="flex justify-between text-[#C4C8D4]">
                      <span>Almacenes ({company.warehousesUsed}/{plan?.maxWarehouses ?? 0})</span>
                      <span className="font-semibold text-[#F4F5F7]">{warehousePct}%</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#252932]">
                      <div
                        className="h-full rounded-full bg-violet-500"
                        style={{ width: `${warehousePct}%` }}
                      />
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
        )}
      </OwnerCard>
    </div>
  );
}
