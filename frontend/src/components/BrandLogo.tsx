import type { FC } from 'react';
import { STOCKVIA } from '@/config/site';

interface BrandLogoProps {
  className?: string;
  variant?: 'brand' | 'white' | 'dark';
  height?: number;
}

const variantClasses = {
  brand: 'text-brand',
  white: 'text-white',
  dark: 'text-slate-900',
} as const;

export function BrandMark({ className = 'size-6' }: { className?: string }) {
  return (
    <img src={STOCKVIA.markUrl} alt="" width={64} height={64} className={`block shrink-0 ${className}`} />
  );
}

export const BrandLogo: FC<BrandLogoProps> = ({
  className = '',
  variant = 'brand',
  height = 36,
}) => (
  <span
    className={`flex select-none items-center gap-2.5 font-extrabold tracking-tight ${variantClasses[variant]} ${className}`}
    style={{ height: `${height}px` }}
    aria-label={STOCKVIA.name}
  >
    <BrandMark className="aspect-square h-full w-auto" />
    <span className="whitespace-nowrap text-base">{STOCKVIA.name}</span>
  </span>
);
