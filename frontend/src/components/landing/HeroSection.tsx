import { useEffect, useRef } from 'react';
import { ArrowUpRight } from 'lucide-react';
import { AmbientVideo } from '@/components/landing/AmbientVideo';
import { HERO_WAVE_VIDEO_URL } from '@/data/landing';

interface HeroSectionProps {
  isAuthenticated: boolean;
  onNavigate: (to: string) => void;
}

export function HeroSection({ isAuthenticated: _isAuthenticated, onNavigate }: HeroSectionProps) {
  const sectionRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const root = sectionRef.current;
    if (!root) return;

    const appearEls = Array.from(root.querySelectorAll<HTMLElement>('.ms-appear'));
    const cleanups = appearEls.map((el) => {
      const onEnd = (event: AnimationEvent) => {
        if (event.target === el) {
          el.classList.add('is-in');
        }
      };
      el.addEventListener('animationend', onEnd, { once: true });
      return () => el.removeEventListener('animationend', onEnd);
    });

    const raf1 = requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        const running = appearEls.some((el) =>
          (el.getAnimations ? el.getAnimations() : []).some(
            (anim) => anim.playState === 'running' || anim.playState === 'finished',
          ),
        );
        if (!running) {
          appearEls.forEach((el) => el.classList.add('is-in'));
        }
      });
    });

    return () => {
      cancelAnimationFrame(raf1);
      cleanups.forEach((fn) => fn());
    };
  }, []);

  return (
    <section
      id="inicio"
      ref={sectionRef}
      className="relative flex min-h-[100svh] flex-col justify-between overflow-hidden bg-black pt-20 text-white"
    >
      {/* Background Particle Wave video — unobstructed */}
      <div className="pointer-events-none absolute inset-0 z-0">
        <AmbientVideo
          src={HERO_WAVE_VIDEO_URL}
          maxOpacity={0.9}
          className="object-[center_32%]"
        />
        <div
          className="absolute inset-0 bg-gradient-to-b from-black/60 via-black/15 to-black"
          aria-hidden="true"
        />
        <div
          className="absolute inset-x-0 bottom-0 h-60 bg-gradient-to-t from-black via-black/80 to-transparent"
          aria-hidden="true"
        />
      </div>

      {/* Breathing room for the 3D wave */}
      <div className="relative z-10 min-h-[160px] flex-1 sm:min-h-[220px]" />

      {/* Centered bottom editorial copy */}
      <div className="relative z-10 mx-auto flex w-full max-w-[920px] flex-col items-center px-5 pb-10 text-center sm:px-8 sm:pb-14">
        <h1 className="ms-display text-[clamp(2.2rem,5vw,4.5rem)] font-medium leading-[1.06] tracking-[-0.045em] text-white">
          <span
            className="ms-headline-line ms-appear ms-appear--mask"
            style={{ '--d': '0.24s' } as React.CSSProperties}
          >
            Gestiona el inventario
          </span>
          <span
            className="ms-headline-line ms-appear ms-appear--mask sm:whitespace-nowrap"
            style={{ '--d': '0.4s' } as React.CSSProperties}
          >
            de tu empresa{' '}
            <em className="ms-serif ms-em-focus text-[1.1em] tracking-[-0.02em] text-[#a9c6ff]">
              en la nube.
            </em>
          </span>
        </h1>

        <p
          className="ms-appear ms-appear--soft mt-5 max-w-[600px] text-[18px] leading-[1.5] tracking-[-0.01em] text-white/80 sm:text-[21px]"
          style={{ '--d': '0.58s', animationDuration: '1.15s' } as React.CSSProperties}
        >
          Productos, almacenes, movimientos, reportes y equipo en un solo entorno.
        </p>

        <div className="mt-8 flex w-full flex-col items-center justify-center gap-3 sm:w-auto sm:flex-row">
          <button
            type="button"
            onClick={() => onNavigate('/crear-cuenta')}
            style={{ '--d': '0.72s' } as React.CSSProperties}
            className="ms-btn ms-btn-chrome ms-appear ms-appear--btn w-full sm:w-auto"
          >
            <span>Comenzar ahora</span>
            <ArrowUpRight className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={() => onNavigate('/login')}
            style={{ '--d': '0.84s' } as React.CSSProperties}
            className="ms-btn ms-btn-ghost ms-appear ms-appear--side w-full sm:w-auto"
          >
            <span>Ir al panel</span>
          </button>
        </div>
      </div>

      {/* Whisper-quiet bottom meta line */}
      <div className="relative z-10 pb-7 text-center">
        <p className="ms-mono text-xs tracking-[0.16em] text-white/60 uppercase sm:text-[13.5px]">
          Multiempresa · Reportes PDF y CSV · Acceso por roles
        </p>
      </div>
    </section>
  );
}
