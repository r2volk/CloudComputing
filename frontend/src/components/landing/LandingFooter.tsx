import { ADMIN_CONFIG } from '@/config/site';

interface LandingFooterProps {
  onNavigate: (to: string) => void;
}

export function LandingFooter({ onNavigate }: LandingFooterProps) {
  const year = new Date().getFullYear();

  return (
    <footer className="border-t border-white/12 bg-black text-[#c2c8d6]">
      <div className="mx-auto max-w-[1320px] px-5 py-10 sm:px-8 lg:px-10">
        <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3 text-base font-medium text-white">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3.5" y="3.5" width="17" height="17" rx="4.5" stroke="currentColor" strokeWidth="1.6" />
              <path d="M8.5 12h7M12 8.5v7" stroke="#a9c6ff" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            <span>{ADMIN_CONFIG.name}</span>
          </div>

          <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-7 gap-y-2 text-sm sm:text-[15px]">
            {[
              { label: 'Inicio', to: '/' },
              { label: 'Producto', to: '/producto' },
              { label: 'Planes', to: '/planes' },
              { label: 'Soporte', to: '/soporte' },
              { label: 'Iniciar sesión', to: '/login' },
              { label: 'Crear cuenta', to: '/crear-cuenta' },
            ].map((item) => (
              <a
                key={item.to}
                href={item.to}
                onClick={(event) => {
                  event.preventDefault();
                  onNavigate(item.to);
                }}
                className="transition-colors hover:text-white"
              >
                {item.label}
              </a>
            ))}
          </nav>
        </div>

        <div className="mt-8 flex flex-col justify-between gap-2 border-t border-white/10 pt-6 text-sm text-white/60 sm:flex-row sm:items-center">
          <p>
            © {year} {ADMIN_CONFIG.name}. Todos los derechos reservados.
          </p>
          <p>Gestión de inventario en la nube · Multiempresa</p>
        </div>
      </div>
    </footer>
  );
}
