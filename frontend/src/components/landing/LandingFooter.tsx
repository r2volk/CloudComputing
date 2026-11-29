import { BrandLogo } from '@/components/BrandLogo';
import { ADMIN_CONFIG, STOCKVIA } from '@/config/site';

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
            <BrandLogo variant="white" height={26} />
          </div>

          <nav aria-label="Navegación del pie de página" className="flex flex-wrap items-center gap-x-7 gap-y-2 text-sm sm:text-[15px]">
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
          <p>{STOCKVIA.slogan}</p>
        </div>
      </div>
    </footer>
  );
}
