import { useEffect, useRef, useState } from 'react';
import { Menu, X } from 'lucide-react';
import { ADMIN_CONFIG } from '@/config/site';
import { LANDING_NAV_LINKS } from '@/data/landing';
import { useFocusTrap } from '@/hooks/useFocusTrap';

interface LandingHeaderProps {
  currentPath: string;
  isAuthenticated: boolean;
  onNavigate: (to: string) => void;
}

export function LandingHeader({
  currentPath,
  isAuthenticated: _isAuthenticated,
  onNavigate,
}: LandingHeaderProps) {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const mobileMenuRef = useRef<HTMLDivElement>(null);
  useFocusTrap(mobileOpen, mobileMenuRef, () => setMobileOpen(false));

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (!mobileOpen) return;
    const prevOverflow = document.body.style.overflow;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileOpen(false);
    };
    const onResize = () => {
      if (window.innerWidth >= 1024) setMobileOpen(false);
    };
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('resize', onResize);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('resize', onResize);
    };
  }, [mobileOpen]);

  const handleLink = (to: string) => {
    setMobileOpen(false);
    onNavigate(to);
  };

  const isActiveLink = (to: string) => {
    if (to === '/') return currentPath === '/';
    return currentPath === to;
  };

  return (
    <>
      <header
        className={`fixed inset-x-0 top-0 z-50 transition-[background-color,border-color,backdrop-filter] duration-300 ${
          scrolled || mobileOpen || currentPath !== '/'
            ? 'border-b border-white/[0.08] bg-black/80 backdrop-blur-xl'
            : 'border-b border-transparent bg-gradient-to-b from-black/70 to-transparent'
        }`}
      >
        <div className="mx-auto grid h-[76px] max-w-[1320px] grid-cols-[1fr_auto] items-center gap-4 px-5 sm:px-8 lg:grid-cols-[1fr_auto_1fr] lg:px-10">
          {/* Minimal wordmark */}
          <a
            href="/"
            onClick={(event) => {
              event.preventDefault();
              handleLink('/');
            }}
            className="inline-flex items-center gap-3 justify-self-start text-[18px] font-medium tracking-[-0.025em] text-white transition-opacity hover:opacity-85"
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3.5" y="3.5" width="17" height="17" rx="4.5" stroke="currentColor" strokeWidth="1.7" />
              <path d="M8.5 12h7M12 8.5v7" stroke="#a9c6ff" strokeWidth="1.7" strokeLinecap="round" />
            </svg>
            <span className="whitespace-nowrap">{ADMIN_CONFIG.name}</span>
          </a>

          {/* Bare editorial links — larger & crisp */}
          <nav
            aria-label="Navegación principal"
            className="hidden items-center gap-9 justify-self-center lg:flex"
          >
            {LANDING_NAV_LINKS.map((link) => {
              const active = isActiveLink(link.to);
              return (
                <a
                  key={link.to}
                  href={link.to}
                  onClick={(event) => {
                    event.preventDefault();
                    handleLink(link.to);
                  }}
                  className={`relative py-1.5 text-[16px] font-medium tracking-[-0.01em] transition-colors ${
                    active ? 'text-white' : 'text-white/65 hover:text-white'
                  }`}
                >
                  {link.label}
                  {active && (
                    <span
                      className="absolute -bottom-1 left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-[#a9c6ff]"
                      aria-hidden="true"
                    />
                  )}
                </a>
              );
            })}
          </nav>

          {/* Right auth actions */}
          <div className="hidden items-center gap-6 justify-self-end lg:flex">
            <button
              type="button"
              onClick={() => handleLink('/crear-cuenta')}
              className="cursor-pointer text-[16px] font-medium text-white/80 transition-colors hover:text-white"
            >
              Crear cuenta
            </button>
            <button
              type="button"
              onClick={() => handleLink('/login')}
              className="cursor-pointer rounded-full bg-white px-5 py-2.5 text-[15px] font-medium text-[#090b10] transition-colors hover:bg-[#e5ecfa]"
            >
              Ir al panel
            </button>
          </div>

          {/* Mobile controls */}
          <div className="flex items-center gap-3 justify-self-end lg:hidden">
            <button
              type="button"
              onClick={() => handleLink('/login')}
              className="cursor-pointer rounded-full bg-white px-4 py-2 text-sm font-medium text-[#090b10]"
            >
              Ir al panel
            </button>

            <button
              type="button"
              onClick={() => setMobileOpen((prev) => !prev)}
              aria-expanded={mobileOpen}
              aria-label={mobileOpen ? 'Cerrar menú' : 'Abrir menú'}
              className="flex h-11 w-11 cursor-pointer items-center justify-center text-white/90 hover:text-white"
            >
              {mobileOpen ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
            </button>
          </div>
        </div>
      </header>

      {/* Mobile full-screen menu */}
      {mobileOpen && (
        <div
          ref={mobileMenuRef}
          tabIndex={-1}
          className="fixed inset-0 z-40 flex flex-col justify-between bg-black/92 px-6 pb-8 pt-24 backdrop-blur-2xl focus:outline-none lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Menú de navegación"
        >
          <nav className="flex flex-col divide-y divide-white/12">
            {LANDING_NAV_LINKS.map((link) => (
              <a
                key={link.to}
                href={link.to}
                onClick={(event) => {
                  event.preventDefault();
                  handleLink(link.to);
                }}
                className={`py-4 text-2xl font-medium tracking-[-0.02em] ${
                  isActiveLink(link.to) ? 'text-[#a9c6ff]' : 'text-white/90'
                }`}
              >
                {link.label}
              </a>
            ))}
          </nav>

          <div className="grid gap-3 border-t border-white/12 pt-6">
            <button
              type="button"
              onClick={() => handleLink('/crear-cuenta')}
              className="ms-btn ms-btn-ghost w-full"
            >
              Crear cuenta
            </button>
            <button
              type="button"
              onClick={() => handleLink('/login')}
              className="ms-btn ms-btn-chrome w-full"
            >
              Ir al panel
            </button>
          </div>
        </div>
      )}
    </>
  );
}
