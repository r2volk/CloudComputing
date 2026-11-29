import { useEffect, useRef } from 'react';

interface AmbientVideoProps {
  src: string;
  className?: string;
  maxOpacity?: number;
}

/**
 * Muted looping ambient background video with manual rAF opacity fades
 * to hide loop seams and IntersectionObserver off-screen pausing.
 */
export function AmbientVideo({
  src,
  className = '',
  maxOpacity = 0.85,
}: AmbientVideoProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    video.muted = true;
    video.playsInline = true;
    video.loop = false;

    if (reduceMotion) {
      video.removeAttribute('autoplay');
      video.pause();
      video.style.opacity = String(maxOpacity);
      return;
    }

    let raf = 0;
    let timer = 0;
    let fadingOut = false;
    let inView = true;

    const fadeMs = 600;
    const fadeOutLead = 0.6;
    const gapMs = 100;

    const fadeTo = (target: number) => {
      cancelAnimationFrame(raf);
      const from = parseFloat(video.style.opacity) || 0;
      const start = performance.now();
      const tick = (now: number) => {
        const progress = Math.min((now - start) / fadeMs, 1);
        video.style.opacity = String(from + (target - from) * progress);
        if (progress < 1) {
          raf = requestAnimationFrame(tick);
        }
      };
      raf = requestAnimationFrame(tick);
    };

    const startPlayback = () => {
      if (!inView) return;
      fadingOut = false;
      video.play().catch(() => undefined);
      fadeTo(maxOpacity);
    };

    const onTimeUpdate = () => {
      if (!video.duration || Number.isNaN(video.duration)) return;
      const remaining = video.duration - video.currentTime;
      if (!fadingOut && remaining > 0 && remaining <= fadeOutLead) {
        fadingOut = true;
        fadeTo(0);
      }
    };

    const onEnded = () => {
      cancelAnimationFrame(raf);
      video.style.opacity = '0';
      timer = window.setTimeout(() => {
        video.currentTime = 0;
        startPlayback();
      }, gapMs);
    };

    video.style.opacity = '0';
    video.addEventListener('loadeddata', startPlayback);
    video.addEventListener('timeupdate', onTimeUpdate);
    video.addEventListener('ended', onEnded);

    if (video.readyState >= 2) {
      startPlayback();
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        inView = entry.isIntersecting;
        if (entry.isIntersecting) {
          startPlayback();
        } else {
          video.pause();
        }
      },
      { threshold: 0.05 },
    );
    observer.observe(video);

    return () => {
      cancelAnimationFrame(raf);
      window.clearTimeout(timer);
      observer.disconnect();
      video.removeEventListener('loadeddata', startPlayback);
      video.removeEventListener('timeupdate', onTimeUpdate);
      video.removeEventListener('ended', onEnded);
    };
  }, [maxOpacity, src]);

  return (
    <video
      ref={videoRef}
      src={src}
      muted
      playsInline
      autoPlay
      preload="auto"
      aria-hidden="true"
      className={`pointer-events-none h-full w-full object-cover opacity-0 ${className}`}
    />
  );
}
