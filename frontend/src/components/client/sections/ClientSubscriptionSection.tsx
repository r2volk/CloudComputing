import { useEffect, useState } from 'react';
import {
  ArrowUpRight,
  CalendarClock,
  Check,
  CreditCard,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import {
  AdminOnlyNotice,
  ClientCard,
  ClientModal,
  PlanTierBadge,
  QuotaMeter,
} from '@/components/client/ClientPrimitives';
import { ADMIN_CONFIG } from '@/config/site';
import { CLIENT_PLANS } from '@/data/clientDashboardConfig';
import type {
  ClientPlanSpec,
  ClientPlanTier,
  SaasUsagePayload,
} from '@/types/clientDashboard';

interface PublicPlanApi {
  id: 'basic' | 'professional' | 'enterprise';
  name: string;
  price_monthly_usd: number;
  compare_at_usd?: number;
  users: number;
  products: number;
  warehouses: number;
  tagline?: string;
  benefits?: string[];
}

const SIMULATED_PAYMENT_METHODS = [
  { value: 'card_sim', label: 'Tarjeta corporativa simulada (sin cobro real)' },
  { value: 'transfer_sim', label: 'Transferencia bancaria simulada' },
  { value: 'order_sim', label: 'Orden de compra empresarial simulada' },
] as const;

const FALLBACK_ENTERPRISE: PublicPlanApi = {
  id: 'enterprise',
  name: 'Empresarial',
  price_monthly_usd: 200,
  compare_at_usd: 300,
  users: 50,
  products: 15000,
  warehouses: 10,
  tagline: 'Suite ejecutiva corporativa para operaciones multi-almacén de alta escala.',
  benefits: [
    'Hasta 50 usuarios con matriz avanzada de roles',
    'Hasta 15,000 productos registrados',
    'Hasta 10 almacenes y sedes regionales',
    'Suite ejecutiva en ruta independiente /empresa',
  ],
};

interface ClientSubscriptionSectionProps {
  companyName: string;
  usage: SaasUsagePayload | null;
  effectivePlan: ClientPlanSpec;
  isCompanyAdmin: boolean;
  onSimulateRenew: (paymentMethod: string) => Promise<void>;
  onSimulateChangePlan: (
    targetPlan: ClientPlanTier | 'enterprise',
    paymentMethod: string,
  ) => Promise<void>;
  onBackToDashboard: () => void;
}

export function ClientSubscriptionSection({
  companyName,
  usage,
  effectivePlan,
  isCompanyAdmin,
  onSimulateRenew,
  onSimulateChangePlan,
  onBackToDashboard,
}: ClientSubscriptionSectionProps) {
  const [renewOpen, setRenewOpen] = useState(false);
  const [targetPlanModal, setTargetPlanModal] = useState<ClientPlanTier | 'enterprise' | null>(null);
  const [paymentMethod, setPaymentMethod] = useState<string>(SIMULATED_PAYMENT_METHODS[0].value);
  const [submitting, setSubmitting] = useState(false);
  const [modalError, setModalError] = useState('');
  const [publicPlans, setPublicPlans] = useState<PublicPlanApi[]>([]);

  useEffect(() => {
    void fetch(`${ADMIN_CONFIG.apiUrl}/saas/public-plans`)
      .then((res) => (res.ok ? res.json() : []))
      .then((rows: PublicPlanApi[]) => {
        if (Array.isArray(rows) && rows.length > 0) setPublicPlans(rows);
      })
      .catch(() => undefined);
  }, []);

  const getPlanInfo = (tier: ClientPlanTier | 'enterprise'): PublicPlanApi => {
    const synced = publicPlans.find((p) => p.id === tier);
    if (synced) return synced;
    if (tier === 'enterprise') return FALLBACK_ENTERPRISE;
    const local = CLIENT_PLANS[tier];
    return {
      id: tier,
      name: local.name,
      price_monthly_usd: local.priceMonthlyUsd,
      compare_at_usd: local.compareAtUsd,
      users: local.maxUsers,
      products: local.maxProducts,
      warehouses: local.maxWarehouses,
      tagline: local.tagline,
      benefits: local.features,
    };
  };

  const usersUsed = usage?.used?.users ?? 0;
  const productsUsed = usage?.used?.products ?? 0;
  const warehousesUsed = usage?.used?.warehouses ?? 0;
  const maxUsers = usage?.limits?.users ?? effectivePlan.maxUsers;
  const maxProducts = usage?.limits?.products ?? effectivePlan.maxProducts;
  const maxWarehouses = usage?.limits?.warehouses ?? effectivePlan.maxWarehouses;
  const activePrice = usage?.plan?.price_monthly_usd ?? effectivePlan.priceMonthlyUsd;
  const activeTagline = usage?.plan?.tagline || effectivePlan.tagline;
  const activeBenefits =
    usage?.plan?.benefits && usage.plan.benefits.length > 0
      ? usage.plan.benefits
      : effectivePlan.features;
  const expiryDate = usage?.company?.expires || 'Sin fecha';
  const subStatus = usage?.company?.status === 'suspended' ? 'Suspendida' : 'Activa';

  if (!isCompanyAdmin) {
    return (
      <div className="space-y-6 owner-view-enter">
        <ClientCard
          title="Suscripción activa de la empresa"
          subtitle="Información resumida visible para el equipo operativo"
        >
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
            <div>
              <p className="text-base font-semibold text-[#F4F5F7]">{companyName}</p>
              <p className="mt-1 text-sm text-[#949AA8]">
                Estado: <strong className="text-emerald-300">{subStatus}</strong> · Vigencia
                hasta <span className="font-mono text-[#F4F5F7]">{expiryDate}</span>
              </p>
            </div>
            <PlanTierBadge plan={effectivePlan} />
          </div>
        </ClientCard>

        <AdminOnlyNotice
          sectionTitle="Administración de suscripción"
          reason="Los trabajadores no pueden renovar, modificar ni mejorar el plan comercial de la empresa sin autorización del administrador."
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

  const selectedPlanInfo = targetPlanModal ? getPlanInfo(targetPlanModal) : null;

  const confirmRenew = async () => {
    setSubmitting(true);
    setModalError('');
    try {
      await onSimulateRenew(paymentMethod);
      setRenewOpen(false);
    } catch (error) {
      setModalError(
        error instanceof Error ? error.message : 'No se pudo procesar la renovación simulada.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  const confirmChangePlan = async () => {
    if (!targetPlanModal) return;
    setSubmitting(true);
    setModalError('');
    try {
      await onSimulateChangePlan(targetPlanModal, paymentMethod);
      setTargetPlanModal(null);
    } catch (error) {
      setModalError(
        error instanceof Error ? error.message : 'No se pudo cambiar el plan seleccionado.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Mi suscripción a Stockvia
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Resumen comercial, fecha de vencimiento, consumo real y opciones simuladas de renovación o cambio de plan.
        </p>
      </div>

      {/* Active subscription summary */}
      <ClientCard
        title="Plan contratado y consumo"
        subtitle="Sincronizado con el catálogo comercial y el consumo real de tu empresa"
        action={<PlanTierBadge plan={effectivePlan} />}
      >
        <div className="grid grid-cols-1 items-stretch gap-5 lg:grid-cols-3">
          <div className="flex flex-col justify-between gap-5 rounded-xl border border-blue-500/35 bg-gradient-to-br from-[#1C2230] via-[#181A20] to-[#181A20] p-6 lg:col-span-2">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-blue-400">
                  {companyName}
                </p>
                <h3 className="mt-1 text-2xl font-bold tracking-tight text-[#F4F5F7]">
                  Plan {effectivePlan.name}
                </h3>
                <p className="mt-1 text-sm text-[#C4C8D4]">{activeTagline}</p>
              </div>
              <div className="text-left sm:text-right">
                <span className="text-3xl font-bold text-[#F4F5F7] tabular-nums">
                  ${activePrice}
                </span>
                <span className="ml-1.5 text-sm text-[#949AA8]">USD / mes</span>
                <p className="mt-1 text-xs font-medium text-emerald-300">
                  Suscripción {subStatus}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#2A2E37] pt-4 text-sm">
              <span className="inline-flex items-center gap-2 text-[#D5DAE4]">
                <CalendarClock className="h-4 w-4 text-blue-400" />
                Próximo vencimiento:{' '}
                <strong className="font-mono text-[#F4F5F7]">{expiryDate}</strong>
              </span>

              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => {
                    setModalError('');
                    setRenewOpen(true);
                  }}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-xs font-medium text-[#F4F5F7] hover:border-[#3D4354]"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Renovar periodo (simulado)
                </button>

                {effectivePlan.id === 'basic' && (
                  <button
                    type="button"
                    onClick={() => {
                      setModalError('');
                      setTargetPlanModal('professional');
                    }}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-4 py-2 text-xs font-semibold text-[#111216] hover:bg-white"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Mejorar a Profesional
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="space-y-3 rounded-xl border border-[#2A2E37] bg-[#1D2028] p-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-[#949AA8]">
              Incluido en tu plan
            </p>
            <ul className="space-y-2.5">
              {activeBenefits.map((feat) => (
                <li key={feat} className="flex items-start gap-2.5 text-sm text-[#D5DAE4]">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  <span>{feat}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-3">
          <QuotaMeter
            label="Consumo de usuarios"
            used={usersUsed}
            limit={maxUsers}
          />
          <QuotaMeter
            label="Consumo de productos"
            used={productsUsed}
            limit={maxProducts}
          />
          <QuotaMeter
            label="Consumo de almacenes"
            used={warehousesUsed}
            limit={maxWarehouses}
          />
        </div>
      </ClientCard>

      {/* Plan comparison cards */}
      <ClientCard
        title="Comparativa de planes disponibles"
        subtitle="Cambia de plan en cualquier momento conservando íntegramente tus datos, usuarios y productos"
      >
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          {(['basic', 'professional'] as const).map((tier) => {
            const spec = getPlanInfo(tier);
            const isCurrent = effectivePlan.id === tier;
            return (
              <div
                key={spec.id}
                className={`flex flex-col justify-between rounded-xl border p-5 ${
                  isCurrent
                    ? 'border-blue-500/40 bg-gradient-to-b from-[#1C2230] to-[#181A20]'
                    : 'border-[#2A2E37] bg-[#1D2028]'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="text-lg font-semibold text-[#F4F5F7]">{spec.name}</h4>
                    {isCurrent && (
                      <span className="rounded-md border border-blue-500/35 bg-blue-500/15 px-2.5 py-0.5 text-xs font-medium text-blue-300">
                        Plan activo
                      </span>
                    )}
                  </div>
                  <div className="mt-3 flex items-baseline gap-2">
                    <span className="text-3xl font-bold text-[#F4F5F7] tabular-nums">
                      ${spec.price_monthly_usd}
                    </span>
                    <span className="text-xs text-[#949AA8]">USD / mes</span>
                    {spec.compare_at_usd ? (
                      <span className="text-xs text-[#6C7384] line-through">
                        ${spec.compare_at_usd}
                      </span>
                    ) : null}
                  </div>
                  <ul className="mt-4 space-y-2">
                    {(spec.benefits ?? []).map((f) => (
                      <li key={f} className="flex items-start gap-2 text-sm text-[#D5DAE4]">
                        <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                        <span>{f}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                {!isCurrent && (
                  <button
                    type="button"
                    onClick={() => {
                      setModalError('');
                      setTargetPlanModal(tier);
                    }}
                    className="mt-5 inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-[#F4F5F7] py-2.5 text-sm font-semibold text-[#111216] hover:bg-white"
                  >
                    {tier === 'professional'
                      ? 'Cambiar a Profesional (simulado)'
                      : 'Cambiar a Básico (simulado)'}
                    <ArrowUpRight className="h-4 w-4" />
                  </button>
                )}
              </div>
            );
          })}

          {(() => {
            const ent = getPlanInfo('enterprise');
            return (
              <div className="flex flex-col justify-between rounded-xl border border-[#E5C47A]/30 bg-gradient-to-b from-[#23201A] to-[#181A20] p-5">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="text-lg font-semibold text-[#F4F5F7]">{ent.name}</h4>
                    <span className="rounded-md border border-[#E5C47A]/35 bg-[#E5C47A]/12 px-2.5 py-0.5 text-xs font-medium text-[#F3DDA8]">
                      Nivel corporativo
                    </span>
                  </div>
                  <div className="mt-3 flex items-baseline gap-2">
                    <span className="text-3xl font-bold text-[#F4F5F7] tabular-nums">
                      ${ent.price_monthly_usd}
                    </span>
                    <span className="text-xs text-[#949AA8]">USD / mes</span>
                    {ent.compare_at_usd ? (
                      <span className="text-xs text-[#6C7384] line-through">
                        ${ent.compare_at_usd}
                      </span>
                    ) : null}
                  </div>
                  <ul className="mt-4 space-y-2 text-sm text-[#D5DAE4]">
                    {(ent.benefits ?? FALLBACK_ENTERPRISE.benefits!).slice(0, 4).map((item) => (
                      <li key={item}>• {item}</li>
                    ))}
                  </ul>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setModalError('');
                    setTargetPlanModal('enterprise');
                  }}
                  className="mt-5 inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[#E5C47A]/40 bg-[#E5C47A]/15 py-2.5 text-sm font-semibold text-[#F3DDA8] hover:bg-[#E5C47A]/25"
                >
                  Escalar a Empresarial (simulado)
                  <ArrowUpRight className="h-4 w-4" />
                </button>
              </div>
            );
          })()}
        </div>
      </ClientCard>

      {/* Simulated renewal modal */}
      <ClientModal
        open={renewOpen}
        onClose={() => !submitting && setRenewOpen(false)}
        title="Confirmar renovación mensual simulada"
        subtitle="Extiende la vigencia de tu suscripción 30 días sin cobros bancarios reales."
      >
        <div className="space-y-4 text-sm text-[#C4C8D4]">
          {modalError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3.5 py-2.5 text-xs text-rose-200">
              {modalError}
            </div>
          )}

          <div className="space-y-2.5 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
            <div className="flex justify-between">
              <span>Plan actual:</span>
              <strong className="text-[#F4F5F7]">Plan {effectivePlan.name}</strong>
            </div>
            <div className="flex justify-between">
              <span>Importe simulado:</span>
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
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-sm font-medium text-[#C4C8D4] disabled:opacity-50"
            >
              Cancelar
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => void confirmRenew()}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:opacity-50"
            >
              <CreditCard className="h-4 w-4" />
              {submitting ? 'Procesando...' : 'Confirmar pago simulado'}
            </button>
          </div>
        </div>
      </ClientModal>

      {/* Simulated plan change modal */}
      <ClientModal
        open={targetPlanModal !== null}
        onClose={() => !submitting && setTargetPlanModal(null)}
        title={selectedPlanInfo ? `Cambiar a Plan ${selectedPlanInfo.name}` : 'Cambiar plan'}
        subtitle="Checkout simulado sin cargos reales: tus productos, usuarios y almacenes actuales se conservan."
      >
        {selectedPlanInfo && (
          <div className="space-y-4 text-sm text-[#C4C8D4]">
            {modalError && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3.5 py-2.5 text-xs text-rose-200">
                {modalError}
              </div>
            )}

            <div className="space-y-2.5 rounded-lg border border-violet-500/35 bg-violet-500/12 p-4">
              <div className="flex justify-between">
                <span>Nuevo plan:</span>
                <strong className="text-[#F4F5F7]">
                  {selectedPlanInfo.name} (${selectedPlanInfo.price_monthly_usd} USD/mes)
                </strong>
              </div>
              <div className="flex justify-between">
                <span>Nuevos límites:</span>
                <strong className="text-[#F4F5F7]">
                  {selectedPlanInfo.users} usuarios · {selectedPlanInfo.products.toLocaleString('es-PE')} productos · {selectedPlanInfo.warehouses} almacenes
                </strong>
              </div>
              <div className="flex justify-between">
                <span>Datos existentes:</span>
                <strong className="text-emerald-300">Se conservan intactos</strong>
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
                onClick={() => setTargetPlanModal(null)}
                className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-sm font-medium text-[#C4C8D4] disabled:opacity-50"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void confirmChangePlan()}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                {submitting ? 'Aplicando cambio...' : `Confirmar Plan ${selectedPlanInfo.name}`}
              </button>
            </div>
          </div>
        )}
      </ClientModal>
    </div>
  );
}
