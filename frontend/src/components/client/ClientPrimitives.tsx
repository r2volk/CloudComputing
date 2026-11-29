import { useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { ArrowUpRight, Lock, ShieldAlert, Sparkles, X } from 'lucide-react';
import { useFocusTrap } from '@/hooks/useFocusTrap';
import type { ClientPlanSpec } from '@/types/clientDashboard';

interface ClientCardProps {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  executive?: boolean;
}

/** Shadcn-inspired elevated dark charcoal card shared across Client and Enterprise dashboards. */
export function ClientCard({
  title,
  subtitle,
  action,
  children,
  className = '',
  executive = false,
}: ClientCardProps) {
  return (
    <section
      className={`rounded-xl border bg-[#181A20] p-5 sm:p-6 transition-colors ${
        executive
          ? 'border-[#2E333E] border-t-2 border-t-[#E5C47A]/70 hover:border-[#3D4354] hover:border-t-[#E5C47A]'
          : 'border-[#2A2E37] hover:border-[#343946]'
      } ${className}`}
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

interface ClientKpiTileProps {
  label: string;
  value: string | number;
  hint: string;
  icon: ReactNode;
  delta?: string;
  deltaTone?: 'positive' | 'neutral' | 'warning';
  footerExtra?: ReactNode;
  accent?: boolean;
  executiveAccent?: boolean;
  onClick?: () => void;
}

export function ClientKpiTile({
  label,
  value,
  hint,
  icon,
  delta,
  deltaTone = 'neutral',
  footerExtra,
  accent = false,
  executiveAccent = false,
  onClick,
}: ClientKpiTileProps) {
  const deltaClass =
    deltaTone === 'positive'
      ? 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300'
      : deltaTone === 'warning'
        ? 'border-amber-500/30 bg-amber-500/12 text-amber-300'
        : executiveAccent
          ? 'border-[#E5C47A]/35 bg-[#E5C47A]/12 text-[#F3DDA8]'
          : 'border-[#323744] bg-[#22252E] text-[#C4C8D4]';

  const cardTone = executiveAccent
    ? 'border-[#E5C47A]/35 bg-gradient-to-br from-[#23201A] via-[#181A20] to-[#181A20]'
    : accent
      ? 'border-blue-500/35 bg-gradient-to-br from-[#1C2230] via-[#181A20] to-[#181A20]'
      : 'border-[#2A2E37] bg-[#181A20] hover:border-[#363B47]';

  const iconTone = executiveAccent
    ? 'border-[#E5C47A]/35 bg-[#E5C47A]/12 text-[#F3DDA8]'
    : accent
      ? 'border-blue-500/35 bg-blue-500/15 text-blue-300'
      : 'border-[#2E333E] bg-[#22252E] text-[#C4C8D4]';

  const interactiveClasses = onClick
    ? 'cursor-pointer hover:-translate-y-0.5 hover:border-[#3D4354]'
    : '';

  const content = (
    <>
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-medium text-[#949AA8]">{label}</span>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${iconTone}`}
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

      <div className="mt-2.5 flex items-center justify-between gap-2 text-xs text-[#949AA8]">
        <span>{hint}</span>
        {onClick && <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-blue-400" />}
      </div>
    </>
  );

  const baseClass = `w-full rounded-xl border p-5 text-left transition-all ${cardTone} ${interactiveClasses}`;

  if (onClick) {
    return (
      <button type="button" onClick={onClick} className={baseClass}>
        {content}
      </button>
    );
  }
  return <div className={baseClass}>{content}</div>;
}

interface QuotaMeterProps {
  label: string;
  used: number;
  limit: number;
  unitLabel?: string;
}

export function QuotaMeter({ label, used, limit, unitLabel = '' }: QuotaMeterProps) {
  const safeLimit = Math.max(limit, 1);
  const pct = Math.min(100, Math.round((used / safeLimit) * 100));
  const barColor =
    pct >= 95
      ? 'bg-rose-500'
      : pct >= 80
        ? 'bg-amber-400'
        : 'bg-blue-500';

  return (
    <div className="space-y-2.5 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
      <div className="flex items-center justify-between gap-2 text-sm">
        <span className="font-medium text-[#E2E5EC]">{label}</span>
        <span className="font-mono font-semibold text-[#F4F5F7]">
          {used.toLocaleString('en-US')} / {limit.toLocaleString('en-US')}
          {unitLabel ? ` ${unitLabel}` : ''}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-[#252932]">
        <div
          className={`h-full rounded-full transition-all ${barColor}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <div className="flex items-center justify-between text-xs text-[#949AA8]">
        <span>{pct}% utilizado</span>
        <span>{Math.max(0, limit - used).toLocaleString('en-US')} disponibles</span>
      </div>
    </div>
  );
}

export function InventoryStatusPill({ status }: { status: string }) {
  const lower = status.toLowerCase();
  let tone = 'border-[#323744] bg-[#22252E] text-[#D5DAE4]';

  if (lower === 'disponible') {
    tone = 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300';
  } else if (lower === 'alquiler' || lower === 'reservado' || lower === 'despachado') {
    tone = 'border-blue-500/35 bg-blue-500/15 text-blue-300';
  } else if (
    lower.includes('repar') ||
    lower.includes('diagn') ||
    lower.includes('manten') ||
    lower.includes('revis')
  ) {
    tone = 'border-amber-500/30 bg-amber-500/12 text-amber-300';
  } else if (lower === 'baja' || lower.includes('reemplazo')) {
    tone = 'border-rose-500/30 bg-rose-500/12 text-rose-300';
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border px-2.5 py-0.5 text-xs font-medium ${tone}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status}
    </span>
  );
}

export function PlanTierBadge({ plan }: { plan: ClientPlanSpec }) {
  const isPro = plan.id === 'professional';
  const isEnt = plan.id === 'enterprise';
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium ${
        isEnt
          ? 'border-[#E5C47A]/40 bg-[#E5C47A]/12 text-[#F3DDA8]'
          : isPro
            ? 'border-violet-500/35 bg-violet-500/15 text-violet-300'
            : 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300'
      }`}
    >
      <Sparkles className="h-3.5 w-3.5" />
      Plan {plan.name} · ${plan.priceMonthlyUsd}/mes
    </span>
  );
}

interface UpgradeLockCardProps {
  title: string;
  description: string;
  highlights?: string[];
  onUpgradeClick: () => void;
  canManageSubscription: boolean;
}

/** Shared lock panel shown on Plan Básico when viewing Profesional-exclusive features. */
export function UpgradeLockCard({
  title,
  description,
  highlights = [],
  onUpgradeClick,
  canManageSubscription,
}: UpgradeLockCardProps) {
  return (
    <div className="rounded-xl border border-violet-500/35 bg-gradient-to-br from-[#201C2B] via-[#181A20] to-[#181A20] p-5 sm:p-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div className="flex items-start gap-3.5">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-violet-500/35 bg-violet-500/15 text-violet-300">
            <Lock className="h-4 w-4" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-semibold text-[#F4F5F7]">{title}</h3>
              <span className="rounded-md border border-violet-500/35 bg-violet-500/15 px-2.5 py-0.5 text-xs font-medium text-violet-300">
                Exclusivo Plan Profesional
              </span>
            </div>
            <p className="mt-1.5 text-sm leading-relaxed text-[#C4C8D4]">{description}</p>
            {highlights.length > 0 && (
              <ul className="mt-3 flex flex-wrap gap-2">
                {highlights.map((item) => (
                  <li
                    key={item}
                    className="rounded-md border border-[#2E333E] bg-[#20232B] px-2.5 py-1 text-xs text-[#E2E5EC]"
                  >
                    {item}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <button
          type="button"
          onClick={onUpgradeClick}
          className="inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#F4F5F7] px-4 py-2 text-sm font-semibold text-[#111216] transition-colors hover:bg-white"
        >
          {canManageSubscription ? 'Mejorar a Plan Profesional' : 'Ver planes disponibles'}
          <ArrowUpRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}

interface AdminOnlyNoticeProps {
  sectionTitle: string;
  reason: string;
  onBackToDashboard: () => void;
}

/** Restricted access panel displayed to non-admin company workers. */
export function AdminOnlyNotice({
  sectionTitle,
  reason,
  onBackToDashboard,
}: AdminOnlyNoticeProps) {
  return (
    <ClientCard className="mx-auto max-w-2xl">
      <div className="flex flex-col items-center space-y-4 py-6 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-amber-500/35 bg-amber-500/12 text-amber-300">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-amber-300">
            Acceso restringido por rol
          </p>
          <h2 className="mt-1.5 text-xl font-semibold text-[#F4F5F7]">
            {sectionTitle} requiere permisos de Administrador
          </h2>
          <p className="mt-2 max-w-lg text-sm leading-relaxed text-[#949AA8]">{reason}</p>
        </div>
        <button
          type="button"
          onClick={onBackToDashboard}
          className="cursor-pointer rounded-lg bg-[#F4F5F7] px-5 py-2.5 text-sm font-semibold text-[#111216] transition-colors hover:bg-white"
        >
          Volver al Dashboard
        </button>
      </div>
    </ClientCard>
  );
}

interface ClientModalProps {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
  maxWidthClass?: string;
}

/** Accessible Shadcn-style dark charcoal dialog for Client & Enterprise modals. */
export function ClientModal({
  open,
  title,
  subtitle,
  onClose,
  children,
  maxWidthClass = 'max-w-xl',
}: ClientModalProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  useFocusTrap(open, panelRef, onClose);

  if (!open) return null;

  const dialog = (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center bg-black/65 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        className={`w-full ${maxWidthClass} flex max-h-[92dvh] flex-col overflow-hidden rounded-xl border border-[#323744] bg-[#1B1E26] text-[#F4F5F7] shadow-2xl focus:outline-none owner-view-enter`}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-[#2A2E37] bg-[#16181D] px-6 py-5">
          <div>
            <h3 className="text-lg font-semibold tracking-tight text-[#F4F5F7]">{title}</h3>
            {subtitle && <p className="mt-1 text-sm text-[#949AA8]">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar ventana"
            className="inline-flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-[#2E333E] bg-[#20232B] text-[#949AA8] transition-colors hover:bg-[#272B35] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6">{children}</div>
      </div>
    </div>
  );

  return typeof document !== 'undefined' ? createPortal(dialog, document.body) : dialog;
}
