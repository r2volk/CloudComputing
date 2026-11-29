import { Cloud, Database, Globe, Lock, ShieldCheck, TrendingUp } from 'lucide-react';
import { AmbientVideo } from '@/components/landing/AmbientVideo';
import { TRUST_CIRCUIT_VIDEO_URL, TRUST_PILLARS } from '@/data/landing';

const TRUST_ICONS = [Cloud, Lock, ShieldCheck, Database, TrendingUp, Globe];

export function TrustSection() {
  return (
    <section className="relative overflow-hidden border-b border-white/10 bg-black pt-28 pb-16 text-white sm:pt-36 sm:pb-20">
      <div className="pointer-events-none absolute inset-0 z-0">
        <AmbientVideo src={TRUST_CIRCUIT_VIDEO_URL} maxOpacity={0.5} />
        <div
          className="absolute inset-0 bg-gradient-to-b from-black/80 via-black/55 to-black"
          aria-hidden="true"
        />
      </div>

      <div className="relative z-10 mx-auto max-w-[1320px] px-5 sm:px-8 lg:px-10">
        <div className="max-w-2xl">
          <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
            Confianza y soporte
          </span>
          <h1 className="ms-display mt-3 text-[clamp(2.2rem,4.8vw,4rem)] font-medium leading-[1.05] tracking-[-0.045em] text-white">
            Seguridad en la nube{' '}
            <em className="ms-serif text-[1.08em] text-[#a9c6ff]">y atención directa.</em>
          </h1>
          <p className="mt-4 max-w-xl text-base text-[#cfd5e2] sm:text-lg">
            Resuelve dudas sobre el servicio o comunícate directamente con nuestro equipo.
          </p>
        </div>

        <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {TRUST_PILLARS.map((pillar, index) => {
            const Icon = TRUST_ICONS[index] ?? ShieldCheck;
            return (
              <article
                key={pillar.title}
                className="ms-liquid-glass rounded-[20px] p-6"
              >
                <div className="flex items-center gap-3">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-white/18 bg-white/[0.08] text-[#a9c6ff]">
                    <Icon className="h-5 w-5" />
                  </span>
                  <h2 className="text-base font-medium text-white sm:text-lg">{pillar.title}</h2>
                </div>
                <p className="mt-3 text-[15px] leading-relaxed text-[#cfd5e2] sm:text-base">
                  {pillar.description}
                </p>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
