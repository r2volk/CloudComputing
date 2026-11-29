import '@/styles/landing-motion.css';
import { FeaturesSection } from '@/components/landing/FeaturesSection';
import { HeroSection } from '@/components/landing/HeroSection';
import { HowItWorksSection } from '@/components/landing/HowItWorksSection';
import { LandingFooter } from '@/components/landing/LandingFooter';
import { LandingHeader } from '@/components/landing/LandingHeader';
import { ProductStageSection } from '@/components/landing/ProductStageSection';

interface LandingPageProps {
  isAuthenticated: boolean;
  onNavigate: (to: string) => void;
}

export function LandingPage({ isAuthenticated, onNavigate }: LandingPageProps) {
  return (
    <div className="ms-landing relative min-h-dvh overflow-x-clip bg-black text-white antialiased">
      <div className="ms-grain" aria-hidden="true" />
      <LandingHeader currentPath="/" isAuthenticated={isAuthenticated} onNavigate={onNavigate} />

      <main>
        <HeroSection isAuthenticated={isAuthenticated} onNavigate={onNavigate} />
        <ProductStageSection />
        <FeaturesSection />
        <HowItWorksSection onNavigate={onNavigate} />
      </main>

      <LandingFooter onNavigate={onNavigate} />
    </div>
  );
}
