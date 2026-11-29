import '@/styles/landing-motion.css';
import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import { AccountStep } from '@/components/onboarding/AccountStep';
import { CheckoutStep } from '@/components/onboarding/CheckoutStep';
import { ConfirmationStep } from '@/components/onboarding/ConfirmationStep';
import { OnboardingProgress } from '@/components/onboarding/OnboardingProgress';
import { PlanStep } from '@/components/onboarding/PlanStep';
import { ADMIN_CONFIG } from '@/config/site';
import { PRICING_PLANS } from '@/data/landing';
import type { PlanId, PricingPlan } from '@/data/landing';
import type { AuthSession, LoginCredentials, LoginResult } from '@/hooks/useAuth';
import { extractApiErrorMessage } from '@/lib/apiErrors';
import { resolveDashboardRoute } from '@/lib/authRouting';
import type {
  OnboardingFormData,
  OnboardingStep,
  PublicPlanApi,
  PublicRegistrationPayload,
  PublicRegistrationResponse,
  SimulatedPaymentMethod,
} from '@/types/onboarding';

interface CreateAccountPageProps {
  search: string;
  isAuthenticated: boolean;
  session?: AuthSession;
  onAuthenticate: (credentials: LoginCredentials) => Promise<LoginResult>;
  onNavigate: (to: string, options?: { replace?: boolean }) => void;
}

function parsePlanFromSearch(search: string): { planId: PlanId; preselected: boolean } {
  const params = new URLSearchParams(search);
  const rawPlan = params.get('plan');
  if (rawPlan === 'basic' || rawPlan === 'professional' || rawPlan === 'enterprise') {
    return { planId: rawPlan, preselected: true };
  }
  return { planId: 'basic', preselected: false };
}

const INITIAL_FORM_DATA: OnboardingFormData = {
  adminFullName: '',
  companyName: '',
  companyCode: '',
  email: '',
  username: '',
  password: '',
  confirmPassword: '',
  acceptTerms: false,
};

function formatUsersLimit(users: number): string {
  return `${users.toLocaleString('en-US')} ${users === 1 ? 'usuario' : 'usuarios'}`;
}

function formatProductsLimit(products: number): string {
  return `${products.toLocaleString('en-US')} ${products === 1 ? 'producto' : 'productos'}`;
}

function formatWarehousesLimit(warehouses: number): string {
  return `${warehouses.toLocaleString('en-US')} ${warehouses === 1 ? 'almacén' : 'almacenes'}`;
}

function mergeServerPlans(base: PricingPlan[], remote: PublicPlanApi[]): PricingPlan[] {
  const byId = new Map(remote.map((item) => [item.id, item]));
  return base.map((plan) => {
    const serverPlan = byId.get(plan.id);
    if (!serverPlan) return plan;
    const priceUsd =
      typeof serverPlan.price_monthly_usd === 'number' && serverPlan.price_monthly_usd > 0
        ? serverPlan.price_monthly_usd
        : plan.priceUsd;
    const originalPriceUsd =
      typeof serverPlan.compare_at_usd === 'number' && serverPlan.compare_at_usd > 0
        ? serverPlan.compare_at_usd
        : plan.originalPriceUsd;
    return {
      ...plan,
      name: serverPlan.name || plan.name,
      priceUsd,
      originalPriceUsd,
      limits: {
        users: formatUsersLimit(serverPlan.users),
        products: formatProductsLimit(serverPlan.products),
        warehouses: formatWarehousesLimit(serverPlan.warehouses),
      },
      features:
        Array.isArray(serverPlan.benefits) && serverPlan.benefits.length > 0
          ? serverPlan.benefits
          : plan.features,
    };
  });
}

export function CreateAccountPage({
  search,
  isAuthenticated,
  session,
  onAuthenticate,
  onNavigate,
}: CreateAccountPageProps) {
  const parsed = useMemo(() => parsePlanFromSearch(search), [search]);

  const [step, setStep] = useState<OnboardingStep>(1);
  const [plans, setPlans] = useState<PricingPlan[]>(PRICING_PLANS);
  const [selectedPlan, setSelectedPlan] = useState<PlanId>(parsed.planId);
  const [formData, setFormData] = useState<OnboardingFormData>(INITIAL_FORM_DATA);
  const [paymentMethod, setPaymentMethod] = useState<SimulatedPaymentMethod>('card_sim');
  const [simulationRef] = useState(
    () => `SIM-2026-${Math.floor(1000 + Math.random() * 9000)}`,
  );
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [registrationResult, setRegistrationResult] =
    useState<PublicRegistrationResponse | null>(null);
  const [enteringDashboard, setEnteringDashboard] = useState(false);
  const [accessError, setAccessError] = useState('');

  useEffect(() => {
    setSelectedPlan(parsed.planId);
  }, [parsed.planId]);

  useEffect(() => {
    if (!ADMIN_CONFIG.apiUrl) return;
    let active = true;
    void fetch(`${ADMIN_CONFIG.apiUrl}/saas/public-plans`, { credentials: 'include' })
      .then(async (response) => {
        if (!response.ok) return null;
        return (await response.json()) as PublicPlanApi[];
      })
      .then((remote) => {
        if (active && Array.isArray(remote) && remote.length > 0) {
          setPlans(mergeServerPlans(PRICING_PLANS, remote));
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const activePlan =
    plans.find((item) => item.id === selectedPlan) ?? plans[0];

  const goToStep = (nextStep: OnboardingStep) => {
    setSubmitError('');
    setStep(nextStep);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const goDashboardOrLogin = () => {
    if (isAuthenticated && session?.id) {
      onNavigate(resolveDashboardRoute(session));
      return;
    }
    onNavigate('/login');
  };

  const handleConfirmRegistration = async () => {
    if (submitting) return;
    if (!ADMIN_CONFIG.apiUrl) {
      setSubmitError('La URL del backend no está configurada (VITE_API_URL).');
      return;
    }
    setSubmitting(true);
    setSubmitError('');

    const payload: PublicRegistrationPayload = {
      admin_full_name: formData.adminFullName.trim(),
      company_name: formData.companyName.trim(),
      company_code: formData.companyCode.trim().toLowerCase(),
      email: formData.email.trim().toLowerCase(),
      username: formData.username.trim().toLowerCase(),
      password: formData.password,
      plan_id: selectedPlan,
      cycle: 'monthly',
      payment_method: paymentMethod,
      simulated_payment_confirmed: true,
      accept_terms: true,
    };

    try {
      const response = await fetch(`${ADMIN_CONFIG.apiUrl}/saas/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(payload),
      });

      let body: unknown = null;
      try {
        body = await response.json();
      } catch {
        // Sin cuerpo JSON.
      }

      if (!response.ok) {
        const fallback =
          response.status === 409
            ? 'Ya existe una empresa registrada con ese código identificador.'
            : response.status === 422
              ? 'Revisa los datos ingresados en el formulario de registro.'
              : 'No se pudo completar el registro de la empresa. Intenta nuevamente.';
        setSubmitError(extractApiErrorMessage(body, fallback));
        return;
      }

      setRegistrationResult(body as PublicRegistrationResponse);
      setStep(4);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch {
      setSubmitError(
        'No se pudo conectar con el servidor. Verifica que la API esté disponible e inténtalo de nuevo.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleAccessNewDashboard = async () => {
    if (enteringDashboard) return;
    if (!registrationResult) {
      goDashboardOrLogin();
      return;
    }
    setEnteringDashboard(true);
    setAccessError('');
    const result = await onAuthenticate({
      usuario: registrationResult.admin.login_identifier,
      password: formData.password,
      remember: false,
    });
    setEnteringDashboard(false);
    if (!result.ok) {
      setAccessError(
        result.error ??
          `No se pudo iniciar sesión automáticamente. Usa ${registrationResult.admin.login_identifier} en Iniciar sesión.`,
      );
    }
  };

  return (
    <div className="ms-landing relative flex min-h-dvh flex-col overflow-x-clip bg-[#05060a] text-white antialiased">
      <div className="ms-grain" aria-hidden="true" />

      <header className="sticky top-0 z-40 border-b border-white/[0.08] bg-black/80 px-5 backdrop-blur-xl sm:px-8">
        <div className="mx-auto flex h-[76px] max-w-[1320px] items-center justify-between gap-4">
          <button
            type="button"
            onClick={() => onNavigate('/')}
            className="inline-flex cursor-pointer items-center gap-3 text-[18px] font-medium tracking-[-0.025em] text-white transition-opacity hover:opacity-85"
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect
                x="3.5"
                y="3.5"
                width="17"
                height="17"
                rx="4.5"
                stroke="currentColor"
                strokeWidth="1.7"
              />
              <path
                d="M8.5 12h7M12 8.5v7"
                stroke="#a9c6ff"
                strokeWidth="1.7"
                strokeLinecap="round"
              />
            </svg>
            <span>{ADMIN_CONFIG.name}</span>
          </button>

          <div className="flex items-center gap-6">
            <button
              type="button"
              onClick={() => onNavigate('/planes')}
              className="hidden cursor-pointer text-[16px] font-medium text-white/75 transition-colors hover:text-white sm:inline-flex"
            >
              Ver planes
            </button>
            <button
              type="button"
              onClick={() => onNavigate('/')}
              className="inline-flex cursor-pointer items-center gap-1.5 text-[16px] font-medium text-white/75 transition-colors hover:text-white"
            >
              <ArrowLeft className="h-4 w-4" />
              <span className="hidden sm:inline">Inicio</span>
            </button>
            <button
              type="button"
              onClick={() => onNavigate('/login')}
              className="cursor-pointer rounded-full bg-white px-5 py-2.5 text-[15px] font-medium text-[#090b10] transition-colors hover:bg-[#e5ecfa]"
            >
              Ir al panel
            </button>
          </div>
        </div>
      </header>

      <main className="relative z-10 mx-auto w-full max-w-[1320px] flex-1 px-4 py-10 sm:px-8 sm:py-14 lg:px-10">
        {step < 4 && (
          <div className="mb-8 text-center">
            <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
              Alta de empresa · Pago simulado
            </span>
            <h1 className="ms-display mt-3 text-[clamp(2rem,4.4vw,3.4rem)] font-medium leading-[1.06] tracking-[-0.04em] text-white">
              Activa tu espacio{' '}
              <em className="ms-serif text-[1.08em] text-[#a9c6ff]">en la nube.</em>
            </h1>
          </div>
        )}

        <OnboardingProgress
          currentStep={step}
          onStepSelect={(target) => {
            if (target < step && step < 4) goToStep(target);
          }}
        />

        <div key={step} className="ms-step-enter">
          {step === 1 && (
            <AccountStep
              data={formData}
              activePlan={activePlan}
              preselectedFromUrl={parsed.preselected}
              onChange={setFormData}
              onNext={() => goToStep(2)}
              onJumpToPlan={() => goToStep(2)}
              onGoLogin={goDashboardOrLogin}
            />
          )}

          {step === 2 && (
            <PlanStep
              plans={plans}
              selectedPlan={selectedPlan}
              preselectedFromUrl={parsed.preselected}
              onSelectPlan={setSelectedPlan}
              onBack={() => goToStep(1)}
              onNext={() => goToStep(3)}
            />
          )}

          {step === 3 && (
            <CheckoutStep
              data={formData}
              plan={activePlan}
              paymentMethod={paymentMethod}
              simulationRef={simulationRef}
              submitting={submitting}
              submitError={submitError}
              onClearError={() => setSubmitError('')}
              onChangePaymentMethod={setPaymentMethod}
              onEditAccount={() => goToStep(1)}
              onBack={() => goToStep(2)}
              onConfirm={handleConfirmRegistration}
            />
          )}

          {step === 4 && (
            <ConfirmationStep
              data={formData}
              plan={activePlan}
              paymentMethod={paymentMethod}
              simulationRef={simulationRef}
              registration={registrationResult}
              enteringDashboard={enteringDashboard}
              accessError={accessError}
              onAccessDashboard={() => void handleAccessNewDashboard()}
              onGoHome={() => onNavigate('/')}
            />
          )}
        </div>
      </main>
    </div>
  );
}
