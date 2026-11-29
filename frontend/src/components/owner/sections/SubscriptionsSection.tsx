import { useMemo, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  ArrowRightLeft,
  CalendarClock,
  CheckCircle2,
  CreditCard,
  PauseCircle,
  RefreshCw,
} from 'lucide-react';
import { OwnerModal } from '@/components/owner/OwnerModal';
import {
  AvatarInitials,
  KpiTile,
  OwnerCard,
  PlanBadge,
  SubscriptionStatusBadge,
} from '@/components/owner/OwnerPrimitives';
import type {
  DemoCompany,
  DemoPlanConfig,
  DemoSimulatedPayment,
  DemoSubscriptionEvent,
  PlanId,
} from '@/types/ownerDashboard';

interface SubscriptionsSectionProps {
  companies: DemoCompany[];
  plans: DemoPlanConfig[];
  events: DemoSubscriptionEvent[];
  payments: DemoSimulatedPayment[];
  busyCompanyId?: string | null;
  onSimulateRenewal: (company: DemoCompany) => Promise<void>;
  onChangeCompanyPlan: (company: DemoCompany, nextPlanId: PlanId) => Promise<void>;
  onToggleCompanyStatus: (company: DemoCompany) => Promise<void>;
}

export function SubscriptionsSection({
  companies,
  plans,
  events,
  payments,
  busyCompanyId = null,
  onSimulateRenewal,
  onChangeCompanyPlan,
  onToggleCompanyStatus,
}: SubscriptionsSectionProps) {
  const [statusFilter, setStatusFilter] = useState<string>('Todas');
  const [planTargetCompany, setPlanTargetCompany] = useState<DemoCompany | null>(null);
  const [selectedPlanId, setSelectedPlanId] = useState<PlanId>('basic');
  const [planError, setPlanError] = useState('');
  const [savingPlan, setSavingPlan] = useState(false);

  const activeCount = companies.filter((c) => c.subscriptionStatus === 'Activa').length;
  const expiredCount = companies.filter((c) => c.subscriptionStatus === 'Vencida').length;
  const suspendedCount = companies.filter((c) => c.subscriptionStatus === 'Suspendida').length;

  const filtered = useMemo(() => {
    return companies.filter((c) =>
      statusFilter === 'Todas' ? true : c.subscriptionStatus === statusFilter,
    );
  }, [companies, statusFilter]);

  const openPlanModal = (company: DemoCompany) => {
    setPlanTargetCompany(company);
    setSelectedPlanId(company.planId);
    setPlanError('');
  };

  const handlePlanSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!planTargetCompany || savingPlan) return;
    setPlanError('');
    setSavingPlan(true);
    try {
      await onChangeCompanyPlan(planTargetCompany, selectedPlanId);
      setPlanTargetCompany(null);
    } catch (err) {
      setPlanError(
        err instanceof Error ? err.message : 'No se pudo cambiar el plan de la empresa.',
      );
    } finally {
      setSavingPlan(false);
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Suscripciones y cobros simulados
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Vigencias, historial de renovaciones, cambios de plan y comprobantes de simulación.
        </p>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <KpiTile
          label="Suscripciones activas"
          value={String(activeCount)}
          hint="Con acceso operativo habilitado"
          icon={<CheckCircle2 className="h-4 w-4" />}
          accent
        />
        <KpiTile
          label="Suscripciones vencidas"
          value={String(expiredCount)}
          hint="Pendientes de renovación simulada"
          icon={<AlertTriangle className="h-4 w-4" />}
        />
        <KpiTile
          label="Suscripciones suspendidas"
          value={String(suspendedCount)}
          hint="Acceso restringido por el administrador de plataforma"
          icon={<PauseCircle className="h-4 w-4" />}
        />
      </div>

      {/* Subscriptions DataTable */}
      <OwnerCard
        title="Control de suscripciones vigentes"
        subtitle="Fechas de contratación y vencimiento por empresa cliente"
        action={
          <div className="inline-flex items-center gap-1 rounded-lg border border-[#2A2E37] bg-[#14161B] p-1 text-xs font-medium">
            {['Todas', 'Activa', 'Vencida', 'Suspendida'].map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                className={`cursor-pointer rounded-md px-3 py-1.5 transition-colors ${
                  statusFilter === status
                    ? 'bg-[#262A35] text-white'
                    : 'text-[#949AA8] hover:text-white'
                }`}
              >
                {status}
              </button>
            ))}
          </div>
        }
      >
        <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
          <table className="w-full min-w-[900px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                <th className="px-4 py-3.5">Empresa</th>
                <th className="px-4 py-3.5">Plan actual</th>
                <th className="px-4 py-3.5">Estado</th>
                <th className="px-4 py-3.5">Contratación</th>
                <th className="px-4 py-3.5">Vencimiento</th>
                <th className="px-4 py-3.5 text-right">Gestión</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252932] text-sm">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-[#949AA8]">
                    No hay suscripciones que coincidan con el filtro seleccionado.
                  </td>
                </tr>
              ) : (
                filtered.map((company) => {
                const plan = plans.find((p) => p.id === company.planId) ?? plans[0];
                const isBusy = busyCompanyId === company.id;
                return (
                  <tr
                    key={company.id}
                    className="transition-colors hover:bg-[#1E212A]"
                  >
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-3">
                        <AvatarInitials name={company.name} />
                        <div>
                          <p className="font-medium text-[#F4F5F7]">{company.name}</p>
                          <p className="font-mono text-xs text-blue-400">{company.code}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <PlanBadge planId={company.planId} plans={plans} />
                      <span className="ml-2 text-xs text-[#949AA8]">
                        ${plan?.priceMonthlyUsd ?? 0}/mes
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <SubscriptionStatusBadge status={company.subscriptionStatus} />
                    </td>
                    <td className="px-4 py-3.5 font-mono text-xs text-[#C4C8D4]">
                      {company.contractedAt}
                    </td>
                    <td className="px-4 py-3.5 font-mono text-xs text-[#C4C8D4]">
                      {company.expiresAt}
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void onSimulateRenewal(company)}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/12 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                          Renovar
                        </button>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => openPlanModal(company)}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#20232B] px-3 py-1.5 text-xs font-medium text-[#F4F5F7] hover:border-[#3D4354] disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          <ArrowRightLeft className="h-3.5 w-3.5 text-blue-400" />
                          Plan
                        </button>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void onToggleCompanyStatus(company)}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#1B1E26] px-3 py-1.5 text-xs font-medium text-[#C4C8D4] hover:text-white disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          {company.status === 'Suspendida' ? 'Reactivar' : 'Suspender'}
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              }))}
            </tbody>
          </table>
        </div>
      </OwnerCard>

      {/* Renewal history + Simulated payments */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <OwnerCard
          title="Historial de renovaciones y cambios de plan"
          subtitle="Movimientos comerciales registrados en consola"
          action={<CalendarClock className="h-4 w-4 text-blue-400" />}
        >
          {events.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[#2A2E37] bg-[#14161B] px-4 py-10 text-center text-sm text-[#949AA8]">
              Aún no se registran movimientos de suscripción.
            </div>
          ) : (
            <ul className="space-y-3">
              {events.map((evt) => (
                <li
                  key={evt.id}
                  className="flex items-start justify-between gap-3 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-[#F4F5F7]">
                        {evt.companyName}
                      </span>
                      <span className="rounded-md border border-blue-500/30 bg-blue-500/12 px-2 py-0.5 text-xs font-medium text-blue-300">
                        {evt.type}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-[#949AA8]">{evt.detail}</p>
                  </div>
                  <div className="shrink-0 text-right">
                    {evt.amountUsd !== undefined && (
                      <p className="font-mono text-sm font-semibold text-emerald-300">
                        +${evt.amountUsd} USD
                      </p>
                    )}
                    <p className="mt-0.5 text-xs text-[#7A8191]">{evt.date}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </OwnerCard>

        <OwnerCard
          title="Historial de pagos simulados"
          subtitle="Comprobantes sin cobros bancarios reales"
          action={<CreditCard className="h-4 w-4 text-blue-400" />}
        >
          <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
            <table className="w-full min-w-[540px] border-collapse text-left">
              <thead>
                <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                  <th className="px-3.5 py-3">Referencia</th>
                  <th className="px-3.5 py-3">Empresa</th>
                  <th className="px-3.5 py-3">Monto</th>
                  <th className="px-3.5 py-3">Estado</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#252932] text-sm">
                {payments.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-10 text-center text-sm text-[#949AA8]">
                      Aún no hay comprobantes simulados registrados.
                    </td>
                  </tr>
                ) : (
                  payments.map((pay) => (
                    <tr key={pay.id} className="hover:bg-[#1E212A]">
                      <td className="px-3.5 py-3">
                        <p className="font-mono text-xs text-[#F4F5F7]">{pay.reference}</p>
                        <p className="text-xs text-[#949AA8]">{pay.date}</p>
                      </td>
                      <td className="px-3.5 py-3">
                        <p className="font-medium text-[#F4F5F7]">{pay.companyName}</p>
                        <p className="text-xs text-[#949AA8]">{pay.planName}</p>
                      </td>
                      <td className="px-3.5 py-3 font-mono text-xs font-semibold text-[#F4F5F7]">
                        ${pay.amountUsd} USD
                      </td>
                      <td className="px-3.5 py-3">
                        <span
                          className={`inline-flex rounded-md border px-2.5 py-0.5 text-xs font-medium ${
                            pay.status.startsWith('Aprobado')
                              ? 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300'
                              : 'border-rose-500/30 bg-rose-500/12 text-rose-300'
                          }`}
                        >
                          {pay.status}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </OwnerCard>
      </div>

      {/* Change plan modal */}
      <OwnerModal
        open={Boolean(planTargetCompany)}
        onClose={() => !savingPlan && setPlanTargetCompany(null)}
        title="Cambiar plan de suscripción"
        subtitle={
          planTargetCompany
            ? `Selecciona el nuevo nivel comercial para ${planTargetCompany.name}.`
            : undefined
        }
      >
        <form onSubmit={(e) => void handlePlanSubmit(e)} className="space-y-4">
          <div className="space-y-2.5">
            {plans.map((plan) => (
              <label
                key={plan.id}
                className={`flex cursor-pointer items-center justify-between gap-3 rounded-lg border p-3.5 transition-colors ${
                  selectedPlanId === plan.id
                    ? 'border-blue-500/60 bg-blue-500/12'
                    : 'border-[#2E333E] bg-[#14161B] hover:border-[#3D4354]'
                }`}
              >
                <div className="flex items-center gap-3">
                  <input
                    type="radio"
                    name="nextPlan"
                    checked={selectedPlanId === plan.id}
                    onChange={() => setSelectedPlanId(plan.id)}
                    className="accent-blue-500"
                  />
                  <div>
                    <p className="text-sm font-medium text-[#F4F5F7]">{plan.name}</p>
                    <p className="text-xs text-[#949AA8]">
                      {plan.maxUsers} {plan.maxUsers === 1 ? 'usuario' : 'usuarios'} ·{' '}
                      {plan.maxProducts.toLocaleString('en-US')}{' '}
                      {plan.maxProducts === 1 ? 'producto' : 'productos'} ·{' '}
                      {plan.maxWarehouses}{' '}
                      {plan.maxWarehouses === 1 ? 'almacén' : 'almacenes'}
                    </p>
                  </div>
                </div>
                <span className="font-mono text-sm font-semibold text-[#F4F5F7]">
                  ${plan.priceMonthlyUsd}/mes
                </span>
              </label>
            ))}
          </div>

          {planError && (
            <div
              role="alert"
              className="rounded-lg border border-rose-500/40 bg-rose-500/12 px-3.5 py-2.5 text-xs font-medium text-rose-200"
            >
              {planError}
            </div>
          )}

          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              disabled={savingPlan}
              onClick={() => setPlanTargetCompany(null)}
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-sm font-medium text-[#C4C8D4] disabled:opacity-60"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={savingPlan}
              className="cursor-pointer rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
            >
              {savingPlan ? 'Aplicando...' : 'Aplicar cambio de plan'}
            </button>
          </div>
        </form>
      </OwnerModal>
    </div>
  );
}
