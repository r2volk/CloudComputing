import '@/styles/landing-motion.css';
import { useState } from 'react';
import type { FormEvent } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Eye,
  EyeOff,
  Lock,
  LogOut,
  ShieldCheck,
  User,
} from 'lucide-react';
import { ADMIN_CONFIG } from '@/config/site';
import type { AuthSession, LoginCredentials, LoginResult } from '@/hooks/useAuth';
import { describeSessionTarget } from '@/lib/authRouting';

interface LoginScreenProps {
  onAuthenticate: (credentials: LoginCredentials) => Promise<LoginResult>;
  isAuthenticated?: boolean;
  session?: AuthSession;
  onContinueSession?: () => void;
  onSwitchAccount?: () => void;
  onGoHome?: () => void;
  onGoRegister?: () => void;
}

export function LoginScreen({
  onAuthenticate,
  isAuthenticated = false,
  session,
  onContinueSession,
  onSwitchAccount,
  onGoHome,
  onGoRegister,
}: LoginScreenProps) {
  const [usuario, setUsuario] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  const hasActiveSession = Boolean(isAuthenticated && session?.id);
  const activeTarget = hasActiveSession && session ? describeSessionTarget(session) : null;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setErrorMessage('');

    const trimmedUser = usuario.trim();
    if (!trimmedUser || !password) {
      setErrorMessage('Ingresa tu usuario y contraseña para continuar.');
      return;
    }
    if (trimmedUser.length < 2) {
      setErrorMessage('El usuario debe tener al menos 2 caracteres.');
      return;
    }
    if (password.length < 8) {
      setErrorMessage('La contraseña debe tener al menos 8 caracteres.');
      return;
    }

    setIsLoading(true);
    const result = await onAuthenticate({ usuario: trimmedUser, password, remember });
    setIsLoading(false);

    if (!result.ok) {
      setErrorMessage(result.error ?? 'No se pudo iniciar sesión.');
    }
  };

  const inputClass =
    'w-full rounded-xl border border-white/18 bg-white/[0.05] py-3 text-base text-white placeholder:text-white/40 focus:border-[#a9c6ff] focus:outline-none focus:ring-2 focus:ring-[#a9c6ff]/20';

  return (
    <div className="ms-landing relative flex min-h-dvh flex-col overflow-x-clip bg-[#05060a] text-white antialiased">
      <div className="ms-grain" aria-hidden="true" />

      {/* Subtle skylight halo */}
      <div
        className="pointer-events-none absolute inset-x-0 top-0 h-[420px] bg-[radial-gradient(640px_circle_at_50%_0%,rgba(169,198,255,0.14),transparent_70%)]"
        aria-hidden="true"
      />

      {/* Minimalist top bar */}
      <header className="sticky top-0 z-40 border-b border-white/[0.08] bg-black/80 px-5 backdrop-blur-xl sm:px-8">
        <div className="mx-auto flex h-[76px] max-w-[1320px] items-center justify-between gap-4">
          <button
            type="button"
            onClick={onGoHome}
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
            {onGoHome && (
              <button
                type="button"
                onClick={onGoHome}
                className="inline-flex cursor-pointer items-center gap-1.5 text-[16px] font-medium text-white/75 transition-colors hover:text-white"
              >
                <ArrowLeft className="h-4 w-4" />
                <span className="hidden sm:inline">Volver al inicio</span>
              </button>
            )}
            {onGoRegister && (
              <button
                type="button"
                onClick={onGoRegister}
                className="cursor-pointer rounded-full bg-white px-5 py-2.5 text-[15px] font-medium text-[#090b10] transition-colors hover:bg-[#e5ecfa]"
              >
                Crear cuenta
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Main centered container */}
      <main className="relative z-10 flex flex-1 items-center justify-center px-4 py-12 sm:px-6 sm:py-16">
        {hasActiveSession && session && activeTarget ? (
          <section className="ms-step-enter ms-liquid-glass ms-liquid-glass--strong w-full max-w-[500px] rounded-[28px] p-7 sm:p-10">
            <span className="ms-mono text-xs tracking-[0.16em] text-[#a9c6ff] uppercase">
              Sesión activa detectada
            </span>
            <h1 className="ms-display mt-3 text-[clamp(1.85rem,4vw,2.6rem)] font-medium leading-[1.08] tracking-[-0.04em] text-white">
              Hola,{' '}
              <em className="ms-serif text-[1.08em] text-[#a9c6ff]">
                {session.nombre || session.usuario}.
              </em>
            </h1>
            <p className="mt-2.5 text-base text-[#cfd5e2]">
              Ya tienes una sesión iniciada en este navegador. Puedes continuar hacia tu panel o cambiar de cuenta.
            </p>

            <div className="mt-6 rounded-2xl border border-white/14 bg-white/[0.04] p-5">
              <div className="flex items-center gap-4">
                <span className="ms-mono flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-[#a9c6ff]/35 bg-[#a9c6ff]/15 text-sm font-semibold text-[#c9dcff]">
                  {session.usuario.slice(0, 2).toUpperCase()}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-base font-medium text-white">{session.nombre}</p>
                  <p className="ms-mono truncate text-xs text-[#c4cad8]">
                    {session.usuario} · {session.email}
                  </p>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3.5 text-xs">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#a9c6ff]/35 bg-[#a9c6ff]/10 px-3 py-1 font-medium text-[#c9dcff]">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  <span>{activeTarget.badge}</span>
                </span>
                <span className="ms-mono text-white/65">{session.rol}</span>
              </div>
            </div>

            <div className="mt-7 space-y-3">
              <button
                type="button"
                onClick={onContinueSession}
                className="ms-btn ms-btn-chrome w-full"
              >
                <span>Continuar al {activeTarget.destinationLabel.toLowerCase()}</span>
                <ArrowRight className="h-4 w-4" />
              </button>

              <button
                type="button"
                onClick={onSwitchAccount}
                className="ms-btn ms-btn-ghost w-full"
              >
                <LogOut className="h-4 w-4" />
                <span>Cambiar de cuenta</span>
              </button>
            </div>
          </section>
        ) : (
          <section className="ms-step-enter relative w-full max-w-[480px] overflow-hidden rounded-[28px] border border-white/14 bg-[#07090f] p-7 shadow-[0_28px_80px_rgba(0,0,0,0.65)] sm:p-10">
            <div
              className="pointer-events-none absolute inset-x-0 top-0 h-44 bg-[radial-gradient(460px_circle_at_50%_0%,rgba(169,198,255,0.14),transparent_70%)]"
              aria-hidden="true"
            />

            <div className="relative">
              <span className="ms-mono text-xs tracking-[0.16em] text-[#a9c6ff] uppercase">
                Acceso a la plataforma
              </span>
              <h1 className="ms-display mt-3 text-[clamp(2rem,4vw,2.75rem)] font-medium leading-[1.06] tracking-[-0.04em] text-white">
                Inicia sesión{' '}
                <em className="ms-serif text-[1.08em] text-[#a9c6ff]">en tu espacio.</em>
              </h1>
              <p className="mt-2.5 text-[15.5px] leading-relaxed text-[#cfd5e2]">
                Ingresa con tus credenciales. Tu panel se asigna automáticamente según tu cuenta y plan.
              </p>

              {errorMessage && (
                <div
                  role="alert"
                  className="mt-5 flex items-start gap-3 rounded-2xl border border-rose-400/40 bg-rose-500/10 p-4 text-sm text-rose-200"
                >
                  <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
                  <span>{errorMessage}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-5">
                <div>
                  <label
                    htmlFor="login-user"
                    className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
                  >
                    Usuario
                  </label>
                  <div className="relative">
                    <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-4 text-white/45">
                      <User className="h-4 w-4" />
                    </div>
                    <input
                      id="login-user"
                      type="text"
                      value={usuario}
                      onChange={(event) => {
                        setErrorMessage('');
                        setUsuario(event.target.value);
                      }}
                      required
                      minLength={2}
                      autoComplete="username"
                      placeholder="usuario o empresa/usuario"
                      className={`${inputClass} ms-mono pl-11 pr-4`}
                    />
                  </div>
                  <p className="mt-2 text-xs text-[#b8c0cf]">
                    Propietario SaaS: <span className="ms-mono text-white/90">usuario</span> · Empresa:{' '}
                    <span className="ms-mono text-[#a9c6ff]">codigo/usuario</span>
                  </p>
                </div>

                <div>
                  <label
                    htmlFor="login-password"
                    className="ms-mono mb-1.5 block text-xs tracking-[0.12em] text-[#cfd5e2] uppercase"
                  >
                    Contraseña
                  </label>
                  <div className="relative">
                    <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-4 text-white/45">
                      <Lock className="h-4 w-4" />
                    </div>
                    <input
                      id="login-password"
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(event) => {
                        setErrorMessage('');
                        setPassword(event.target.value);
                      }}
                      required
                      minLength={8}
                      autoComplete="current-password"
                      placeholder="••••••••••••"
                      className={`${inputClass} pl-11 pr-12`}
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
                </div>

                <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm text-[#cfd5e2] select-none">
                  <input
                    type="checkbox"
                    checked={remember}
                    onChange={(event) => setRemember(event.target.checked)}
                    className="h-5 w-5 shrink-0 cursor-pointer rounded border-white/30 bg-black accent-[#a9c6ff]"
                  />
                  <span>Mantener sesión iniciada en este dispositivo</span>
                </label>

                <button
                  type="submit"
                  disabled={isLoading}
                  className="ms-btn ms-btn-chrome w-full disabled:cursor-not-allowed disabled:opacity-70"
                >
                  {isLoading ? (
                    <span className="flex items-center gap-2">
                      <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#0b0d12] border-t-transparent" />
                      <span>Validando sesión...</span>
                    </span>
                  ) : (
                    <>
                      <span>Iniciar sesión</span>
                      <ArrowRight className="h-4 w-4" />
                    </>
                  )}
                </button>
              </form>

              <div className="mt-7 space-y-2.5 border-t border-white/12 pt-5 text-center text-sm text-[#cfd5e2]">
                {onGoRegister && (
                  <p>
                    ¿Tu empresa aún no tiene cuenta?{' '}
                    <button
                      type="button"
                      onClick={onGoRegister}
                      className="cursor-pointer font-medium text-[#a9c6ff] hover:underline"
                    >
                      Crear cuenta
                    </button>
                  </p>
                )}
                {onGoHome && (
                  <p>
                    <button
                      type="button"
                      onClick={onGoHome}
                      className="cursor-pointer text-xs text-white/65 transition-colors hover:text-white"
                    >
                      ← Regresar a la página principal
                    </button>
                  </p>
                )}
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
