import type { ReactNode } from 'react';
import type {
  CompanyStatus,
  DemoPlanConfig,
  PlanId,
  SubscriptionStatus,
} from '@/types/ownerDashboard';

const COMPANY_STATUS_STYLES: Record<CompanyStatus, string> = {
  Activa: 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300',
  Suspendida: 'border-rose-500/30 bg-rose-500/12 text-rose-300',
  'En prueba': 'border-amber-500/30 bg-amber-500/12 text-amber-300',
};

const SUB_STATUS_STYLES: Record<SubscriptionStatus, string> = {
  Activa: 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300',
  Vencida: 'border-amber-500/30 bg-amber-500/12 text-amber-300',
  Suspendida: 'border-rose-500/30 bg-rose-500/12 text-rose-300',
};

const PLAN_BADGE_STYLES: Record<PlanId, string> = {
  basic: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  professional: 'border-violet-500/30 bg-violet-500/12 text-violet-300',
  enterprise: 'border-blue-500/35 bg-blue-500/15 text-blue-300',
};

export function CompanyStatusBadge({ status }: { status: CompanyStatus }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium ${COMPANY_STATUS_STYLES[status]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status}
    </span>
  );
}

export function SubscriptionStatusBadge({ status }: { status: SubscriptionStatus }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium ${SUB_STATUS_STYLES[status]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status}
    </span>
  );
}

export function PlanBadge({ planId, plans }: { planId: PlanId; plans: DemoPlanConfig[] }) {
  const planName = plans.find((p) => p.id === planId)?.name ?? planId;
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2.5 py-1 text-xs font-medium ${PLAN_BADGE_STYLES[planId]}`}
    >
      {planName}
    </span>
  );
}

export function AvatarInitials({
  name,
  tone = 'blue',
}: {
  name: string;
  tone?: 'blue' | 'violet' | 'emerald';
}) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('');

  const toneClass =
    tone === 'emerald'
      ? 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300'
      : tone === 'violet'
        ? 'border-violet-500/30 bg-violet-500/15 text-violet-300'
        : 'border-blue-500/30 bg-blue-500/15 text-blue-300';

  return (
    <span
      className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border text-xs font-semibold ${toneClass}`}
    >
      {initials || 'SA'}
    </span>
  );
}

interface OwnerCardProps {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}

/** Shadcn-inspired elevated dark charcoal surface card. */
export function OwnerCard({
  title,
  subtitle,
  action,
  children,
  className = '',
}: OwnerCardProps) {
  return (
    <section
      className={`rounded-xl border border-[#2A2E37] bg-[#181A20] p-5 sm:p-6 transition-colors hover:border-[#343946] ${className}`}
    >
      {(title || action) && (
        <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && (
              <h2 className="text-base font-semibold tracking-tight text-[#F4F5F7]">
                {title}
              </h2>
            )}
            {subtitle && <p className="mt-1 text-sm text-[#949AA8]">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

interface KpiTileProps {
  label: string;
  value: string;
  hint: string;
  icon: ReactNode;
  delta?: string;
  deltaTone?: 'positive' | 'neutral' | 'warning';
  footerExtra?: ReactNode;
  accent?: boolean;
}

export function KpiTile({
  label,
  value,
  hint,
  icon,
  delta,
  deltaTone = 'positive',
  footerExtra,
  accent = false,
}: KpiTileProps) {
  const deltaClass =
    deltaTone === 'positive'
      ? 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300'
      : deltaTone === 'warning'
        ? 'border-amber-500/30 bg-amber-500/12 text-amber-300'
        : 'border-[#323744] bg-[#22252E] text-[#C4C8D4]';

  return (
    <div
      className={`rounded-xl border p-5 transition-colors ${
        accent
          ? 'border-blue-500/35 bg-gradient-to-br from-[#1C2230] via-[#181A20] to-[#181A20]'
          : 'border-[#2A2E37] bg-[#181A20] hover:border-[#363B47]'
      }`}
    >
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-medium text-[#949AA8]">{label}</span>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${
            accent
              ? 'border-blue-500/35 bg-blue-500/15 text-blue-300'
              : 'border-[#2E333E] bg-[#22252E] text-[#C4C8D4]'
          }`}
        >
          {icon}
        </div>
      </div>

      <div className="mt-3 flex items-baseline justify-between gap-2">
        <p className="text-3xl font-bold tracking-tight text-[#F4F5F7] tabular-nums">
          {value}
        </p>
        {delta && (
          <span
            className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${deltaClass}`}
          >
            {delta}
          </span>
        )}
      </div>

      {footerExtra && <div className="mt-3">{footerExtra}</div>}

      <p className="mt-2.5 text-xs text-[#949AA8]">{hint}</p>
    </div>
  );
}

interface ToggleSwitchProps {
  checked: boolean;
  onChange: () => void;
  ariaLabel: string;
}

export function ToggleSwitch({ checked, onChange, ariaLabel }: ToggleSwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={ariaLabel}
      onClick={onChange}
      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border transition-colors ${
        checked
          ? 'border-blue-500 bg-blue-600'
          : 'border-[#383E4C] bg-[#252932]'
      }`}
    >
      <span
        className={`inline-block h-4 w-4 rounded-full bg-white shadow-sm transition-transform ${
          checked ? 'translate-x-6' : 'translate-x-1'
        }`}
      />
    </button>
  );
}

export function computeMonthlyRevenueUsd(
  companies: Array<{ planId: PlanId; status: CompanyStatus; subscriptionStatus: SubscriptionStatus }>,
  plans: DemoPlanConfig[],
): number {
  const priceMap = new Map(plans.map((p) => [p.id, p.priceMonthlyUsd]));
  return companies.reduce((sum, company) => {
    if (company.status !== 'Activa' || company.subscriptionStatus !== 'Activa') {
      return sum;
    }
    return sum + (priceMap.get(company.planId) ?? 0);
  }, 0);
}
