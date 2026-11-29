import { useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { ADMIN_CONFIG } from '@/config/site';
import { FAQ_ITEMS } from '@/data/landing';
import type { PublicPlanApi } from '@/types/onboarding';

export function FaqSection() {
  const [openIndex, setOpenIndex] = useState<number | null>(0);
  const [dynamicPlanAnswer, setDynamicPlanAnswer] = useState<string | null>(null);

  useEffect(() => {
    if (!ADMIN_CONFIG.apiUrl) return;
    let active = true;
    void fetch(`${ADMIN_CONFIG.apiUrl}/saas/public-plans`, { credentials: 'include' })
      .then(async (res) => (res.ok ? ((await res.json()) as PublicPlanApi[]) : null))
      .then((plans) => {
        if (!active || !Array.isArray(plans) || plans.length === 0) return;
        const byId = new Map(plans.map((p) => [p.id, p]));
        const b = byId.get('basic');
        const pr = byId.get('professional');
        const e = byId.get('enterprise');
        if (!b || !pr || !e) return;
        setDynamicPlanAnswer(
          `Todos incluyen espacio en la nube, inventario con SKU/QR, movimientos y reportes. ` +
            `${b.name} cubre ${b.users} ${b.users === 1 ? 'usuario' : 'usuarios'}, ${b.products.toLocaleString('en-US')} ${b.products === 1 ? 'producto' : 'productos'} y ${b.warehouses} ${b.warehouses === 1 ? 'almacén' : 'almacenes'}; ` +
            `${pr.name} ${pr.users} ${pr.users === 1 ? 'usuario' : 'usuarios'}, ${pr.products.toLocaleString('en-US')} ${pr.products === 1 ? 'producto' : 'productos'} y ${pr.warehouses} ${pr.warehouses === 1 ? 'almacén' : 'almacenes'}; ` +
            `${e.name} ${e.users} ${e.users === 1 ? 'usuario' : 'usuarios'}, ${e.products.toLocaleString('en-US')} ${e.products === 1 ? 'producto' : 'productos'} y ${e.warehouses} ${e.warehouses === 1 ? 'almacén' : 'almacenes'}.`,
        );
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const items = FAQ_ITEMS.map((item, idx) =>
    idx === 0 && dynamicPlanAnswer ? { ...item, answer: dynamicPlanAnswer } : item,
  );

  return (
    <div id="faq">
      <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
        Preguntas frecuentes
      </span>
      <h2 className="ms-display mt-3 text-3xl font-medium tracking-[-0.03em] text-white sm:text-4xl">
        Dudas comunes.
      </h2>

      <div className="mt-6 divide-y divide-white/12 border-y border-white/12">
        {items.map((item, index) => {
          const isOpen = openIndex === index;
          return (
            <div key={item.question}>
              <button
                type="button"
                aria-expanded={isOpen}
                onClick={() => setOpenIndex(isOpen ? null : index)}
                className="flex w-full cursor-pointer items-center justify-between gap-4 py-5 text-left transition-colors hover:text-[#a9c6ff]"
              >
                <span className="text-base font-medium text-white sm:text-lg">
                  {item.question}
                </span>
                <span
                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/18 transition-transform duration-300 ${
                    isOpen ? 'rotate-45 border-[#a9c6ff]/50 bg-[#a9c6ff]/15 text-[#a9c6ff]' : 'text-white/80'
                  }`}
                >
                  <Plus className="h-4 w-4" />
                </span>
              </button>
              {isOpen && (
                <p className="pb-5 pr-8 text-[15px] leading-relaxed text-[#cfd5e2] sm:text-base">
                  {item.answer}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
