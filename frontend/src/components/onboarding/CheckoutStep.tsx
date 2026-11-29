import {
  AlertCircle,
  ArrowLeft,
  Building2,
  Check,
  CreditCard,
  FileCheck2,
  Landmark,
  Lock,
  ShieldCheck,
} from 'lucide-react';
import type { PricingPlan } from '@/data/landing';
import type { OnboardingFormData, SimulatedPaymentMethod } from '@/types/onboarding';

interface CheckoutStepProps {
  data: OnboardingFormData;
  plan: PricingPlan;
  paymentMethod: SimulatedPaymentMethod;
  simulationRef: string;
  submitting: boolean;
  submitError: string;
  onClearError: () => void;
  onChangePaymentMethod: (method: SimulatedPaymentMethod) => void;
  onEditAccount: () => void;
  onBack: () => void;
  onConfirm: () => Promise<void>;
}

const SIMULATED_METHODS: Array<{
  id: SimulatedPaymentMethod;
  title: string;
  subtitle: string;
  icon: typeof CreditCard;
}> = [
  {
    id: 'card_sim',
    title: 'Tarjeta corporativa simulada',
    subtitle: 'Modo demostración · No solicita número, vencimiento ni CVV real',
    icon: CreditCard,
  },
  {
    id: 'transfer_sim',
    title: 'Transferencia empresarial simulada',
    subtitle: 'Simula validación inmediata sin cuentas ni depósitos reales',
    icon: Landmark,
  },
  {
    id: 'order_sim',
    title: 'Orden de suscripción mensual simulada',
    subtitle: 'Comprueba el flujo de alta corporativa sin cargo alguno',
    icon: FileCheck2,
  },
];

export function CheckoutStep({
  data,
  plan,
  paymentMethod,
  simulationRef,
  submitting,
  submitError,
  onClearError,
  onChangePaymentMethod,
  onEditAccount,
  onBack,
  onConfirm,
}: CheckoutStepProps) {
  const discountAmount = Math.max(0, plan.originalPriceUsd - plan.priceUsd);

  const handleConfirm = () => {
    if (submitting) return;
    void onConfirm();
  };

  return (
    <section className="space-y-6">
      {/* Explicit simulation disclosure */}
      <div className="flex items-start gap-3.5 rounded-2xl border border-[#a9c6ff]/35 bg-[#a9c6ff]/10 p-5 text-sm text-[#dbe8ff]">
        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#a9c6ff]" />
        <div>
          <strong className="block text-base font-semibold text-white">
            Pago simulado y aprovisionamiento real de empresa
          </strong>
          <p className="mt-1 leading-relaxed text-[#d2d7e2]">
            La autorización de pago es simulada (no se realizan cobros reales ni se solicitan datos bancarios). Al confirmar se registrará tu empresa, se aprovisionará su base de datos aislada y se activará la suscripción.
          </p>
        </div>
      </div>

      {submitError && (
        <div
          role="alert"
          className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-rose-400/40 bg-rose-500/10 p-4 text-sm text-rose-200"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
            <span>{submitError}</span>
          </div>
          <button
            type="button"
            onClick={() => {
              onClearError();
              onEditAccount();
            }}
            className="cursor-pointer text-xs font-semibold text-[#c9dcff] underline underline-offset-2 hover:text-white"
          >
            Corregir datos de la cuenta
          </button>
        </div>
      )}

      <div className="grid items-start gap-8 lg:grid-cols-12">
        {/* Left: Simulated payment method selector */}
        <div className="space-y-5 rounded-[26px] border border-white/14 bg-[#07090f] p-6 sm:p-8 lg:col-span-7">
          <div className="border-b border-white/10 pb-4">
            <span className="ms-mono text-xs tracking-[0.16em] text-[#a9c6ff] uppercase">
              Paso 03 · Autorización simulada
            </span>
            <h2 className="ms-display mt-1.5 text-2xl font-medium tracking-[-0.03em] text-white sm:text-3xl">
              Método de pago simulado
            </h2>
          </div>

          <div className="grid gap-3">
            {SIMULATED_METHODS.map((item) => {
              const Icon = item.icon;
              const active = paymentMethod === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onChangePaymentMethod(item.id)}
                  aria-pressed={active}
                  className={`flex w-full cursor-pointer items-start justify-between gap-4 rounded-2xl border p-4 text-left transition-all ${
                    active
                      ? 'border-[#a9c6ff]/65 bg-[#0e1526] text-white shadow-md'
                      : 'border-white/12 bg-white/[0.03] text-white/80 hover:border-white/30'
                  }`}
                >
                  <div className="flex items-start gap-3.5">
                    <span
                      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${
                        active
                          ? 'border-[#a9c6ff]/40 bg-[#a9c6ff]/15 text-[#a9c6ff]'
                          : 'border-white/15 bg-white/[0.05] text-white/75'
                      }`}
                    >
                      <Icon className="h-5 w-5" />
                    </span>
                    <div>
                      <p className="text-base font-medium text-white">{item.title}</p>
                      <p className="mt-1 text-sm text-[#c4cad8]">{item.subtitle}</p>
                    </div>
                  </div>
                  <span
                    className={`mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border ${
                      active
                        ? 'border-[#a9c6ff] bg-[#a9c6ff] text-[#090b10]'
                        : 'border-white/25 text-transparent'
                    }`}
                  >
                    <Check className="h-3.5 w-3.5" />
                  </span>
                </button>
              );
            })}
          </div>

          {/* Reference & safety info */}
          <div className="grid gap-3 rounded-2xl border border-white/12 bg-white/[0.03] p-5 sm:grid-cols-2">
            <div>
              <span className="ms-mono text-xs tracking-[0.12em] text-white/55 uppercase">
                Referencia simulada
              </span>
              <p className="ms-mono mt-1 text-base font-medium text-[#a9c6ff]">{simulationRef}</p>
            </div>
            <div>
              <span className="ms-mono text-xs tracking-[0.12em] text-white/55 uppercase">
                Estado del cobro
              </span>
              <p className="mt-1 inline-flex items-center gap-1.5 text-sm font-medium text-emerald-300">
                <Lock className="h-4 w-4" /> Modo prueba · $0.00 cobro real
              </p>
            </div>
          </div>

          {/* Company snapshot */}
          <div className="rounded-2xl border border-white/12 bg-white/[0.03] p-5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <Building2 className="h-4 w-4 text-[#a9c6ff]" />
                <span>Información de la empresa</span>
              </div>
              <button
                type="button"
                onClick={onEditAccount}
                className="cursor-pointer text-xs font-medium text-[#a9c6ff] hover:underline"
              >
                Editar datos
              </button>
            </div>

            <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs text-white/55">Empresa</dt>
                <dd className="mt-0.5 font-medium text-white">{data.companyName}</dd>
              </div>
              <div>
                <dt className="text-xs text-white/55">Código identificador</dt>
                <dd className="ms-mono mt-0.5 font-medium text-[#a9c6ff]">{data.companyCode}</dd>
              </div>
              <div>
                <dt className="text-xs text-white/55">Administrador</dt>
                <dd className="mt-0.5 font-medium text-white">{data.adminFullName}</dd>
              </div>
              <div>
                <dt className="text-xs text-white/55">Correo y usuario</dt>
                <dd className="mt-0.5 truncate font-medium text-white">
                  {data.email} · <span className="ms-mono text-[#a9c6ff]">{data.username}</span>
                </dd>
              </div>
            </dl>
          </div>
        </div>

        {/* Right: Order summary + Confirm / Back actions */}
        <aside className="ms-liquid-glass ms-liquid-glass--strong rounded-[26px] p-6 sm:p-8 lg:col-span-5">
          <span className="ms-mono text-xs tracking-[0.16em] text-[#a9c6ff] uppercase">
            Resumen de contratación
          </span>
          <h3 className="mt-2 text-2xl font-medium text-white">Plan {plan.name}</h3>
          <p className="mt-1 text-sm text-[#cfd5e2]">{plan.audience}</p>

          <div className="mt-5 grid grid-cols-3 gap-2 text-center">
            {[plan.limits.users, plan.limits.products, plan.limits.warehouses].map((limit) => (
              <div
                key={limit}
                className="rounded-xl border border-white/14 bg-white/[0.05] px-2 py-2.5 text-xs font-medium text-white/90"
              >
                {limit}
              </div>
            ))}
          </div>

          <div className="mt-6 space-y-3 border-y border-white/12 py-5 text-sm">
            <div className="flex items-center justify-between text-[#cfd5e2]">
              <span>Tarifa regular mensual</span>
              <span className="line-through tabular-nums">${plan.originalPriceUsd}.00 USD</span>
            </div>
            <div className="flex items-center justify-between text-emerald-300">
              <span>Descuento promocional</span>
              <span className="tabular-nums">-${discountAmount}.00 USD</span>
            </div>
            <div className="flex items-baseline justify-between pt-2 text-white">
              <span className="text-base font-semibold">Importe mensual (simulado)</span>
              <span className="text-3xl font-light tracking-[-0.04em] tabular-nums">
                ${plan.priceUsd}.00{' '}
                <small className="ms-mono text-xs text-[#a9c6ff] uppercase">USD</small>
              </span>
            </div>
          </div>

          <div className="mt-6 space-y-3">
            <button
              type="button"
              disabled={submitting}
              onClick={handleConfirm}
              className="ms-btn ms-btn-chrome w-full disabled:cursor-not-allowed disabled:opacity-75"
            >
              {submitting ? (
                <span className="flex items-center gap-2">
                  <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#0b0d12] border-t-transparent" />
                  <span>Creando empresa y activando plan...</span>
                </span>
              ) : (
                <span>Confirmar contratación simulada</span>
              )}
            </button>

            <button
              type="button"
              disabled={submitting}
              onClick={onBack}
              className="ms-btn ms-btn-ghost w-full"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Regresar a selección de plan</span>
            </button>
          </div>
        </aside>
      </div>
    </section>
  );
}
