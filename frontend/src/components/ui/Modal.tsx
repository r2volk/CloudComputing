import { useRef } from 'react';
import type { ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';
import { useFocusTrap } from '@/hooks/useFocusTrap';

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  labelledBy: string;
  title: string;
  subtitle?: string;
  icon: ReactNode;
  /** Clases de color del encabezado (ej. "bg-brand"). */
  headerClass?: string;
  /** Ancho máximo u otras clases del panel. */
  panelClass?: string;
  /** Activa el tema oscuro obsidiana para el panel cliente SaaS. */
  dark?: boolean;
  children: ReactNode;
}

export function Modal({
  isOpen,
  onClose,
  labelledBy,
  title,
  subtitle,
  icon,
  headerClass = 'bg-brand',
  panelClass = 'max-w-lg',
  dark = false,
  children,
}: ModalProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  useFocusTrap(isOpen, panelRef, onClose);

  if (!isOpen) return null;

  const dialog = (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={labelledBy}
      className={`fixed inset-0 z-[70] flex items-center justify-center p-0 animate-in fade-in duration-150 sm:p-4 ${
        dark ? 'bg-black/65 backdrop-blur-sm' : 'bg-slate-900/60 backdrop-blur-xs'
      }`}
      onClick={onClose}
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        className={`safe-bottom flex h-dvh max-h-dvh w-full flex-col overflow-hidden shadow-2xl focus:outline-none sm:h-auto sm:max-h-[92dvh] ${
          dark
            ? 'ms-client-dark-modal border border-[#323744] bg-[#1B1E26] text-[#F4F5F7] sm:rounded-xl'
            : 'border border-slate-200 bg-white sm:rounded-2xl'
        } ${panelClass}`}
        onClick={(event) => event.stopPropagation()}
      >
        <div
          className={`flex min-h-16 shrink-0 items-center justify-between px-4 pb-3 pt-[calc(.75rem+env(safe-area-inset-top,0px))] text-white sm:px-6 sm:pb-4 sm:pt-[calc(1rem+env(safe-area-inset-top,0px))] ${
            dark ? 'border-b border-[#2A2E37] bg-[#16181D]' : headerClass
          }`}
        >
          <div className="flex items-center gap-2.5">
            <div
              className={`flex h-9 w-9 items-center justify-center rounded-lg font-bold ${
                dark
                  ? 'border border-[#2E333E] bg-[#20232B] text-blue-300'
                  : 'bg-white/20 text-white'
              }`}
            >
              {icon}
            </div>
            <div>
              <h3 id={labelledBy} className="text-base font-semibold tracking-tight text-white">
                {title}
              </h3>
              {subtitle && (
                <p className={`text-xs ${dark ? 'text-[#949AA8]' : 'text-white/80'}`}>
                  {subtitle}
                </p>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar"
            className="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-xl text-white/90 transition-colors hover:bg-white/10 hover:text-white"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {children}
      </div>
    </div>
  );

  return typeof document !== 'undefined' ? createPortal(dialog, document.body) : dialog;
}
