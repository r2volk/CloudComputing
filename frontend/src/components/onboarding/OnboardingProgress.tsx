import { Check } from 'lucide-react';
import type { OnboardingStep } from '@/types/onboarding';

interface OnboardingProgressProps {
  currentStep: OnboardingStep;
  onStepSelect?: (step: OnboardingStep) => void;
}

const STEPS: Array<{ step: OnboardingStep; code: string; label: string }> = [
  { step: 1, code: '01', label: 'Cuenta empresarial' },
  { step: 2, code: '02', label: 'Selección de plan' },
  { step: 3, code: '03', label: 'Contratación' },
  { step: 4, code: '04', label: 'Confirmación' },
];

export function OnboardingProgress({ currentStep, onStepSelect }: OnboardingProgressProps) {
  const progressPct = ((currentStep - 1) / (STEPS.length - 1)) * 100;

  return (
    <nav aria-label="Progreso de registro" className="mb-10">
      {/* Progress bar */}
      <div className="relative mx-auto max-w-3xl">
        <div className="mb-4 h-1 w-full overflow-hidden rounded-full bg-white/12">
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#a9c6ff] to-white transition-[width] duration-500 ease-out"
            style={{ width: `${progressPct}%` }}
          />
        </div>

        <ol className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {STEPS.map((item) => {
            const isDone = currentStep > item.step;
            const isActive = currentStep === item.step;
            const canClick = Boolean(onStepSelect && isDone && currentStep < 4);

            return (
              <li key={item.step}>
                <button
                  type="button"
                  disabled={!canClick}
                  onClick={() => canClick && onStepSelect?.(item.step)}
                  className={`flex w-full items-center gap-3 rounded-2xl border px-4 py-3 text-left transition-all ${
                    isActive
                      ? 'border-[#a9c6ff]/65 bg-[#0d1322] text-white shadow-md'
                      : isDone
                        ? 'cursor-pointer border-emerald-400/35 bg-emerald-400/10 text-white hover:border-emerald-400/60'
                        : 'cursor-default border-white/10 bg-[#07090f] text-white/50'
                  }`}
                >
                  <span
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                      isDone
                        ? 'bg-emerald-400/20 text-emerald-300'
                        : isActive
                          ? 'bg-[#a9c6ff] text-[#090b10]'
                          : 'bg-white/10 text-white/60'
                    }`}
                  >
                    {isDone ? <Check className="h-4 w-4" /> : item.code}
                  </span>
                  <span className="min-w-0">
                    <span className="ms-mono block text-[11px] tracking-[0.12em] opacity-75 uppercase">
                      Paso {item.code}
                    </span>
                    <span className="block truncate text-sm font-medium">{item.label}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      </div>
    </nav>
  );
}
