import { useEffect, useState } from 'react';
import { ArrowRight, ArrowUpRight, Check, Crown, Sparkles, X } from 'lucide-react';
import { ADMIN_CONFIG } from '@/config/site';
import { PRICING_PLANS } from '@/data/landing';
import type { PricingPlan } from '@/data/landing';
import type { PublicPlanApi } from '@/types/onboarding';

interface PricingSectionProps {
  onNavigate: (to: string) => void;
}

type ComparisonCell = boolean | string | { current: string; previous: string };

interface ComparisonRow {
  label: string;
  basic: ComparisonCell;
  pro: ComparisonCell;
  ent: ComparisonCell;
}

const COMPARISON_ROWS: ComparisonRow[] = [
  {
    label: 'Precio mensual',
    basic: { previous: '$39', current: '$29' },
    pro: { previous: '$79', current: '$59' },
    ent: { previous: '$300', current: '$200' },
  },
  { label: 'Usuarios', basic: '3', pro: '10', ent: '50' },
  { label: 'Productos', basic: '500', pro: '2.000', ent: '15.000' },
  { label: 'Almacenes', basic: '1', pro: '3', ent: '10' },
  { label: 'Gestión de inventario', basic: true, pro: true, ent: true },
  { label: 'Estadísticas avanzadas', basic: false, pro: true, ent: true },
  { label: 'Reportes avanzados', basic: false, pro: true, ent: true },
  { label: 'Analítica empresarial', basic: false, pro: false, ent: true },
  { label: 'Alertas inteligentes por reglas', basic: false, pro: false, ent: true },
  { label: 'Auditoría avanzada', basic: false, pro: false, ent: true },
  { label: 'Importación masiva de productos', basic: false, pro: false, ent: true },
  { label: 'Comparación entre almacenes', basic: false, pro: true, ent: true },
  { label: 'Respaldos y recuperación por empresa', basic: false, pro: false, ent: true },
];

function renderComparisonCell(cell: ComparisonCell, highlight = false) {
  if (typeof cell === 'boolean') {
    return cell ? (
      <span
        aria-label="Incluido"
        className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-emerald-400/35 bg-emerald-500/15 text-emerald-300"
      >
        <Check className="h-4 w-4" />
      </span>
    ) : (
      <span
        aria-label="No incluido"
        className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-rose-500/25 bg-rose-500/10 text-rose-400/80"
      >
        <X className="h-4 w-4" />
      </span>
    );
  }

  if (typeof cell === 'string') {
    return (
      <span className={`font-medium tabular-nums ${highlight ? 'text-[#c9dcff]' : 'text-white'}`}>
        {cell}
      </span>
    );
  }

  return (
    <span className="inline-flex flex-wrap items-baseline justify-center gap-1.5 tabular-nums">
      <span className="text-xs text-white/40 line-through">{cell.previous}</span>
      <span className={`font-semibold ${highlight ? 'text-[#c9dcff]' : 'text-white'}`}>
        {cell.current}
      </span>
    </span>
  );
}

function mergeLandingPlans(base: PricingPlan[], remote: PublicPlanApi[]): PricingPlan[] {
  const byId = new Map(remote.map((item) => [item.id, item]));
  return base.map((plan) => {
    const serverPlan = byId.get(plan.id);
    if (!serverPlan) return plan;
    const priceUsd =
      typeof serverPlan.price_monthly_usd === 'number' && serverPlan.price_monthly_usd > 0
        ? serverPlan.price_monthly_usd
        : plan.priceUsd;
    const originalPriceUsd =
      typeof serverPlan.compare_at_usd === 'number' && serverPlan.compare_at_usd > 0
        ? serverPlan.compare_at_usd
        : plan.originalPriceUsd;
    return {
      ...plan,
      name: serverPlan.name || plan.name,
      priceUsd,
      originalPriceUsd,
      limits: {
        users: `${serverPlan.users.toLocaleString('en-US')} ${serverPlan.users === 1 ? 'usuario' : 'usuarios'}`,
        products: `${serverPlan.products.toLocaleString('en-US')} ${serverPlan.products === 1 ? 'producto' : 'productos'}`,
        warehouses: `${serverPlan.warehouses.toLocaleString('en-US')} ${serverPlan.warehouses === 1 ? 'almacén' : 'almacenes'}`,
      },
      features:
        Array.isArray(serverPlan.benefits) && serverPlan.benefits.length > 0
          ? serverPlan.benefits
          : plan.features,
    };
  });
}

export function PricingSection({ onNavigate }: PricingSectionProps) {
  const [plans, setPlans] = useState<PricingPlan[]>(PRICING_PLANS);

  useEffect(() => {
    if (!ADMIN_CONFIG.apiUrl) return;
    let active = true;
    void fetch(`${ADMIN_CONFIG.apiUrl}/saas/public-plans`, { credentials: 'include' })
      .then(async (response) => {
        if (!response.ok) return null;
        return (await response.json()) as PublicPlanApi[];
      })
      .then((remote) => {
        if (active && Array.isArray(remote) && remote.length > 0) {
          setPlans(mergeLandingPlans(PRICING_PLANS, remote));
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const byId = new Map(plans.map((p) => [p.id, p]));
  const basic = byId.get('basic') ?? plans[0];
  const pro = byId.get('professional') ?? plans[1];
  const ent = byId.get('enterprise') ?? plans[2];

  const dynamicRows = COMPARISON_ROWS.map((row) => {
    if (row.label === 'Precio mensual') {
      return {
        ...row,
        basic: { previous: `$${basic.originalPriceUsd}`, current: `$${basic.priceUsd}` },
        pro: { previous: `$${pro.originalPriceUsd}`, current: `$${pro.priceUsd}` },
        ent: { previous: `$${ent.originalPriceUsd}`, current: `$${ent.priceUsd}` },
      };
    }
    if (row.label === 'Usuarios') {
      return {
        ...row,
        basic: basic.limits.users.split(' ')[0],
        pro: pro.limits.users.split(' ')[0],
        ent: ent.limits.users.split(' ')[0],
      };
    }
    if (row.label === 'Productos') {
      return {
        ...row,
        basic: basic.limits.products.split(' ')[0],
        pro: pro.limits.products.split(' ')[0],
        ent: ent.limits.products.split(' ')[0],
      };
    }
    if (row.label === 'Almacenes') {
      return {
        ...row,
        basic: basic.limits.warehouses.split(' ')[0],
        pro: pro.limits.warehouses.split(' ')[0],
        ent: ent.limits.warehouses.split(' ')[0],
      };
    }
    return row;
  });

  return (
    <section id="planes" className="pb-20 text-white sm:pb-28">
      <div className="mx-auto max-w-[1320px] px-5 sm:px-8 lg:px-10">
        <div className="grid items-stretch gap-6 lg:grid-cols-3">
          {plans.map((plan) => {
            const isPopular = plan.tier === 'popular';
            const isPremium = plan.tier === 'premium';

            return (
              <article
                key={plan.id}
                className={`relative flex flex-col rounded-[28px] p-7 transition-transform duration-300 hover:-translate-y-1 sm:p-9 ${
                  isPopular
                    ? 'border border-white bg-white text-[#0b0d12] shadow-[0_28px_80px_rgba(255,255,255,0.12)]'
                    : isPremium
                      ? 'overflow-hidden border border-[#a9c6ff]/45 bg-gradient-to-b from-[#0d1424] to-[#06080e] text-white shadow-[0_28px_70px_rgba(0,0,0,0.6)]'
                      : 'border border-white/15 bg-[#090b10] text-white'
                }`}
              >
                {isPremium && (
                  <div
                    className="pointer-events-none absolute inset-x-0 top-0 h-44 bg-[radial-gradient(480px_circle_at_50%_0%,rgba(169,198,255,0.2),transparent_70%)]"
                    aria-hidden="true"
                  />
                )}

                <div className="relative flex min-h-[30px] items-center justify-between gap-2">
                  <span
                    className={`ms-mono text-xs tracking-[0.16em] uppercase sm:text-sm ${
                      isPopular
                        ? 'text-[#0b0d12]/70'
                        : isPremium
                          ? 'text-[#a9c6ff]'
                          : 'text-[#d2d7e2]'
                    }`}
                  >
                    Plan {plan.name}
                  </span>

                  {plan.badge && (
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1 text-xs font-semibold tracking-wide uppercase ${
                        isPopular
                          ? 'bg-[#0b0d12] text-white'
                          : 'border border-[#a9c6ff]/45 bg-[#a9c6ff]/15 text-[#c9dcff]'
                      }`}
                    >
                      {isPremium ? <Crown className="h-3.5 w-3.5" /> : <Sparkles className="h-3.5 w-3.5" />}
                      <span>{plan.badge}</span>
                    </span>
                  )}
                </div>

                <div className="relative mt-4">
                  <p className={`text-base font-semibold ${isPopular ? 'text-[#0b0d12]' : 'text-white'}`}>
                    {plan.audience}
                  </p>
                  <p className={`mt-1.5 text-[15.5px] leading-relaxed ${isPopular ? 'text-[#444b57]' : 'text-[#cfd5e2]'}`}>
                    {plan.description}
                  </p>
                </div>

                {/* Clean strikethrough original price + discounted price (no percentage badge) */}
                <div
                  className={`relative mt-7 border-b pb-6 ${
                    isPopular ? 'border-black/10' : 'border-white/14'
                  }`}
                >
                  <span
                    className={`block text-lg font-medium line-through tabular-nums ${
                      isPopular ? 'text-[#68707d]' : 'text-white/50'
                    }`}
                  >
                    Antes ${plan.originalPriceUsd}
                  </span>

                  <div className="mt-1 flex items-baseline gap-2.5">
                    <span className="text-5xl font-light tracking-[-0.05em] tabular-nums sm:text-6xl">
                      ${plan.priceUsd}
                    </span>
                    <span
                      className={`ms-mono text-xs tracking-[0.12em] uppercase sm:text-sm ${
                        isPopular ? 'text-[#0b0d12]/70' : 'text-[#d2d7e2]'
                      }`}
                    >
                      {plan.period}
                    </span>
                  </div>
                </div>

                {/* Capacity strip */}
                <div className="relative mt-5 grid grid-cols-3 gap-2 text-center">
                  {[plan.limits.users, plan.limits.products, plan.limits.warehouses].map((limit) => (
                    <div
                      key={limit}
                      className={`rounded-xl px-2 py-2.5 text-[12.5px] font-medium leading-tight sm:text-[13px] ${
                        isPopular
                          ? 'border border-black/10 bg-[#f5f5f3] text-[#0b0d12]'
                          : isPremium
                            ? 'border border-[#a9c6ff]/30 bg-[#a9c6ff]/12 text-[#dbe8ff]'
                            : 'border border-white/14 bg-white/[0.05] text-white/90'
                      }`}
                    >
                      {limit}
                    </div>
                  ))}
                </div>

                <ul className="relative mt-6 flex-1 space-y-3 text-[15.5px] sm:text-base">
                  {plan.features.map((feature) => (
                    <li key={feature} className="flex items-start gap-2.5">
                      <span
                        className={`mt-1 flex h-5 w-5 shrink-0 items-center justify-center rounded-full ${
                          isPopular
                            ? 'bg-[#0b0d12] text-white'
                            : isPremium
                              ? 'bg-[#a9c6ff]/20 text-[#c9dcff]'
                              : 'bg-white/15 text-white'
                        }`}
                      >
                        <Check className="h-3 w-3" />
                      </span>
                      <span className={isPopular ? 'text-[#1c2026]' : 'text-white/90'}>{feature}</span>
                    </li>
                  ))}
                </ul>

                <div className="relative mt-8">
                  {isPopular ? (
                    <button
                      type="button"
                      onClick={() => onNavigate(plan.ctaHref)}
                      className="ms-btn-roll w-full"
                    >
                      <span className="ms-btn-roll__label">
                        <span className="ms-btn-roll__inner">
                          <span>{plan.ctaLabel}</span>
                          <span aria-hidden="true">{plan.ctaLabel}</span>
                        </span>
                      </span>
                      <span className="ms-btn-roll__chip" aria-hidden="true">
                        <ArrowRight className="h-4 w-4" />
                      </span>
                    </button>
                  ) : isPremium ? (
                    <button
                      type="button"
                      onClick={() => onNavigate(plan.ctaHref)}
                      className="ms-btn ms-btn-chrome w-full"
                    >
                      <span>{plan.ctaLabel}</span>
                      <ArrowUpRight className="h-4 w-4" />
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onNavigate(plan.ctaHref)}
                      className="ms-btn ms-btn-ghost w-full"
                    >
                      <span>{plan.ctaLabel}</span>
                      <ArrowRight className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>

        {/* Full 13-row feature comparison table */}
        <div className="mt-16 overflow-hidden rounded-[28px] border border-white/14 bg-[#07090f] shadow-[0_24px_70px_rgba(0,0,0,0.45)]">
          <div className="border-b border-white/10 bg-white/[0.02] px-6 py-5 sm:px-8">
            <span className="ms-mono text-xs tracking-[0.16em] text-[#a9c6ff] uppercase">
              Comparativa detallada
            </span>
            <h2 className="ms-display mt-1 text-2xl font-medium tracking-[-0.03em] text-white sm:text-3xl">
              Ventajas y capacidades por plan
            </h2>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-left">
              <thead>
                <tr className="border-b border-white/12 bg-white/[0.015] text-sm font-medium text-[#d2d7e2] sm:text-base">
                  <th scope="col" className="px-6 py-4 sm:px-8">
                    Funcionalidad
                  </th>
                  <th scope="col" className="px-4 py-4 text-center text-white">
                    Básico
                  </th>
                  <th scope="col" className="px-4 py-4 text-center text-white/95">
                    Profesional
                  </th>
                  <th scope="col" className="px-6 py-4 text-center text-[#a9c6ff] sm:px-8">
                    Empresarial
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.08] text-[15px] sm:text-base">
                {dynamicRows.map((row) => (
                  <tr key={row.label} className="transition-colors hover:bg-white/[0.025]">
                    <td className="px-6 py-4 text-[#d5dbe7] sm:px-8">{row.label}</td>
                    <td className="px-4 py-4 text-center">{renderComparisonCell(row.basic)}</td>
                    <td className="px-4 py-4 text-center">{renderComparisonCell(row.pro)}</td>
                    <td className="bg-[#a9c6ff]/[0.03] px-6 py-4 text-center sm:px-8">
                      {renderComparisonCell(row.ent, true)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
