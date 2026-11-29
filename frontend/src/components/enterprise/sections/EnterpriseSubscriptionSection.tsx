import { useCallback, useEffect, useState } from 'react';
import {
  ArrowDownRight,
  CalendarClock,
  Check,
  CreditCard,
  Crown,
  History,
  RefreshCw,
} from 'lucide-react';
import {
  AdminOnlyNotice,
  ClientCard,
  ClientModal,
  QuotaMeter,
} from '@/components/client/ClientPrimitives';
import { ADMIN_CONFIG } from '@/config/site';
import { ENTERPRISE_PLAN_SPEC } from '@/data/enterpriseDashboardConfig';
import { apiRequest } from '@/lib/api';
import type {
  ClientPlanSpec,
  SaasUsagePayload,
} from '@/types/clientDashboard';
import type { EnterpriseSubscriptionRevision } from '@/types/enterpriseDashboard';

interface PublicPlanApi {
  id: 'basic' | 'professional' | 'enterprise';
  name: string;
  price_monthly_usd: number;
  users: number;
  products: number;
  warehouses: number;
}

const SIMULATED_PAYMENT_METHODS = [
  { value: 'card_sim', label: 'Tarjeta corporativa simulada (sin cobro real)' },
  { value: 'transfer_sim', label: 'Transferencia empresarial simulada' },
  { value: 'order_sim', label: 'Orden de compra empresarial simulada' },
] as const;

interface EnterpriseSubscriptionSectionProps {
  companyName: string;
  usage: SaasUsagePayload | null;
  effectivePlan?: ClientPlanSpec;
  isCompanyAdmin: boolean;
  onSimulateRenew: (paymentMethod: string) => Promise<void>;
  onSimulateChangePlan: (
    targetPlan: 'basic' | 'professional',
    paymentMethod: string,
  ) => Promise<void>;
  onBackToDashboard: () => void;
}

export function EnterpriseSubscriptionSection({
  companyName,
  usage,
  effectivePlan = ENTERPRISE_PLAN_SPEC,
  isCompanyAdmin,
  onSimulateRenew,
  onSimulateChangePlan,
  onBackToDashboard,
}: EnterpriseSubscriptionSectionProps) {
  const [renewOpen, setRenewOpen] = useState(false);
  const [changePlanOpen, setChangePlanOpen] = useState<'basic' | 'professional' | null>(null);
  const [paymentMethod, setPaymentMethod] = useState<string>(SIMULATED_PAYMENT_METHODS[0].value);
  const [submitting, setSubmitting] = useState(false);
  const [modalError, setModalError] = useState('');
  const [history, setHistory] = useState<EnterpriseSubscriptionRevision[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [catalogPlans, setCatalogPlans] = useState<PublicPlanApi[]>([]);

  useEffect(() => {
    if (!ADMIN_CONFIG.apiUrl) return;
    let active = true;
    void fetch(`${ADMIN_CONFIG.apiUrl}/saas/public-plans`, { credentials: 'include' })
      .then(async (res) => (res.ok ? ((await res.json()) as PublicPlanApi[]) : null))
      .then((rows) => {
        if (active && Array.isArray(rows)) setCatalogPlans(rows);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const proCatalog = catalogPlans.find((p) => p.id === 'professional') ?? {
    id: 'professional' as const,
    name: 'Profesional',
    price_monthly_usd: 59,
    users: 10,
    products: 2000,
    warehouses: 3,
  };
  const basicCatalog = catalogPlans.find((p) => p.id === 'basic') ?? {
    id: 'basic' as const,
    name: 'Básico',
    price_monthly_usd: 29,
    users: 3,
    products: 500,
    warehouses: 1,
  };

  const loadHistory = useCallback(() => {
    if (!isCompanyAdmin) return;
    setLoadingHistory(true);
    void apiRequest<EnterpriseSubscriptionRevision[]>('/saas/subscription/history')
      .then(setHistory)
      .catch(() => setHistory([]))
      .finally(() => setLoadingHistory(false));
  }, [isCompanyAdmin]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory, usage?.company?.expires, usage?.company?.plan_id]);

  const usersUsed = usage?.used?.users ?? 0;
  const productsUsed = usage?.used?.products ?? 0;
  const warehousesUsed = usage?.used?.warehouses ?? 0;
  const maxUsers = usage?.limits?.users ?? effectivePlan.maxUsers;
  const maxProducts = usage?.limits?.products ?? effectivePlan.maxProducts;
  const maxWarehouses = usage?.limits?.warehouses ?? effectivePlan.maxWarehouses;
  const activePrice = usage?.plan?.price_monthly_usd ?? effectivePlan.priceMonthlyUsd;
  const activePlanName = usage?.plan?.name || effectivePlan.name;
  const activeTagline = usage?.plan?.tagline || effectivePlan.tagline;
  const activeBenefits =
    usage?.plan?.benefits && usage.plan.benefits.length > 0
      ? usage.plan.benefits
      : effectivePlan.features;
  const startsDate = usage?.company?.starts || '—';
  const expiryDate = usage?.company?.expires || '—';
  const statusLabel = usage?.company?.status === 'suspended' ? 'Suspendida' : 'Activa';

  if (!isCompanyAdmin) {
    return (
      <div className="space-y-6 owner-view-enter">
        <ClientCard
          title="Suscripción corporativa"
          subtitle="Información de lectura del nivel contratado por la organización"
        >
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-[#E5C47A]/30 bg-[#1D2028] p-4">
            <div>
              <p className="text-base font-semibold text-[#F4F5F7]">{companyName}</p>
              <p className="mt-1 text-sm text-[#949AA8]">
                Plan Empresarial · Estado:{' '}
                <strong className="text-emerald-300">{statusLabel}</strong> · Vigencia:{' '}
                <span className="font-mono text-[#F4F5F7]">{expiryDate}</span>
              </p>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[#E5C47A]/40 bg-[#E5C47A]/12 px-3 py-1 text-xs font-medium text-[#F3DDA8]">
              <Crown className="h-3.5 w-3.5" />
              Plan Empresarial
            </span>
          </div>
        </ClientCard>

        <AdminOnlyNotice
          sectionTitle="Administración de suscripción empresarial"
          reason="Los trabajadores no pueden gestionar renovaciones ni contratos corporativos sin permisos de administrador."
          onBackToDashboard={onBackToDashboard}
        />
      </div>
    );
  }

  const nextExpiryPreview = (() => {
    const base = new Date(`${expiryDate}T00:00:00`);
    const today = new Date();
    const start = Number.isNaN(base.getTime()) || base < today ? today : base;
    const next = new Date(start);
    next.setDate(next.getDate() + 30);
    return next.toISOString().slice(0, 10);
  })();

  const confirmRenew = async () => {
    setSubmitting(true);
    setModalError('');
    try {
      await onSimulateRenew(paymentMethod);
      setRenewOpen(false);
      loadHistory();
    } catch (error) {
      setModalError(
        error instanceof Error ? error.message : 'No se pudo procesar la renovación simulada.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  const confirmChangePlan = async () => {
    if (!changePlanOpen) return;
    setSubmitting(true);
    setModalError('');
    try {
      await onSimulateChangePlan(changePlanOpen, paymentMethod);
      setChangePlanOpen(null);
      loadHistory();
    } catch (error) {
      setModalError(
        error instanceof Error ? error.message : 'No se pudo cambiar el plan de suscripción.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Mi suscripción Empresarial
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Contrato activo, consumo real de recursos corporativos, historial real de pagos simulados y cambios de plan.
        </p>
      </div>

      {/* Enterprise contract summary */}
      <ClientCard
        title="Plan contratado y cuotas"
        executive
      >
        <div className="grid grid-cols-1 items-stretch gap-5 lg:grid-cols-3">
          <div className="flex flex-col justify-between gap-5 rounded-xl border border-[#E5C47A]/35 bg-gradient-to-br from-[#23201A] via-[#181A20] to-[#181A20] p-6 lg:col-span-2">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-[#E5C47A]">
                  {companyName}
                </p>
                <h3 className="mt-1 text-2xl font-bold tracking-tight text-[#F4F5F7]">
                  Plan {activePlanName}
                </h3>
                <p className="mt-1.5 max-w-xl text-sm text-[#C4C8D4]">
                  {activeTagline}
                </p>
              </div>

              <div className="text-left sm:text-right">
                <span className="text-3xl font-bold text-[#F4F5F7] tabular-nums">
                  ${activePrice}
                </span>
                <span className="ml-1.5 text-sm text-[#949AA8]">USD / mes</span>
                <p className="mt-1 text-xs font-medium text-emerald-300">
                  Estado: {statusLabel}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#2A2E37] pt-4 text-sm">
              <div className="flex flex-wrap items-center gap-4 text-[#D5DAE4]">
                <span className="inline-flex items-center gap-1.5">
                  <CalendarClock className="h-4 w-4 text-[#E5C47A]" />
                  Inicio: <strong className="font-mono text-[#F4F5F7]">{startsDate}</strong>
                </span>
                <span>
                  Vencimiento:{' '}
                  <strong className="font-mono text-[#F4F5F7]">{expiryDate}</strong>
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setModalError('');
                    setChangePlanOpen('professional');
                  }}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#20232B] px-3.5 py-2 text-xs font-medium text-[#D5DAE4] hover:border-[#3D4354]"
                >
                  <ArrowDownRight className="h-3.5 w-3.5" />
                  Cambiar a {proCatalog.name} (${proCatalog.price_monthly_usd})
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setModalError('');
                    setRenewOpen(true);
                  }}
                  className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#E5C47A] px-4 py-2 text-xs font-semibold text-[#111216] hover:bg-[#F3DDA8] sm:text-sm"
                >
                  <RefreshCw className="h-4 w-4" />
                  Renovar periodo (simulado)
                </button>
              </div>
            </div>
          </div>

          <div className="space-y-3 rounded-xl border border-[#2A2E37] bg-[#1D2028] p-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-[#F3DDA8]">
              Capacidades incluidas
            </p>
            <ul className="space-y-2.5">
              {activeBenefits.map((feat) => (
                <li key={feat} className="flex items-start gap-2.5 text-sm text-[#D5DAE4]">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-[#E5C47A]" />
                  <span>{feat}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-3">
          <QuotaMeter
            label="Usuarios empresariales"
            used={usersUsed}
            limit={maxUsers}
          />
          <QuotaMeter
            label="Productos registrados"
            used={productsUsed}
            limit={maxProducts}
          />
          <QuotaMeter
            label="Almacenes habilitados"
            used={warehousesUsed}
            limit={maxWarehouses}
          />
        </div>
      </ClientCard>

      {/* Real subscription & payment history */}
      <ClientCard
        title="Historial de contrataciones y pagos simulados"
        subtitle="Registro persistente de renovaciones, cambios de plan y referencias simuladas"
        action={<History className="h-5 w-5 text-blue-400" />}
      >
        <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
          <table className="w-full min-w-[720px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                <th className="px-4 py-3.5">Movimiento</th>
                <th className="px-4 py-3.5">Plan</th>
                <th className="px-4 py-3.5">Vigencia</th>
                <th className="px-4 py-3.5">Monto / Ref. simulada</th>
                <th className="px-4 py-3.5">Estado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252932] text-sm">
              {loadingHistory ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-[#949AA8]">
                    Cargando historial contractual...
                  </td>
                </tr>
              ) : history.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-[#949AA8]">
                    Sin movimientos registrados todavía.
                  </td>
                </tr>
              ) : (
                history.map((rev) => (
                  <tr key={rev.id} className="hover:bg-[#1E212A]">
                    <td className="px-4 py-3.5">
                      <p className="font-medium text-[#F4F5F7]">{rev.event_type}</p>
                      <p className="text-xs text-[#949AA8]">{rev.detail}</p>
                    </td>
                    <td className="px-4 py-3.5 font-medium text-[#F3DDA8]">
                      {rev.plan_name}
                    </td>
                    <td className="px-4 py-3.5 font-mono text-xs text-[#C4C8D4]">
                      {rev.starts || '—'} → {rev.expires || '—'}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[#D5DAE4]">
                      <span className="font-mono font-semibold text-[#F4F5F7]">
                        ${rev.amount_usd} USD
                      </span>{' '}
                      · <span className="text-[#949AA8]">{rev.payment_reference || '—'}</span>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-emerald-300">
                      {rev.payment_status || rev.status}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </ClientCard>

      {/* Simulated renewal modal */}
      <ClientModal
        open={renewOpen}
        onClose={() => !submitting && setRenewOpen(false)}
        title="Confirmar renovación del Plan Empresarial"
        subtitle="Checkout simulado sin cargos bancarios reales; registra la renovación en el historial de la empresa."
      >
        <div className="space-y-4 text-sm text-[#C4C8D4]">
          {modalError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3.5 py-2.5 text-xs text-rose-200">
              {modalError}
            </div>
          )}

          <div className="space-y-2.5 rounded-lg border border-[#E5C47A]/35 bg-[#23201A] p-4">
            <div className="flex justify-between">
              <span>Organización:</span>
              <strong className="text-[#F4F5F7]">{companyName}</strong>
            </div>
            <div className="flex justify-between">
              <span>Tarifa mensual:</span>
              <strong className="font-mono text-[#F4F5F7]">
                ${activePrice} USD / mes
              </strong>
            </div>
            <div className="flex justify-between">
              <span>Nueva vigencia estimada:</span>
              <strong className="font-mono text-emerald-300">{nextExpiryPreview}</strong>
            </div>
          </div>

          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[#949AA8]">Método de pago simulado</span>
            <select
              value={paymentMethod}
              onChange={(e) => setPaymentMethod(e.target.value)}
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3 text-sm text-[#F4F5F7]"
            >
              {SIMULATED_PAYMENT_METHODS.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
          </label>

          <div className="flex justify-end gap-3">
            <button
              type="button"
              disabled={submitting}
              onClick={() => setRenewOpen(false)}
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-sm font-medium text-[#C4C8D4]"
            >
              Cancelar
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => void confirmRenew()}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#E5C47A] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-[#F3DDA8] disabled:opacity-50"
            >
              <CreditCard className="h-4 w-4" />
              {submitting ? 'Procesando...' : 'Confirmar pago simulado'}
            </button>
          </div>
        </div>
      </ClientModal>

      {/* Plan downgrade modal (validates real limits on backend) */}
      <ClientModal
        open={changePlanOpen !== null}
        onClose={() => !submitting && setChangePlanOpen(null)}
        title={changePlanOpen === 'basic' ? 'Cambiar a Plan Básico' : 'Cambiar a Plan Profesional'}
        subtitle="El servidor verifica que tu consumo actual de usuarios, productos y almacenes quepa en el plan destino."
      >
        {changePlanOpen && (
          <div className="space-y-4 text-sm text-[#C4C8D4]">
            {modalError && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3.5 py-2.5 text-xs text-rose-200">
                {modalError}
              </div>
            )}

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-[#949AA8]">Plan destino</span>
              <select
                value={changePlanOpen}
                onChange={(e) => setChangePlanOpen(e.target.value as 'basic' | 'professional')}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3 text-sm text-[#F4F5F7]"
              >
                <option value="professional">
                  {proCatalog.name} (${proCatalog.price_monthly_usd}/mes · {proCatalog.users} usuarios · {proCatalog.products.toLocaleString('en-US')} prod. · {proCatalog.warehouses} almacenes)
                </option>
                <option value="basic">
                  {basicCatalog.name} (${basicCatalog.price_monthly_usd}/mes · {basicCatalog.users} usuarios · {basicCatalog.products.toLocaleString('en-US')} prod. · {basicCatalog.warehouses} {basicCatalog.warehouses === 1 ? 'almacén' : 'almacenes'})
                </option>
              </select>
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-[#949AA8]">Método de pago simulado</span>
              <select
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3 text-sm text-[#F4F5F7]"
              >
                {SIMULATED_PAYMENT_METHODS.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
            </label>

            <div className="flex justify-end gap-3">
              <button
                type="button"
                disabled={submitting}
                onClick={() => setChangePlanOpen(null)}
                className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-sm font-medium text-[#C4C8D4]"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void confirmChangePlan()}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:opacity-50"
              >
                {submitting ? 'Validando límites...' : 'Confirmar cambio de plan'}
              </button>
            </div>
          </div>
        )}
      </ClientModal>
    </div>
  );
}
