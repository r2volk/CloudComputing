import { ArrowLeft, ArrowRight, Check, Crown, Sparkles } from 'lucide-react';
import { PRICING_PLANS } from '@/data/landing';
import type { PlanId, PricingPlan } from '@/data/landing';

interface PlanStepProps {
  plans?: PricingPlan[];
  selectedPlan: PlanId;
  preselectedFromUrl: boolean;
  onSelectPlan: (planId: PlanId) => void;
  onBack: () => void;
  onNext: () => void;
}

export function PlanStep({
  plans = PRICING_PLANS,
  selectedPlan,
  preselectedFromUrl,
  onSelectPlan,
  onBack,
  onNext,
}: PlanStepProps) {
  return (
    <section className="space-y-8">
      <div className="flex flex-col justify-between gap-4 border-b border-white/12 pb-6 sm:flex-row sm:items-end">
        <div>
          <span className="ms-mono text-xs tracking-[0.16em] text-[#a9c6ff] uppercase">
            Paso 02 · Suscripción mensual
          </span>
          <h2 className="ms-display mt-1.5 text-2xl font-medium tracking-[-0.03em] text-white sm:text-4xl">
            Selecciona el plan para tu empresa
          </h2>
          <p className="mt-2 text-base text-[#cfd5e2]">
            {preselectedFromUrl
              ? 'Conservamos el plan elegido desde la portada. Puedes confirmarlo o cambiar antes de continuar.'
              : 'Elige la capacidad de usuarios, productos y almacenes acorde a tu operación.'}
          </p>
        </div>
      </div>

      <div className="grid items-stretch gap-6 lg:grid-cols-3">
        {plans.map((plan) => {
          const isSelected = plan.id === selectedPlan;
          const isPopular = plan.tier === 'popular';
          const isPremium = plan.tier === 'premium';

          return (
            <button
              key={plan.id}
              type="button"
              onClick={() => onSelectPlan(plan.id)}
              aria-pressed={isSelected}
              className={`relative flex cursor-pointer flex-col rounded-[28px] p-7 text-left transition-all duration-200 sm:p-8 ${
                isPopular
                  ? `bg-white text-[#0b0d12] ${
                      isSelected
                        ? 'ring-4 ring-[#a9c6ff] shadow-[0_28px_80px_rgba(169,198,255,0.28)]'
                        : 'border border-white/80 opacity-90 hover:opacity-100'
                    }`
                  : isPremium
                    ? `overflow-hidden bg-gradient-to-b from-[#0d1424] to-[#06080e] text-white ${
                        isSelected
                          ? 'border-2 border-[#a9c6ff] ring-4 ring-[#a9c6ff]/20 shadow-[0_24px_70px_rgba(169,198,255,0.2)]'
                          : 'border border-[#a9c6ff]/35 hover:border-[#a9c6ff]/70'
                      }`
                    : `bg-[#090b10] text-white ${
                        isSelected
                          ? 'border-2 border-[#a9c6ff] ring-4 ring-[#a9c6ff]/20 shadow-[0_24px_70px_rgba(169,198,255,0.18)]'
                          : 'border border-white/15 hover:border-white/35'
                      }`
              }`}
            >
              {isPremium && (
                <div
                  className="pointer-events-none absolute inset-x-0 top-0 h-40 bg-[radial-gradient(460px_circle_at_50%_0%,rgba(169,198,255,0.2),transparent_70%)]"
                  aria-hidden="true"
                />
              )}

              <div className="relative flex w-full items-center justify-between gap-2">
                <span
                  className={`ms-mono text-xs tracking-[0.15em] uppercase sm:text-sm ${
                    isPopular
                      ? 'text-[#0b0d12]/70'
                      : isPremium
                        ? 'text-[#a9c6ff]'
                        : 'text-[#d2d7e2]'
                  }`}
                >
                  Plan {plan.name}
                </span>

                <div className="flex items-center gap-2">
                  {plan.badge && (
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-semibold uppercase ${
                        isPopular
                          ? 'bg-[#0b0d12] text-white'
                          : 'border border-[#a9c6ff]/45 bg-[#a9c6ff]/15 text-[#c9dcff]'
                      }`}
                    >
                      {isPremium ? <Crown className="h-3 w-3" /> : <Sparkles className="h-3 w-3" />}
                      <span>{plan.badge}</span>
                    </span>
                  )}
                </div>
              </div>

              <div className="relative mt-4">
                <p className={`text-base font-semibold ${isPopular ? 'text-[#0b0d12]' : 'text-white'}`}>
                  {plan.audience}
                </p>
                <p
                  className={`mt-1 text-[15px] leading-relaxed ${
                    isPopular ? 'text-[#444b57]' : 'text-[#cfd5e2]'
                  }`}
                >
                  {plan.description}
                </p>
              </div>

              <div
                className={`relative mt-6 w-full border-b pb-5 ${
                  isPopular ? 'border-black/10' : 'border-white/14'
                }`}
              >
                <span
                  className={`block text-base font-medium line-through tabular-nums ${
                    isPopular ? 'text-[#68707d]' : 'text-white/50'
                  }`}
                >
                  Antes ${plan.originalPriceUsd}
                </span>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-5xl font-light tracking-[-0.05em] tabular-nums">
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

              <div className="relative mt-5 grid w-full grid-cols-3 gap-2 text-center">
                {[plan.limits.users, plan.limits.products, plan.limits.warehouses].map((limit) => (
                  <div
                    key={limit}
                    className={`rounded-xl px-2 py-2.5 text-xs font-medium leading-tight ${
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

              <ul className="relative mt-6 flex-1 space-y-2.5 text-[15px]">
                {plan.features.map((feature) => (
                  <li key={feature} className="flex items-start gap-2.5">
                    <span
                      className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full ${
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

              <div
                className={`relative mt-7 flex w-full items-center justify-center gap-2 rounded-full px-4 py-3 text-sm font-semibold transition-colors ${
                  isSelected
                    ? isPopular
                      ? 'bg-[#0b0d12] text-white'
                      : 'bg-[#a9c6ff] text-[#090b10]'
                    : isPopular
                      ? 'border border-[#0b0d12]/25 text-[#0b0d12]'
                      : 'border border-white/20 text-white/85'
                }`}
              >
                {isSelected && <Check className="h-4 w-4" />}
                <span>{isSelected ? 'Plan seleccionado' : `Seleccionar ${plan.name}`}</span>
              </div>
            </button>
          );
        })}
      </div>

      <div className="flex flex-col-reverse gap-3 border-t border-white/12 pt-6 sm:flex-row sm:items-center sm:justify-between">
        <button type="button" onClick={onBack} className="ms-btn ms-btn-ghost w-full sm:w-auto">
          <ArrowLeft className="h-4 w-4" />
          <span>Regresar a datos</span>
        </button>

        <button type="button" onClick={onNext} className="ms-btn ms-btn-chrome w-full sm:w-auto">
          <span>Continuar a contratación</span>
          <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    </section>
  );
}
