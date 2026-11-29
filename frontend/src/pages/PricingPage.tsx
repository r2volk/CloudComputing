import '@/styles/landing-motion.css';
import { ArrowUpRight } from 'lucide-react';
import { LandingFooter } from '@/components/landing/LandingFooter';
import { LandingHeader } from '@/components/landing/LandingHeader';
import { PricingSection } from '@/components/landing/PricingSection';

interface PricingPageProps {
  isAuthenticated: boolean;
  onNavigate: (to: string) => void;
}

export function PricingPage({ isAuthenticated, onNavigate }: PricingPageProps) {
  return (
    <div className="ms-landing relative flex min-h-dvh flex-col overflow-x-clip bg-black text-white antialiased">
      <div className="ms-grain" aria-hidden="true" />
      <LandingHeader currentPath="/planes" isAuthenticated={isAuthenticated} onNavigate={onNavigate} />

      <main className="flex-1 pt-32 sm:pt-40">
        <div className="mx-auto max-w-[1320px] px-5 pb-12 text-center sm:px-8 sm:pb-16 lg:px-10">
          <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
            Precios promocionales · USD / mes
          </span>
          <h1 className="ms-display mt-3 text-[clamp(2.3rem,5vw,4.3rem)] font-medium leading-[1.04] tracking-[-0.045em] text-white">
            Planes{' '}
            <em className="ms-serif text-[1.08em] text-[#a9c6ff]">para cada etapa.</em>
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-base text-[#cfd5e2] sm:text-lg">
            Cada suscripción incluye espacio aislado en la nube para tu empresa y actualización sin perder historial.
          </p>
        </div>

        <PricingSection onNavigate={onNavigate} />

        <div className="mx-auto max-w-[1320px] px-5 pb-20 text-center sm:px-8 lg:px-10">
          <button
            type="button"
            onClick={() => onNavigate('/soporte')}
            className="inline-flex cursor-pointer items-center gap-1.5 text-base text-[#cfd5e2] transition-colors hover:text-[#a9c6ff]"
          >
            <span>¿Dudas sobre los planes? Consulta las preguntas frecuentes o contáctanos</span>
            <ArrowUpRight className="h-4 w-4" />
          </button>
        </div>
      </main>

      <LandingFooter onNavigate={onNavigate} />
    </div>
  );
}
