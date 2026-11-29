import '@/styles/landing-motion.css';
import { useState } from 'react';
import { ArrowUpRight, CheckCircle2, FileText, QrCode, ShieldCheck } from 'lucide-react';
import { HeroDashboardPreview } from '@/components/landing/HeroDashboardPreview';
import { LandingFooter } from '@/components/landing/LandingFooter';
import { LandingHeader } from '@/components/landing/LandingHeader';
import { PRODUCT_USE_CASES } from '@/data/landing';
import { useReveal } from '@/hooks/useReveal';

interface ProductPageProps {
  isAuthenticated: boolean;
  onNavigate: (to: string) => void;
}

export function ProductPage({ isAuthenticated, onNavigate }: ProductPageProps) {
  const [selectedCaseId, setSelectedCaseId] = useState(PRODUCT_USE_CASES[0].id);
  const archReveal = useReveal<HTMLDivElement>();

  const activeCase =
    PRODUCT_USE_CASES.find((item) => item.id === selectedCaseId) ?? PRODUCT_USE_CASES[0];

  return (
    <div className="ms-landing relative flex min-h-dvh flex-col overflow-x-clip bg-black text-white antialiased">
      <div className="ms-grain" aria-hidden="true" />
      <LandingHeader currentPath="/producto" isAuthenticated={isAuthenticated} onNavigate={onNavigate} />

      <main className="flex-1 pt-32 pb-24 sm:pt-40">
        <div className="mx-auto max-w-[1320px] px-5 sm:px-8 lg:px-10">
          {/* Editorial product header */}
          <div className="flex flex-col justify-between gap-6 border-b border-white/12 pb-12 lg:flex-row lg:items-end">
            <div className="max-w-2xl">
              <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
                Producto en la nube
              </span>
              <h1 className="ms-display mt-3 text-[clamp(2.3rem,5vw,4.3rem)] font-medium leading-[1.04] tracking-[-0.045em] text-white">
                La plataforma{' '}
                <em className="ms-serif text-[1.08em] text-[#a9c6ff]">por dentro.</em>
              </h1>
              <p className="mt-4 max-w-xl text-base text-[#cfd5e2] sm:text-lg">
                Explora cómo tu equipo administra inventario, códigos QR, movimientos y cuotas desde cualquier navegador.
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => onNavigate('/planes')}
                className="ms-btn ms-btn-chrome"
              >
                <span>Ver planes</span>
                <ArrowUpRight className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Interactive platform showcase */}
          <div className="mt-12">
            <HeroDashboardPreview />
          </div>

          {/* Interactive use cases switcher */}
          <section className="mt-20 border-t border-white/12 pt-16 sm:mt-24">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
              <div>
                <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
                  Casos de uso
                </span>
                <h2 className="ms-display mt-3 text-3xl font-medium tracking-[-0.03em] text-white sm:text-4xl">
                  Adaptado a cada{' '}
                  <em className="ms-serif text-[1.08em] text-[#a9c6ff]">operación.</em>
                </h2>
              </div>
              <p className="max-w-md text-base text-[#cfd5e2]">
                Selecciona un escenario para ver cómo se organiza el trabajo en la nube.
              </p>
            </div>

            <div className="mt-10 grid gap-6 lg:grid-cols-12">
              <div className="grid gap-3 lg:col-span-5">
                {PRODUCT_USE_CASES.map((item) => {
                  const active = item.id === activeCase.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedCaseId(item.id)}
                      className={`cursor-pointer rounded-2xl border p-5 text-left transition-all ${
                        active
                          ? 'border-[#a9c6ff]/60 bg-[#0c111d] text-white shadow-lg'
                          : 'border-white/12 bg-[#07090f] text-white/80 hover:border-white/25 hover:text-white'
                      }`}
                    >
                      <span className="ms-mono text-xs tracking-[0.14em] text-[#a9c6ff] uppercase">
                        {item.tag}
                      </span>
                      <h3 className="mt-1.5 text-lg font-medium text-white">{item.title}</h3>
                    </button>
                  );
                })}
              </div>

              <article className="ms-liquid-glass flex flex-col justify-between rounded-[26px] p-7 sm:p-10 lg:col-span-7">
                <div>
                  <span className="ms-mono text-xs tracking-[0.16em] text-[#a9c6ff] uppercase sm:text-sm">
                    {activeCase.tag}
                  </span>
                  <h3 className="ms-display mt-3 text-2xl font-medium tracking-[-0.03em] text-white sm:text-4xl">
                    {activeCase.title}
                  </h3>
                  <p className="mt-3 text-base leading-relaxed text-[#cfd5e2] sm:text-lg">
                    {activeCase.summary}
                  </p>

                  <ul className="mt-6 space-y-3 text-base text-white/90">
                    {activeCase.highlights.map((point) => (
                      <li key={point} className="flex items-center gap-3">
                        <CheckCircle2 className="h-5 w-5 shrink-0 text-[#a9c6ff]" />
                        <span>{point}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="mt-8 flex flex-wrap items-center justify-between gap-4 border-t border-white/12 pt-6">
                  <div>
                    <p className="text-4xl font-light tracking-[-0.04em] text-white tabular-nums">
                      {activeCase.metricValue}
                    </p>
                    <p className="mt-1 text-sm text-[#cfd5e2]">{activeCase.metricLabel}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onNavigate('/planes')}
                    className="ms-btn ms-btn-chrome"
                  >
                    <span>Explorar planes</span>
                    <ArrowUpRight className="h-4 w-4" />
                  </button>
                </div>
              </article>
            </div>
          </section>

          {/* 3-pillar cloud architecture */}
          <div
            ref={archReveal.ref}
            className={`ms-reveal mt-16 grid gap-px overflow-hidden rounded-[24px] border border-white/14 bg-white/12 sm:grid-cols-3 ${
              archReveal.visible ? 'is-visible' : ''
            }`}
          >
            {[
              {
                icon: ShieldCheck,
                title: 'Entorno aislado por empresa',
                body: 'Cada organización tiene su propia base de datos, usuarios y archivos.',
              },
              {
                icon: QrCode,
                title: 'Escaneo QR integrado',
                body: 'Identifica activos y consulta su historial desde cualquier cámara.',
              },
              {
                icon: FileText,
                title: 'Reportes PDF y CSV',
                body: 'Exporta existencias y movimientos auditados en segundos.',
              },
            ].map((card) => {
              const Icon = card.icon;
              return (
                <article key={card.title} className="bg-[#07090f] p-7 sm:p-8">
                  <span className="flex h-11 w-11 items-center justify-center rounded-xl border border-white/15 bg-white/[0.05] text-[#a9c6ff]">
                    <Icon className="h-5 w-5" />
                  </span>
                  <h3 className="mt-5 text-lg font-medium text-white sm:text-xl">{card.title}</h3>
                  <p className="mt-2 text-[15.5px] leading-relaxed text-[#cfd5e2] sm:text-base">{card.body}</p>
                </article>
              );
            })}
          </div>
        </div>
      </main>

      <LandingFooter onNavigate={onNavigate} />
    </div>
  );
}
