import { AlertCircle, ArrowRight, CheckCircle2, Layers, ShieldCheck } from 'lucide-react';
import type { PricingPlan } from '@/data/landing';
import type {
  OnboardingFormData,
  PublicRegistrationResponse,
  SimulatedPaymentMethod,
} from '@/types/onboarding';

interface ConfirmationStepProps {
  data: OnboardingFormData;
  plan: PricingPlan;
  paymentMethod: SimulatedPaymentMethod;
  simulationRef: string;
  registration: PublicRegistrationResponse | null;
  enteringDashboard?: boolean;
  accessError?: string;
  onAccessDashboard: () => void;
  onGoHome: () => void;
}

const METHOD_LABELS: Record<SimulatedPaymentMethod, string> = {
  card_sim: 'Tarjeta corporativa simulada',
  transfer_sim: 'Transferencia empresarial simulada',
  order_sim: 'Orden de suscripción simulada',
};

function formatRenewalDate(isoDate?: string): string {
  const renewalDate = isoDate ? new Date(`${isoDate}T00:00:00`) : new Date();
  if (!isoDate) {
    renewalDate.setMonth(renewalDate.getMonth() + 1);
  }
  return renewalDate.toLocaleDateString('es-ES', {
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  });
}

export function ConfirmationStep({
  data,
  plan,
  paymentMethod,
  simulationRef,
  registration,
  enteringDashboard = false,
  accessError = '',
  onAccessDashboard,
  onGoHome,
}: ConfirmationStepProps) {
  const formattedRenewal = formatRenewalDate(registration?.company.expires);
  const companyName = registration?.company.name ?? data.companyName;
  const loginIdentifier =
    registration?.admin.login_identifier ?? `${data.companyCode}/${data.username}`;
  const adminFullName = registration?.admin.full_name ?? data.adminFullName;
  const adminEmail = registration?.admin.email ?? data.email;
  const planName = registration?.plan.name ?? plan.name;
  const amountUsd = registration?.payment.amount_usd ?? plan.priceUsd;
  const reference = registration?.payment.reference ?? simulationRef;
  const resolvedMethod = registration?.payment.method ?? paymentMethod;
  const limitsSummary = registration
    ? `${registration.plan.users} usuarios · ${registration.plan.products.toLocaleString('en-US')} productos · ${registration.plan.warehouses} ${registration.plan.warehouses === 1 ? 'almacén' : 'almacenes'}`
    : `${plan.limits.users} · ${plan.limits.products} · ${plan.limits.warehouses}`;

  return (
    <section className="mx-auto max-w-3xl">
      <div className="relative overflow-hidden rounded-[30px] border border-white/15 bg-[#07090f] p-7 sm:p-11">
        <div
          className="pointer-events-none absolute inset-x-0 top-0 h-52 bg-[radial-gradient(540px_circle_at_50%_0%,rgba(52,211,153,0.18),transparent_70%)]"
          aria-hidden="true"
        />

        <div className="relative text-center">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl border border-emerald-400/40 bg-emerald-400/15 text-emerald-300 shadow-lg">
            <CheckCircle2 className="h-9 w-9" />
          </div>

          <span className="ms-mono mt-5 inline-flex items-center gap-2 rounded-full border border-emerald-400/35 bg-emerald-400/10 px-4 py-1.5 text-xs tracking-[0.14em] text-emerald-200 uppercase">
            Suscripción activa
          </span>

          <h2 className="ms-display mt-4 text-[clamp(2rem,4.5vw,3.3rem)] font-medium leading-[1.06] tracking-[-0.04em] text-white">
            Empresa registrada{' '}
            <em className="ms-serif text-[1.08em] text-[#a9c6ff]">y lista para operar.</em>
          </h2>

          <p className="mx-auto mt-3 max-w-xl text-base leading-relaxed text-[#cfd5e2]">
            El entorno independiente para <strong>{companyName}</strong> quedó aprovisionado en el{' '}
            <strong>Plan {planName}</strong> (${amountUsd} USD/mes).
          </p>
        </div>

        {/* Subscription summary */}
        <div className="relative mt-8 rounded-2xl border border-white/14 bg-white/[0.03] p-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/12 pb-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Layers className="h-4 w-4 text-[#a9c6ff]" />
              <span>Resumen de la suscripción</span>
            </div>
            <span className="ms-mono text-xs text-[#a9c6ff]">{reference}</span>
          </div>

          <dl className="mt-5 grid gap-4 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-white/55">Empresa registrada</dt>
              <dd className="mt-1 font-medium text-white">{companyName}</dd>
            </div>
            <div>
              <dt className="text-xs text-white/55">Credencial de acceso</dt>
              <dd className="ms-mono mt-1 font-medium text-[#a9c6ff]">
                {loginIdentifier}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-white/55">Administrador y correo</dt>
              <dd className="mt-1 font-medium text-white">
                {adminFullName} · {adminEmail}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-white/55">Plan contratado e importe</dt>
              <dd className="mt-1 font-medium text-white">
                Plan {planName} — ${amountUsd}.00 USD / mes
              </dd>
            </div>
            <div>
              <dt className="text-xs text-white/55">Capacidades del plan</dt>
              <dd className="mt-1 font-medium text-white">
                {limitsSummary}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-white/55">Método simulado y renovación</dt>
              <dd className="mt-1 font-medium text-white">
                {METHOD_LABELS[resolvedMethod]} · {formattedRenewal}
              </dd>
            </div>
          </dl>
        </div>

        {/* Provisioning confirmation notice */}
        <div className="relative mt-6 flex items-start gap-3 rounded-2xl border border-[#a9c6ff]/25 bg-[#a9c6ff]/10 p-4 text-sm text-[#dbe8ff]">
          <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#a9c6ff]" />
          <p className="leading-relaxed">
            <strong>Entorno y suscripción activos:</strong> Tu empresa, base de datos independiente y cuenta administradora ya están creadas en la plataforma con pago simulado ($0.00 cobro real). Puedes acceder directamente al panel o iniciar sesión luego con <span className="ms-mono text-white">{loginIdentifier}</span>.
          </p>
        </div>

        {accessError && (
          <div
            role="alert"
            className="relative mt-4 flex items-start gap-3 rounded-2xl border border-rose-400/40 bg-rose-500/10 p-4 text-sm text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
            <span>{accessError}</span>
          </div>
        )}

        <div className="relative mt-8 flex flex-col gap-3 sm:flex-row sm:justify-center">
          <button
            type="button"
            disabled={enteringDashboard}
            onClick={onAccessDashboard}
            className="ms-btn ms-btn-chrome w-full disabled:cursor-not-allowed disabled:opacity-75 sm:w-auto"
          >
            {enteringDashboard ? (
              <span className="flex items-center gap-2">
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#0b0d12] border-t-transparent" />
                <span>Iniciando sesión...</span>
              </span>
            ) : (
              <>
                <span>Acceder al dashboard de la empresa</span>
                <ArrowRight className="h-4 w-4" />
              </>
            )}
          </button>

          <button
            type="button"
            onClick={onGoHome}
            className="ms-btn ms-btn-ghost w-full sm:w-auto"
          >
            <span>Volver al inicio</span>
          </button>
        </div>
      </div>
    </section>
  );
}
