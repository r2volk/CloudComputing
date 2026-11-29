import { useState } from 'react';
import type { FormEvent } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Building2,
  Check,
  ChevronDown,
  Eye,
  EyeOff,
  Sparkles,
} from 'lucide-react';
import type { PricingPlan } from '@/data/landing';
import type { OnboardingFormData } from '@/types/onboarding';

interface AccountStepProps {
  data: OnboardingFormData;
  activePlan: PricingPlan;
  preselectedFromUrl: boolean;
  onChange: (next: OnboardingFormData) => void;
  onNext: () => void;
  onJumpToPlan: () => void;
  onGoLogin: () => void;
}

const RESERVED_COMPANY_CODES = new Set([
  'legacy',
  'admin',
  'owner',
  'root',
  'saas',
  'api',
  'app',
  'empresa',
  'login',
  'register',
  'crear-cuenta',
  'planes',
  'soporte',
  'contacto',
  'producto',
  'system',
  'mysql',
]);

function slugifyCompanyCode(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 32);
}

function passwordStrength(password: string): { level: 0 | 1 | 2 | 3; label: string } {
  if (!password) return { level: 0, label: 'Mínimo 12 caracteres' };
  let score = 0;
  if (password.length >= 12) score += 1;
  if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score += 1;
  if (/\d/.test(password) || /[^A-Za-z0-9]/.test(password)) score += 1;
  if (score <= 1) return { level: 1, label: 'Básica' };
  if (score === 2) return { level: 2, label: 'Buena' };
  return { level: 3, label: 'Segura' };
}

export function AccountStep({
  data,
  activePlan,
  preselectedFromUrl,
  onChange,
  onNext,
  onJumpToPlan,
  onGoLogin,
}: AccountStepProps) {
  const [codeEdited, setCodeEdited] = useState(Boolean(data.companyCode));
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [showTermsPreview, setShowTermsPreview] = useState(false);
  const [error, setError] = useState('');

  const strength = passwordStrength(data.password);

  const updateField = <K extends keyof OnboardingFormData>(
    key: K,
    value: OnboardingFormData[K],
  ) => {
    setError('');
    onChange({ ...data, [key]: value });
  };

  const handleCompanyNameChange = (value: string) => {
    setError('');
    onChange({
      ...data,
      companyName: value,
      companyCode: codeEdited ? data.companyCode : slugifyCompanyCode(value),
    });
  };

  const fillDemoPreviewData = () => {
    setError('');
    setCodeEdited(true);
    onChange({
      adminFullName: 'Carlos Paredes Mendoza',
      companyName: 'Comercial Pacífico S.A.',
      companyCode: 'comercial-pacifico',
      email: 'cparedes@comercialpacifico.com',
      username: 'cparedes',
      password: 'ClaveDemo2026!',
      confirmPassword: 'ClaveDemo2026!',
      acceptTerms: true,
    });
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (data.adminFullName.trim().length < 3) {
      setError('Ingresa el nombre y apellidos del administrador (mínimo 3 caracteres).');
      return;
    }
    if (data.companyName.trim().length < 2) {
      setError('Ingresa el nombre de la empresa.');
      return;
    }
    if (!/^[a-z][a-z0-9-]{1,39}$/.test(data.companyCode)) {
      setError(
        'El código identificador debe iniciar con una letra y usar solo minúsculas, números o guiones (mínimo 2 caracteres).',
      );
      return;
    }
    if (RESERVED_COMPANY_CODES.has(data.companyCode)) {
      setError('Ese código identificador está reservado por la plataforma. Elige otro código para tu empresa.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email.trim())) {
      setError('Ingresa un correo electrónico válido.');
      return;
    }
    if (!/^[a-z0-9._-]{3,80}$/.test(data.username.trim().toLowerCase())) {
      setError(
        'El nombre de usuario debe tener entre 3 y 80 caracteres en minúsculas (letras, números, punto, guion o guion bajo, sin espacios ni "/").',
      );
      return;
    }
    if (data.password.length < 12) {
      setError('La contraseña debe tener al menos 12 caracteres.');
      return;
    }
    if (data.password !== data.confirmPassword) {
      setError('La confirmación de contraseña no coincide.');
      return;
    }
    if (!data.acceptTerms) {
      setError('Debes aceptar los términos y condiciones del servicio para continuar.');
      return;
    }
    setError('');
    onNext();
  };

  const inputClass =
    'w-full rounded-xl border border-white/18 bg-white/[0.05] px-4 py-3 text-base text-white placeholder:text-white/40 focus:border-[#a9c6ff] focus:outline-none focus:ring-2 focus:ring-[#a9c6ff]/20';

  return (
    <div className="grid items-start gap-8 lg:grid-cols-12">
      {/* Main registration form */}
      <section className="relative overflow-hidden rounded-[26px] border border-white/14 bg-[#07090f] p-6 sm:p-9 lg:col-span-8">
        <div
          className="pointer-events-none absolute inset-x-0 top-0 h-44 bg-[radial-gradient(520px_circle_at_50%_0%,rgba(169,198,255,0.12),transparent_70%)]"
          aria-hidden="true"
        />

        <div className="relative flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-5">
          <div>
            <span className="ms-mono text-xs tracking-[0.16em] text-[#a9c6ff] uppercase">
              Paso 01 · Datos iniciales
            </span>
            <h2 className="ms-display mt-1.5 text-2xl font-medium tracking-[-0.03em] text-white sm:text-3xl">
              Registro de cuenta empresarial
            </h2>
          </div>

          <button
            type="button"
            onClick={fillDemoPreviewData}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-white/18 bg-white/[0.05] px-3.5 py-2 text-xs font-medium text-[#c9dcff] transition-colors hover:border-[#a9c6ff]/50 hover:bg-[#a9c6ff]/15"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>Autocompletar ejemplo</span>
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="relative mt-5 flex items-start gap-3 rounded-2xl border border-rose-400/40 bg-rose-500/10 p-4 text-sm text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="relative mt-6 space-y-5">
          <div className="grid gap-5 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label
                htmlFor="ob-admin-name"
                className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
              >
                Nombre y apellidos del administrador
              </label>
              <input
                id="ob-admin-name"
                type="text"
                required
                value={data.adminFullName}
                onChange={(event) => updateField('adminFullName', event.target.value)}
                placeholder="Ej. Carlos Paredes Mendoza"
                className={inputClass}
              />
            </div>

            <div>
              <label
                htmlFor="ob-company"
                className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
              >
                Nombre de la empresa
              </label>
              <input
                id="ob-company"
                type="text"
                required
                value={data.companyName}
                onChange={(event) => handleCompanyNameChange(event.target.value)}
                placeholder="Ej. Comercial Pacífico S.A."
                className={inputClass}
              />
            </div>

            <div>
              <label
                htmlFor="ob-code"
                className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
              >
                Código identificador de empresa
              </label>
              <input
                id="ob-code"
                type="text"
                required
                value={data.companyCode}
                onChange={(event) => {
                  setCodeEdited(true);
                  updateField(
                    'companyCode',
                    event.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ''),
                  );
                }}
                placeholder="comercial-pacifico"
                className={`${inputClass} ms-mono`}
              />
            </div>

            <div>
              <label
                htmlFor="ob-email"
                className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
              >
                Correo electrónico
              </label>
              <input
                id="ob-email"
                type="email"
                required
                value={data.email}
                onChange={(event) => updateField('email', event.target.value)}
                placeholder="admin@empresa.com"
                className={inputClass}
              />
            </div>

            <div>
              <label
                htmlFor="ob-username"
                className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
              >
                Nombre de usuario
              </label>
              <input
                id="ob-username"
                type="text"
                required
                value={data.username}
                onChange={(event) =>
                  updateField('username', event.target.value.toLowerCase().replace(/\s+/g, ''))
                }
                placeholder="cparedes"
                className={`${inputClass} ms-mono`}
              />
            </div>

            <div>
              <label
                htmlFor="ob-password"
                className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
              >
                Contraseña
              </label>
              <div className="relative">
                <input
                  id="ob-password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={data.password}
                  onChange={(event) => updateField('password', event.target.value)}
                  placeholder="Mínimo 12 caracteres"
                  className={`${inputClass} pr-12`}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  className="absolute inset-y-0 right-0 flex w-12 cursor-pointer items-center justify-center text-white/65 hover:text-white"
                >
                  {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
                </button>
              </div>
              <div className="mt-2 flex items-center gap-2">
                <div className="grid flex-1 grid-cols-3 gap-1.5">
                  {[1, 2, 3].map((bar) => (
                    <span
                      key={bar}
                      className={`h-1.5 rounded-full transition-colors ${
                        strength.level >= bar
                          ? strength.level === 3
                            ? 'bg-emerald-400'
                            : strength.level === 2
                              ? 'bg-[#a9c6ff]'
                              : 'bg-amber-400'
                          : 'bg-white/15'
                      }`}
                    />
                  ))}
                </div>
                <span className="text-xs text-[#c4cad8]">{strength.label}</span>
              </div>
            </div>

            <div>
              <label
                htmlFor="ob-confirm"
                className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
              >
                Confirmar contraseña
              </label>
              <div className="relative">
                <input
                  id="ob-confirm"
                  type={showConfirm ? 'text' : 'password'}
                  required
                  value={data.confirmPassword}
                  onChange={(event) => updateField('confirmPassword', event.target.value)}
                  placeholder="Repite la contraseña"
                  className={`${inputClass} pr-12`}
                />
                <button
                  type="button"
                  onClick={() => setShowConfirm((prev) => !prev)}
                  aria-label={showConfirm ? 'Ocultar confirmación' : 'Mostrar confirmación'}
                  className="absolute inset-y-0 right-0 flex w-12 cursor-pointer items-center justify-center text-white/65 hover:text-white"
                >
                  {showConfirm ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
                </button>
              </div>
              {data.confirmPassword && (
                <p
                  className={`mt-2 text-xs ${
                    data.password === data.confirmPassword ? 'text-emerald-300' : 'text-amber-300'
                  }`}
                >
                  {data.password === data.confirmPassword
                    ? 'Las contraseñas coinciden.'
                    : 'Las contraseñas aún no coinciden.'}
                </p>
              )}
            </div>
          </div>

          {/* Terms and conditions */}
          <div className="rounded-2xl border border-white/12 bg-white/[0.03] p-4">
            <label className="flex cursor-pointer items-start gap-3 select-none">
              <input
                type="checkbox"
                checked={data.acceptTerms}
                onChange={(event) => updateField('acceptTerms', event.target.checked)}
                className="mt-1 h-5 w-5 shrink-0 cursor-pointer rounded border-white/30 bg-black accent-[#a9c6ff]"
              />
              <span className="text-sm leading-relaxed text-[#cfd5e2]">
                Acepto los{' '}
                <button
                  type="button"
                  onClick={() => setShowTermsPreview((prev) => !prev)}
                  className="inline-flex cursor-pointer items-center gap-1 font-medium text-[#a9c6ff] underline-offset-2 hover:underline"
                >
                  <span>términos y condiciones del servicio</span>
                  <ChevronDown
                    className={`h-3.5 w-3.5 transition-transform ${showTermsPreview ? 'rotate-180' : ''}`}
                  />
                </button>{' '}
                y confirmo que el pago del paso de contratación será simulado sin cargos bancarios reales.
              </span>
            </label>

            {showTermsPreview && (
              <p className="mt-3 border-t border-white/10 pt-3 text-xs leading-relaxed text-white/70">
                El servicio aprovisiona un espacio e inventario aislado por empresa bajo suscripción mensual en dólares americanos. Al finalizar la contratación simulada se creará tu empresa y cuenta administradora sin cobros reales.
              </p>
            )}
          </div>

          <div className="flex flex-col gap-3 pt-2 sm:flex-row sm:items-center sm:justify-between">
            <button type="submit" className="ms-btn ms-btn-chrome w-full sm:w-auto">
              <span>Continuar a selección de plan</span>
              <ArrowRight className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={onGoLogin}
              className="cursor-pointer text-sm font-medium text-[#a9c6ff] hover:underline"
            >
              ¿Ya tienes cuenta? Ir al panel
            </button>
          </div>
        </form>
      </section>

      {/* Side live preview card */}
      <aside className="space-y-4 lg:col-span-4">
        <div className="ms-liquid-glass rounded-[24px] p-6">
          <div className="flex items-center justify-between gap-2">
            <span className="ms-mono text-xs tracking-[0.14em] text-[#a9c6ff] uppercase">
              {preselectedFromUrl ? 'Plan preseleccionado' : 'Plan actual'}
            </span>
            <button
              type="button"
              onClick={onJumpToPlan}
              className="cursor-pointer text-xs font-medium text-[#a9c6ff] hover:underline"
            >
              Cambiar en paso 2
            </button>
          </div>

          <div className="mt-4 flex items-baseline justify-between border-b border-white/12 pb-4">
            <div>
              <h3 className="text-xl font-medium text-white">Plan {activePlan.name}</h3>
              <p className="mt-0.5 text-sm text-[#c4cad8]">{activePlan.audience}</p>
            </div>
            <div className="text-right tabular-nums">
              <span className="block text-xs text-white/45 line-through">
                ${activePlan.originalPriceUsd}
              </span>
              <span className="text-2xl font-light text-white">
                ${activePlan.priceUsd}
                <small className="ml-1 text-xs text-[#c4cad8]">/mes</small>
              </span>
            </div>
          </div>

          <ul className="mt-4 space-y-2.5 text-sm text-white/90">
            {[activePlan.limits.users, activePlan.limits.products, activePlan.limits.warehouses].map(
              (item) => (
                <li key={item} className="flex items-center gap-2.5">
                  <Check className="h-4 w-4 shrink-0 text-[#a9c6ff]" />
                  <span>{item}</span>
                </li>
              ),
            )}
          </ul>

          <div className="mt-6 rounded-2xl border border-white/12 bg-white/[0.04] p-4">
            <div className="flex items-center gap-2 text-xs font-medium text-[#a9c6ff]">
              <Building2 className="h-4 w-4" />
              <span>Acceso de tu equipo</span>
            </div>
            <p className="ms-mono mt-2 truncate text-sm font-medium text-white">
              {data.companyCode || 'codigo-empresa'}/{data.username || 'usuario'}
            </p>
            <p className="mt-1 text-xs text-[#c4cad8]">
              Identificador aislado en la nube para tu empresa.
            </p>
          </div>
        </div>
      </aside>
    </div>
  );
}
