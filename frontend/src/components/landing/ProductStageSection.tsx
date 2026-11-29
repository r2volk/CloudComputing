import { HeroDashboardPreview } from '@/components/landing/HeroDashboardPreview';
import { ScrollManifesto } from '@/components/landing/ScrollManifesto';
import { MANIFESTO_WORDS, MARQUEE_ITEMS } from '@/data/landing';
import { useCountUp } from '@/hooks/useCountUp';
import { useReveal } from '@/hooks/useReveal';

export function ProductStageSection() {
  const statsReveal = useReveal<HTMLDivElement>();
  const stageReveal = useReveal<HTMLDivElement>();

  const assetsCount = useCountUp(15000, statsReveal.visible, 1400);
  const warehousesCount = useCountUp(10, statsReveal.visible, 1000);
  const uptimeWhole = useCountUp(99, statsReveal.visible, 1100);
  const isolationCount = useCountUp(100, statsReveal.visible, 1200);

  return (
    <section className="border-t border-white/10 bg-black py-16 text-white sm:py-24">
      {/* Infinite capability marquee */}
      <div className="ms-marquee border-b border-white/10 pb-8">
        <div className="ms-marquee-track">
          {[...MARQUEE_ITEMS, ...MARQUEE_ITEMS].map((item, index) => (
            <span
              key={`${item}-${index}`}
              className="inline-flex items-center gap-2.5 rounded-full border border-white/16 bg-white/[0.05] px-5 py-2 text-sm font-medium text-[#e0e5ef] sm:text-[15px]"
            >
              <span className="h-2 w-2 rounded-full bg-[#a9c6ff]" />
              <span>{item}</span>
            </span>
          ))}
        </div>
      </div>

      <div className="mx-auto max-w-[1320px] px-5 pt-16 sm:px-8 sm:pt-20 lg:px-10">
        <ScrollManifesto words={MANIFESTO_WORDS} />

        {/* Animated count-up metrics strip */}
        <div
          ref={statsReveal.ref}
          className={`ms-reveal mt-12 grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-white/15 bg-white/12 lg:grid-cols-4 ${
            statsReveal.visible ? 'is-visible' : ''
          }`}
        >
          {[
            {
              value: `${assetsCount.toLocaleString('en-US')}+`,
              label: 'Productos por empresa',
            },
            {
              value: `${warehousesCount}`,
              label: 'Almacenes conectados',
            },
            {
              value: `${uptimeWhole}.9%`,
              label: 'Disponibilidad en la nube',
            },
            {
              value: `${isolationCount}%`,
              label: 'Aislamiento de datos',
            },
          ].map((stat) => (
            <div key={stat.label} className="bg-[#07090f] px-6 py-7 sm:px-8">
              <p className="text-4xl font-light tracking-[-0.04em] text-white tabular-nums sm:text-5xl">
                {stat.value}
              </p>
              <p className="mt-2 text-sm font-medium text-[#d2d7e2] sm:text-base">
                {stat.label}
              </p>
            </div>
          ))}
        </div>

        <div
          ref={stageReveal.ref}
          className={`ms-reveal mt-12 sm:mt-16 ${stageReveal.visible ? 'is-visible' : ''}`}
        >
          <HeroDashboardPreview />
        </div>
      </div>
    </section>
  );
}
