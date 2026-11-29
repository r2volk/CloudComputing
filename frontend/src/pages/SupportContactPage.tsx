import '@/styles/landing-motion.css';
import { ContactDemoSection } from '@/components/landing/ContactDemoSection';
import { FaqSection } from '@/components/landing/FaqSection';
import { LandingFooter } from '@/components/landing/LandingFooter';
import { LandingHeader } from '@/components/landing/LandingHeader';
import { TrustSection } from '@/components/landing/TrustSection';

interface SupportContactPageProps {
  isAuthenticated: boolean;
  onNavigate: (to: string) => void;
}

export function SupportContactPage({ isAuthenticated, onNavigate }: SupportContactPageProps) {
  return (
    <div className="ms-landing relative flex min-h-dvh flex-col overflow-x-clip bg-black text-white antialiased">
      <div className="ms-grain" aria-hidden="true" />
      <LandingHeader currentPath="/soporte" isAuthenticated={isAuthenticated} onNavigate={onNavigate} />

      <main className="flex-1">
        <TrustSection />

        <section className="bg-black py-16 sm:py-24">
          <div className="mx-auto grid max-w-[1320px] items-start gap-12 px-5 sm:px-8 lg:grid-cols-12 lg:px-10">
            <div className="lg:col-span-6">
              <FaqSection />
            </div>
            <div className="lg:col-span-6">
              <ContactDemoSection onNavigate={onNavigate} />
            </div>
          </div>
        </section>
      </main>

      <LandingFooter onNavigate={onNavigate} />
    </div>
  );
}
