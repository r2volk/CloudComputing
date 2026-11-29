import type { ComponentType, MouseEvent } from 'react';
import {
  Boxes,
  Building2,
  Cloud,
  FileBarChart2,
  History,
  Layers,
  ShieldCheck,
  Users,
  Warehouse,
} from 'lucide-react';
import { LANDING_FEATURES } from '@/data/landing';
import type { FeatureIconKey } from '@/data/landing';
import { useReveal } from '@/hooks/useReveal';

const FEATURE_ICONS: Record<FeatureIconKey, ComponentType<{ className?: string }>> = {
  boxes: Boxes,
  warehouse: Warehouse,
  history: History,
  fileChart: FileBarChart2,
  users: Users,
  layers: Layers,
  building: Building2,
  shield: ShieldCheck,
  cloud: Cloud,
};

export function FeaturesSection() {
  const reveal = useReveal<HTMLDivElement>();

  const handleMouseMove = (event: MouseEvent<HTMLElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    event.currentTarget.style.setProperty('--mx', `${event.clientX - rect.left}px`);
    event.currentTarget.style.setProperty('--my', `${event.clientY - rect.top}px`);
  };

  return (
    <section id="funcionalidades" className="border-t border-white/10 bg-black py-20 text-white sm:py-28">
      <div ref={reveal.ref} className="mx-auto max-w-[1320px] px-5 sm:px-8 lg:px-10">
        <div
          className={`ms-reveal flex flex-col justify-between gap-4 sm:flex-row sm:items-end ${
            reveal.visible ? 'is-visible' : ''
          }`}
        >
          <div>
            <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
              Funcionalidades
            </span>
            <h2 className="ms-display mt-3 text-[clamp(2rem,4.4vw,3.4rem)] font-medium leading-[1.06] tracking-[-0.04em] text-white">
              Todo{' '}
              <em className="ms-serif text-[1.08em] text-[#a9c6ff]">bajo control.</em>
            </h2>
          </div>
          <p className="max-w-md text-base text-[#d2d7e2] sm:text-lg">
            Diseñado para gestionar activos, equipos y múltiples almacenes sin fricción.
          </p>
        </div>

        <div className="mt-10 grid gap-px overflow-hidden rounded-[24px] border border-white/14 bg-white/12 sm:grid-cols-2 lg:grid-cols-3">
          {LANDING_FEATURES.map((feature, idx) => {
            const Icon = FEATURE_ICONS[feature.icon];
            return (
              <article
                key={feature.id}
                onMouseMove={handleMouseMove}
                style={{ '--reveal-delay': `${idx * 65}ms` } as React.CSSProperties}
                className={`ms-spotlight-card ms-reveal group bg-[#07090f] p-7 transition-colors duration-200 hover:bg-[#0d111d] sm:p-8 ${
                  reveal.visible ? 'is-visible' : ''
                }`}
              >
                <span className="relative flex h-11 w-11 items-center justify-center rounded-xl border border-white/15 bg-white/[0.05] text-[#a9c6ff] transition-all duration-300 group-hover:scale-105 group-hover:bg-[#a9c6ff] group-hover:text-[#07090f]">
                  <Icon className="h-5 w-5" />
                </span>
                <h3 className="relative mt-5 text-lg font-medium tracking-[-0.02em] text-white sm:text-xl">
                  {feature.title}
                </h3>
                <p className="relative mt-2 text-[15.5px] leading-relaxed text-[#cfd5e2] sm:text-base">
                  {feature.description}
                </p>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
