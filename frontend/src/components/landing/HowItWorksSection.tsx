import { ArrowUpRight } from 'lucide-react';
import { HOW_IT_WORKS_STEPS } from '@/data/landing';
import { useReveal } from '@/hooks/useReveal';

interface HowItWorksSectionProps {
  onNavigate: (to: string) => void;
}

export function HowItWorksSection({ onNavigate }: HowItWorksSectionProps) {
  const reveal = useReveal<HTMLDivElement>();

  return (
    <section
      id="como-funciona"
      className="border-t border-white/10 bg-black py-20 text-white sm:py-28"
    >
      <div ref={reveal.ref} className="mx-auto max-w-[1320px] px-5 sm:px-8 lg:px-10">
        <div
          className={`ms-reveal flex flex-col justify-between gap-4 sm:flex-row sm:items-end ${
            reveal.visible ? 'is-visible' : ''
          }`}
        >
          <div>
            <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
              Cómo funciona
            </span>
            <h2 className="ms-display mt-3 text-[clamp(2rem,4.4vw,3.4rem)] font-medium leading-[1.06] tracking-[-0.04em] text-white">
              Listo en{' '}
              <em className="ms-serif text-[1.08em] text-[#a9c6ff]">cuatro pasos.</em>
            </h2>
          </div>
          <p className="max-w-md text-base text-[#d2d7e2] sm:text-lg">
            Activa tu entorno en minutos y empieza a operar con tu equipo.
          </p>
        </div>

        {/* Animated horizontal line across steps */}
        <div className="mt-10 hidden h-px w-full overflow-hidden bg-white/10 lg:block">
          <div
            className={`ms-step-line h-full w-full bg-gradient-to-r from-[#a9c6ff] via-white/80 to-[#a9c6ff]/30 ${
              reveal.visible ? 'is-visible' : ''
            }`}
          />
        </div>

        <div className="mt-6 grid gap-px overflow-hidden rounded-[24px] border border-white/14 bg-white/12 sm:grid-cols-2 lg:mt-4 lg:grid-cols-4">
          {HOW_IT_WORKS_STEPS.map((item, idx) => (
            <article
              key={item.step}
              style={{ '--reveal-delay': `${idx * 100}ms` } as React.CSSProperties}
              className={`ms-reveal bg-[#07090f] p-7 transition-colors duration-200 hover:bg-[#0d111d] sm:p-8 ${
                reveal.visible ? 'is-visible' : ''
              }`}
            >
              <span className="ms-mono text-3xl font-light tracking-[-0.04em] text-[#a9c6ff]">
                {item.step}
              </span>
              <h3 className="mt-6 text-lg font-medium tracking-[-0.02em] text-white sm:text-xl">
                {item.title}
              </h3>
              <p className="mt-2 text-[15.5px] leading-relaxed text-[#cfd5e2] sm:text-base">
                {item.description}
              </p>
            </article>
          ))}
        </div>

        {/* Clean closing CTA block to Pricing or Account Creation */}
        <div
          className={`ms-reveal mt-12 flex flex-col items-start justify-between gap-6 rounded-[24px] border border-white/14 bg-[#080b12] p-7 sm:flex-row sm:items-center sm:p-10 ${
            reveal.visible ? 'is-visible' : ''
          }`}
        >
          <div>
            <h3 className="ms-display text-2xl font-medium tracking-[-0.03em] text-white sm:text-3xl">
              Elige el plan ideal para tu empresa.
            </h3>
            <p className="mt-2 text-base text-[#cfd5e2] sm:text-lg">
              Planes mensuales con descuento desde $29 USD según usuarios, productos y almacenes.
            </p>
          </div>

          <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
            <button
              type="button"
              onClick={() => onNavigate('/planes')}
              className="ms-btn ms-btn-chrome w-full sm:w-auto"
            >
              <span>Ver planes</span>
              <ArrowUpRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => onNavigate('/crear-cuenta')}
              className="ms-btn ms-btn-ghost w-full sm:w-auto"
            >
              <span>Crear cuenta</span>
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
