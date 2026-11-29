import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { ArrowUpRight, CheckCircle2, Send } from 'lucide-react';
import { ADMIN_CONFIG } from '@/config/site';
import { PRICING_PLANS } from '@/data/landing';
import { extractApiErrorMessage } from '@/lib/apiErrors';
import type { PublicPlanApi } from '@/types/onboarding';

interface ContactDemoSectionProps {
  onNavigate: (to: string) => void;
}

interface PlanOption {
  id: string;
  name: string;
  priceUsd: number;
}

export function ContactDemoSection({ onNavigate }: ContactDemoSectionProps) {
  const [name, setName] = useState('');
  const [company, setCompany] = useState('');
  const [email, setEmail] = useState('');
  const [plan, setPlan] = useState('basic');
  const [message, setMessage] = useState('');
  const [website, setWebsite] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [submittedRef, setSubmittedRef] = useState('');
  const [submittedSnapshot, setSubmittedSnapshot] = useState<{
    name: string;
    company: string;
    email: string;
  } | null>(null);
  const [planOptions, setPlanOptions] = useState<PlanOption[]>(() =>
    PRICING_PLANS.map((item) => ({
      id: item.id,
      name: item.name,
      priceUsd: item.priceUsd,
    })),
  );

  useEffect(() => {
    if (!ADMIN_CONFIG.apiUrl) return;
    let active = true;
    void fetch(`${ADMIN_CONFIG.apiUrl}/saas/public-plans`, { credentials: 'include' })
      .then(async (res) => (res.ok ? ((await res.json()) as PublicPlanApi[]) : null))
      .then((rows) => {
        if (!active || !Array.isArray(rows) || rows.length === 0) return;
        setPlanOptions(
          rows.map((p) => ({
            id: p.id,
            name: p.name,
            priceUsd: p.price_monthly_usd,
          })),
        );
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return;
    setErrorMessage('');

    const cleanName = name.trim();
    const cleanCompany = company.trim();
    const cleanEmail = email.trim();
    const cleanMessage = message.trim();

    if (cleanName.length < 2) {
      setErrorMessage('Ingresa tu nombre completo (mínimo 2 caracteres).');
      return;
    }
    if (cleanCompany.length < 2) {
      setErrorMessage('Ingresa el nombre de tu empresa (mínimo 2 caracteres).');
      return;
    }
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setErrorMessage('Ingresa un correo electrónico válido.');
      return;
    }
    if (cleanMessage.length < 10) {
      setErrorMessage('Cuéntanos brevemente tu consulta (mínimo 10 caracteres).');
      return;
    }
    if (!ADMIN_CONFIG.apiUrl) {
      setErrorMessage('El servicio de contacto no está disponible en este momento.');
      return;
    }

    setSubmitting(true);
    try {
      const response = await fetch(`${ADMIN_CONFIG.apiUrl}/saas/contact`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          name: cleanName,
          company: cleanCompany,
          email: cleanEmail,
          plan_id: plan,
          message: cleanMessage,
          website,
        }),
      });
      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        setErrorMessage(
          extractApiErrorMessage(payload, 'No se pudo registrar tu solicitud. Inténtalo de nuevo.'),
        );
        return;
      }
      setSubmittedRef((payload as { reference?: string } | null)?.reference ?? '');
      setSubmittedSnapshot({ name: cleanName, company: cleanCompany, email: cleanEmail });
      setMessage('');
    } catch {
      setErrorMessage('No pudimos conectar con el servidor. Verifica tu conexión e inténtalo de nuevo.');
    } finally {
      setSubmitting(false);
    }
  };

  const inputClass =
    'w-full rounded-xl border border-white/18 bg-white/[0.05] px-4 py-3 text-base text-white placeholder:text-white/45 focus:border-[#a9c6ff] focus:outline-none focus:ring-2 focus:ring-[#a9c6ff]/20';

  return (
    <div id="contacto" className="relative overflow-hidden rounded-[26px] border border-white/14 bg-[#07090f] p-7 sm:p-9">
      <div
        className="pointer-events-none absolute inset-x-0 top-0 h-40 bg-[radial-gradient(480px_circle_at_50%_0%,rgba(169,198,255,0.14),transparent_70%)]"
        aria-hidden="true"
      />

      <div className="relative">
        <span className="ms-mono text-xs tracking-[0.18em] text-[#a9c6ff] uppercase sm:text-sm">
          Contacto
        </span>
        <h2 className="ms-display mt-3 text-3xl font-medium tracking-[-0.03em] text-white sm:text-4xl">
          Comunícate con nosotros.
        </h2>
        <p className="mt-2 text-sm text-[#cfd5e2] sm:text-base">
          Escríbenos tus consultas sobre planes o funcionamiento y las revisaremos en el panel administrativo.
        </p>

        {submittedSnapshot ? (
          <div className="mt-6 rounded-2xl border border-emerald-400/35 bg-emerald-400/10 p-6">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-400/15 text-emerald-300">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h3 className="mt-4 text-xl font-medium text-white">Solicitud registrada</h3>
            <p className="mt-2 text-sm leading-relaxed text-white/85 sm:text-base">
              Gracias, <strong>{submittedSnapshot.name}</strong>. Guardamos la consulta de{' '}
              <strong>{submittedSnapshot.company}</strong> ({submittedSnapshot.email}) en la plataforma
              para revisión del equipo comercial.
            </p>
            {submittedRef && (
              <p className="ms-mono mt-2 text-xs text-emerald-200/90">
                Código de referencia: {submittedRef}
              </p>
            )}
            <div className="mt-5 flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => onNavigate(`/crear-cuenta?plan=${plan}`)}
                className="ms-btn ms-btn-chrome"
              >
                <span>Crear cuenta</span>
                <ArrowUpRight className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setSubmittedSnapshot(null);
                  setSubmittedRef('');
                  setErrorMessage('');
                }}
                className="ms-btn ms-btn-ghost"
              >
                <span>Registrar otra consulta</span>
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 grid gap-4 sm:grid-cols-2">
            {errorMessage && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/15 px-4 py-3 text-sm text-rose-200 sm:col-span-2">
                {errorMessage}
              </div>
            )}

            <input
              type="text"
              tabIndex={-1}
              autoComplete="off"
              aria-hidden="true"
              value={website}
              onChange={(event) => setWebsite(event.target.value)}
              className="hidden"
            />

            <div>
              <label htmlFor="contact-name" className="ms-mono mb-1.5 block text-xs tracking-[0.14em] text-[#cfd5e2] uppercase">
                Nombre
              </label>
              <input
                id="contact-name"
                type="text"
                required
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="María Mendoza"
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="contact-company" className="ms-mono mb-1.5 block text-xs tracking-[0.14em] text-[#cfd5e2] uppercase">
                Empresa
              </label>
              <input
                id="contact-company"
                type="text"
                required
                value={company}
                onChange={(event) => setCompany(event.target.value)}
                placeholder="Logística del Sur S.A."
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="contact-email" className="ms-mono mb-1.5 block text-xs tracking-[0.14em] text-[#cfd5e2] uppercase">
                Correo
              </label>
              <input
                id="contact-email"
                type="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="nombre@empresa.com"
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="contact-plan" className="ms-mono mb-1.5 block text-xs tracking-[0.14em] text-[#cfd5e2] uppercase">
                Plan de interés
              </label>
              <select
                id="contact-plan"
                value={plan}
                onChange={(event) => setPlan(event.target.value)}
                className={`${inputClass} bg-[#0e121b]`}
              >
                {planOptions.map((item) => (
                  <option key={item.id} value={item.id} className="bg-[#0e121b] text-white">
                    {item.name} — ${item.priceUsd}/mes
                  </option>
                ))}
              </select>
            </div>

            <div className="sm:col-span-2">
              <label htmlFor="contact-message" className="ms-mono mb-1.5 block text-xs tracking-[0.14em] text-[#cfd5e2] uppercase">
                Mensaje
              </label>
              <textarea
                id="contact-message"
                rows={3}
                required
                minLength={10}
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Cuéntanos cómo podemos ayudarte..."
                className={inputClass}
              />
            </div>

            <div className="flex flex-wrap items-center gap-4 pt-1 sm:col-span-2">
              <button type="submit" disabled={submitting} className="ms-btn ms-btn-chrome disabled:opacity-60">
                <Send className="h-4 w-4" />
                <span>{submitting ? 'Enviando solicitud...' : 'Enviar solicitud'}</span>
              </button>
              <button
                type="button"
                onClick={() => onNavigate('/crear-cuenta')}
                className="cursor-pointer text-sm font-medium text-[#a9c6ff] hover:underline"
              >
                O crear cuenta ahora →
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
