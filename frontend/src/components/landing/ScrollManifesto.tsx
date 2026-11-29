import { useEffect, useMemo, useRef } from 'react';

interface ManifestoWord {
  text: string;
  emphasis?: 'white' | 'serif';
}

interface ScrollManifestoProps {
  words: ManifestoWord[];
}

/**
 * Scroll-linked word-by-word opacity and subtle lift reveal with high baseline readability.
 */
export function ScrollManifesto({ words }: ScrollManifestoProps) {
  const containerRef = useRef<HTMLParagraphElement | null>(null);
  const wordRefs = useRef<(HTMLSpanElement | null)[]>([]);

  const total = useMemo(() => Math.max(words.length, 1), [words.length]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduceMotion) {
      wordRefs.current.forEach((node) => {
        if (node) {
          node.style.opacity = '1';
          node.style.transform = 'none';
        }
      });
      return;
    }

    let ticking = false;
    let lastProgress = -1;

    const update = () => {
      ticking = false;
      const rect = el.getBoundingClientRect();
      const vh = window.innerHeight || 800;
      const start = 0.88;
      const end = 0.28;
      const progress = Math.min(
        1,
        Math.max(0, (start * vh - rect.top) / ((start - end) * vh + rect.height)),
      );
      if (Math.abs(progress - lastProgress) < 0.001) return;
      lastProgress = progress;

      wordRefs.current.forEach((node, idx) => {
        if (!node) return;
        const a = idx / total - 0.1;
        const b = idx / total + 0.06;
        const t = Math.min(1, Math.max(0, (progress - a) / (b - a)));
        node.style.opacity = (0.3 + 0.7 * t).toFixed(3);
        node.style.transform = `translate3d(0, ${((1 - t) * 8).toFixed(2)}px, 0)`;
      });
    };

    const onScroll = () => {
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(update);
      }
    };

    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', update);
    };
  }, [total]);

  return (
    <p
      ref={containerRef}
      className="ms-display mx-auto max-w-4xl text-[clamp(1.85rem,4.2vw,3.25rem)] font-medium leading-[1.2] tracking-[-0.03em] text-[#d6dce8]"
    >
      {words.map((word, index) => (
        <span key={`${word.text}-${index}`}>
          <span
            ref={(node) => {
              wordRefs.current[index] = node;
            }}
            style={{ opacity: 0.3, transform: 'translate3d(0, 8px, 0)' }}
            className={`inline-block transition-none ${
              word.emphasis === 'serif'
                ? 'ms-serif text-[1.12em] text-[#a9c6ff]'
                : word.emphasis === 'white'
                  ? 'text-white'
                  : undefined
            }`}
          >
            {word.text}
          </span>
          {index < words.length - 1 ? ' ' : ''}
        </span>
      ))}
    </p>
  );
}
