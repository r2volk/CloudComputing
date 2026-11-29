import { useState, type FormEvent } from 'react';
import { Check, Edit3, PackageCheck, Plus, Trash2, Users, Warehouse } from 'lucide-react';
import { OwnerModal } from '@/components/owner/OwnerModal';
import { OwnerCard } from '@/components/owner/OwnerPrimitives';
import type { DemoCompany, DemoPlanConfig } from '@/types/ownerDashboard';

interface PlansSectionProps {
  plans: DemoPlanConfig[];
  companies: DemoCompany[];
  onSavePlan: (updatedPlan: DemoPlanConfig) => Promise<void>;
}

const PLAN_TOP_ACCENT: Record<string, string> = {
  basic: 'border-t-emerald-500',
  professional: 'border-t-violet-500',
  enterprise: 'border-t-blue-500',
};

export function PlansSection({ plans, companies, onSavePlan }: PlansSectionProps) {
  const [editingPlan, setEditingPlan] = useState<DemoPlanConfig | null>(null);
  const [draft, setDraft] = useState<DemoPlanConfig | null>(null);
  const [newBenefit, setNewBenefit] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');

  const openEditor = (plan: DemoPlanConfig) => {
    setEditingPlan(plan);
    setDraft({ ...plan, benefits: [...plan.benefits] });
    setNewBenefit('');
    setSaveError('');
  };

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    if (!draft || saving) return;
    setSaving(true);
    setSaveError('');
    try {
      await onSavePlan({
        ...draft,
        benefits: draft.benefits.map((b) => b.trim()).filter(Boolean),
      });
      setEditingPlan(null);
      setDraft(null);
    } catch (err) {
      setSaveError(
        err instanceof Error ? err.message : 'No se pudo guardar la configuración del plan.',
      );
    } finally {
      setSaving(false);
    }
  };

  const addBenefit = () => {
    const clean = newBenefit.trim();
    if (!clean || !draft) return;
    setDraft({ ...draft, benefits: [...draft.benefits, clean] });
    setNewBenefit('');
  };

  const removeBenefit = (idx: number) => {
    if (!draft) return;
    setDraft({ ...draft, benefits: draft.benefits.filter((_, i) => i !== idx) });
  };

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Planes comerciales
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Configura tarifas mensuales en USD, cuotas máximas y beneficios por nivel de suscripción.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {plans.map((plan) => {
          const subscribedCount = companies.filter((c) => c.planId === plan.id).length;
          const activeMrr = companies
            .filter(
              (c) =>
                c.planId === plan.id &&
                c.status === 'Activa' &&
                c.subscriptionStatus === 'Activa',
            )
            .reduce((acc) => acc + plan.priceMonthlyUsd, 0);

          return (
            <OwnerCard
              key={plan.id}
              className={`flex flex-col justify-between border-t-2 ${
                PLAN_TOP_ACCENT[plan.id] ?? 'border-t-blue-500'
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-xl font-semibold text-[#F4F5F7]">{plan.name}</h2>
                  {plan.popular && (
                    <span className="rounded-md border border-emerald-500/35 bg-emerald-500/12 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                      Más popular
                    </span>
                  )}
                </div>
                <p className="mt-1.5 text-sm leading-relaxed text-[#949AA8]">
                  {plan.tagline}
                </p>

                {/* Pricing block */}
                <div className="mt-5 border-b border-[#272A32] pb-5">
                  <div className="flex items-baseline gap-2.5">
                    <span className="text-4xl font-bold tracking-tight text-[#F4F5F7] tabular-nums">
                      ${plan.priceMonthlyUsd}
                    </span>
                    <span className="text-sm text-[#949AA8]">USD / mes</span>
                    {plan.compareAtUsd > plan.priceMonthlyUsd && (
                      <span className="text-sm text-[#6C7384] line-through tabular-nums">
                        ${plan.compareAtUsd}
                      </span>
                    )}
                  </div>
                  <p className="mt-2 text-xs font-medium text-blue-400">
                    {subscribedCount} empresas asignadas · ${activeMrr} USD/mes activo
                  </p>
                </div>

                {/* Quota tiles */}
                <div className="mt-5 grid grid-cols-3 gap-2.5 text-center">
                  <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
                    <Users className="mx-auto h-4 w-4 text-blue-400" />
                    <p className="mt-1.5 text-base font-semibold text-[#F4F5F7] tabular-nums">
                      {plan.maxUsers}
                    </p>
                    <p className="text-xs text-[#949AA8]">Usuarios</p>
                  </div>
                  <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
                    <PackageCheck className="mx-auto h-4 w-4 text-blue-400" />
                    <p className="mt-1.5 text-base font-semibold text-[#F4F5F7] tabular-nums">
                      {plan.maxProducts.toLocaleString('en-US')}
                    </p>
                    <p className="text-xs text-[#949AA8]">Productos</p>
                  </div>
                  <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
                    <Warehouse className="mx-auto h-4 w-4 text-blue-400" />
                    <p className="mt-1.5 text-base font-semibold text-[#F4F5F7] tabular-nums">
                      {plan.maxWarehouses}
                    </p>
                    <p className="text-xs text-[#949AA8]">Almacenes</p>
                  </div>
                </div>

                {/* Benefits */}
                <ul className="mt-5 space-y-2.5">
                  {plan.benefits.map((benefit, idx) => (
                    <li
                      key={`${plan.id}-b-${idx}`}
                      className="flex items-start gap-2.5 text-sm text-[#D5DAE4]"
                    >
                      <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                      <span>{benefit}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <button
                type="button"
                onClick={() => openEditor(plan)}
                className="mt-6 inline-flex w-full cursor-pointer items-center justify-center gap-2 rounded-lg border border-[#2E333E] bg-[#20232B] py-2.5 text-sm font-medium text-[#F4F5F7] transition-colors hover:border-[#3D4354] hover:bg-[#272B35]"
              >
                <Edit3 className="h-4 w-4" />
                Modificar precios y límites
              </button>
            </OwnerCard>
          );
        })}
      </div>

      {/* Edit plan modal */}
      <OwnerModal
        open={Boolean(editingPlan && draft)}
        onClose={() => {
          if (saving) return;
          setEditingPlan(null);
          setDraft(null);
        }}
        title={draft ? `Editar plan ${draft.name}` : 'Editar plan'}
        subtitle="Los cambios se guardan en MySQL y se reflejan en la página pública y nuevas contrataciones."
      >
        {draft && (
          <form onSubmit={(e) => void handleSave(e)} className="space-y-4">
            {saveError && (
              <div className="rounded-lg border border-rose-500/35 bg-rose-500/12 px-4 py-2.5 text-sm text-rose-200">
                {saveError}
              </div>
            )}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Precio mensual (USD)</span>
                <input
                  type="number"
                  min={1}
                  value={draft.priceMonthlyUsd}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      priceMonthlyUsd: Math.max(1, Number(e.target.value)),
                    })
                  }
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>

              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">
                  Precio anterior (tachado)
                </span>
                <input
                  type="number"
                  min={0}
                  value={draft.compareAtUsd}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      compareAtUsd: Math.max(0, Number(e.target.value)),
                    })
                  }
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Máx. usuarios</span>
                <input
                  type="number"
                  min={1}
                  value={draft.maxUsers}
                  onChange={(e) =>
                    setDraft({ ...draft, maxUsers: Math.max(1, Number(e.target.value)) })
                  }
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Máx. productos</span>
                <input
                  type="number"
                  min={10}
                  value={draft.maxProducts}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      maxProducts: Math.max(10, Number(e.target.value)),
                    })
                  }
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Máx. almacenes</span>
                <input
                  type="number"
                  min={1}
                  value={draft.maxWarehouses}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      maxWarehouses: Math.max(1, Number(e.target.value)),
                    })
                  }
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
            </div>

            <div className="space-y-2.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Beneficios incluidos</span>
              <div className="space-y-2">
                {draft.benefits.map((benefit, idx) => (
                  <div key={idx} className="flex items-center gap-2">
                    <input
                      type="text"
                      value={benefit}
                      onChange={(e) => {
                        const updated = [...draft.benefits];
                        updated[idx] = e.target.value;
                        setDraft({ ...draft, benefits: updated });
                      }}
                      className="h-9 flex-1 rounded-lg border border-[#2E333E] bg-[#14161B] px-3 text-sm text-[#F4F5F7]"
                    />
                    <button
                      type="button"
                      onClick={() => removeBenefit(idx)}
                      aria-label="Eliminar beneficio"
                      className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-rose-500/30 bg-rose-500/12 text-rose-300"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>

              <div className="flex items-center gap-2 pt-1">
                <input
                  type="text"
                  value={newBenefit}
                  onChange={(e) => setNewBenefit(e.target.value)}
                  placeholder="Agregar nuevo beneficio comercial..."
                  className="h-9 flex-1 rounded-lg border border-[#2E333E] bg-[#14161B] px-3 text-sm text-[#F4F5F7] placeholder-[#7A8191]"
                />
                <button
                  type="button"
                  onClick={addBenefit}
                  className="inline-flex h-9 cursor-pointer items-center gap-1 rounded-lg border border-[#2E333E] bg-[#20232B] px-3 text-xs font-medium text-[#F4F5F7] hover:bg-[#272B35]"
                >
                  <Plus className="h-4 w-4" />
                  Agregar
                </button>
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                disabled={saving}
                onClick={() => {
                  setEditingPlan(null);
                  setDraft(null);
                }}
                className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-sm font-medium text-[#C4C8D4] disabled:opacity-60"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="cursor-pointer rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
              >
                {saving ? 'Guardando...' : 'Guardar configuración'}
              </button>
            </div>
          </form>
        )}
      </OwnerModal>
    </div>
  );
}
