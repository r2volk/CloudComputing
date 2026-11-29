import { useEffect, useState, type ComponentType, type ReactNode } from 'react';
import {
  ArrowLeftRight,
  BellRing,
  Boxes,
  ChevronRight,
  CreditCard,
  Crown,
  FileSpreadsheet,
  LayoutDashboard,
  LineChart,
  Lock,
  LogOut,
  Menu,
  PanelLeft,
  ShieldCheck,
  Users,
  Warehouse,
  X,
} from 'lucide-react';
import { BrandMark } from '@/components/BrandLogo';
import { ADMIN_CONFIG } from '@/config/site';
import {
  ENTERPRISE_NAV_ITEMS,
  ENTERPRISE_PLAN_SPEC,
} from '@/data/enterpriseDashboardConfig';
import type { AuthSession } from '@/hooks/useAuth';
import type { ClientPlanSpec } from '@/types/clientDashboard';
import type {
  EnterpriseNavGroup,
  EnterpriseSection,
} from '@/types/enterpriseDashboard';

const SIDEBAR_STORAGE_KEY = 'saas_enterprise_sidebar_collapsed';

const SECTION_ICONS: Record<EnterpriseSection, ComponentType<{ className?: string }>> = {
  ejecutivo: LayoutDashboard,
  inventario: Boxes,
  almacenes: Warehouse,
  movimientos: ArrowLeftRight,
  reportes: FileSpreadsheet,
  trabajadores: Users,
  analitica: LineChart,
  alertas: BellRing,
  seguridad: ShieldCheck,
  suscripcion: CreditCard,
};

const GROUP_LABELS: Array<{ id: EnterpriseNavGroup; label: string }> = [
  { id: 'operacion', label: 'Operación corporativa' },
  { id: 'inteligencia', label: 'Inteligencia y alertas' },
  { id: 'gobierno', label: 'Gobierno y plan' },
];

interface EnterpriseShellProps {
  session: AuthSession;
  companyName: string;
  effectivePlan?: ClientPlanSpec;
  isCompanyAdmin: boolean;
  activeSection: EnterpriseSection;
  alertCount: number;
  onSelectSection: (section: EnterpriseSection, route: string) => void;
  onLogout: () => void;
  children: ReactNode;
}

/**
 * Shadcn UI Kit inspired dark-charcoal shell for Plan Empresarial,
 * elevated with selective champagne-gold executive trim across a full-width canvas.
 */
export function EnterpriseShell({
  session,
  companyName,
  effectivePlan = ENTERPRISE_PLAN_SPEC,
  isCompanyAdmin,
  activeSection,
  alertCount,
  onSelectSection,
  onLogout,
  children,
}: EnterpriseShellProps) {
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(SIDEBAR_STORAGE_KEY) === '1';
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    try {
      localStorage.setItem(SIDEBAR_STORAGE_KEY, collapsed ? '1' : '0');
    } catch {
      // ignore storage failures
    }
  }, [collapsed]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileOpen]);

  const currentMeta =
    ENTERPRISE_NAV_ITEMS.find((item) => item.id === activeSection) ?? ENTERPRISE_NAV_ITEMS[0];

  const handleNavClick = (section: EnterpriseSection, route: string) => {
    onSelectSection(section, route);
    setMobileOpen(false);
  };

  const renderSidebarBody = (isMobile = false) => {
    const compact = collapsed && !isMobile;

    return (
      <div className="flex h-full flex-col border-r border-[#272A32] bg-[#16181D] select-none">
        {/* Executive brand header */}
        <div className="flex h-16 items-center justify-between gap-2 border-b border-[#272A32] px-4">
          <button
            type="button"
            onClick={() => handleNavClick('ejecutivo', '/empresa')}
            aria-label="Stockvia · Inicio del panel"
            className="flex min-w-0 cursor-pointer items-center gap-3 text-left"
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#E5C47A]/45 bg-gradient-to-br from-[#2B2518] to-[#1D2028] text-[#F3DDA8] shadow-sm">
              <BrandMark />
            </div>
            {!compact && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-[#F4F5F7]">
                  {companyName || ADMIN_CONFIG.name}
                </p>
                <p className="truncate text-xs font-medium text-[#E5C47A]">
                  Stockvia · Empresarial
                </p>
              </div>
            )}
          </button>

          {isMobile && (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Cerrar menú"
              className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg border border-[#2E333E] bg-[#20232B] text-[#C4C8D4] hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Grouped 10-item navigation */}
        <nav
          className="flex-1 space-y-4 overflow-y-auto px-3 py-4"
          aria-label="Menú ejecutivo empresarial"
        >
          {GROUP_LABELS.map((group) => {
            const items = ENTERPRISE_NAV_ITEMS.filter((item) => item.group === group.id);
            return (
              <div key={group.id} className="space-y-1">
                {!compact && (
                  <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-[#7A8191]">
                    {group.label}
                  </p>
                )}

                {items.map((item) => {
                  const Icon = SECTION_ICONS[item.id];
                  const active = item.id === activeSection;
                  const restrictedForWorker = Boolean(item.adminOnly && !isCompanyAdmin);

                  return (
                    <button
                      key={item.id}
                      type="button"
                      title={
                        compact
                          ? restrictedForWorker
                            ? `${item.label} (Solo administrador)`
                            : item.label
                          : undefined
                      }
                      onClick={() => handleNavClick(item.id, item.route)}
                      className={`flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm transition-colors ${
                        compact ? 'justify-center px-0' : ''
                      } ${
                        active
                          ? 'border border-[#E5C47A]/40 bg-[#24262E] font-medium text-white shadow-xs'
                          : restrictedForWorker
                            ? 'border border-transparent text-[#7D8494] hover:bg-[#1E212A] hover:text-[#C4C8D4]'
                            : 'border border-transparent text-[#B4BAC6] hover:bg-[#1E212A] hover:text-white'
                      }`}
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        <Icon
                          className={`h-[18px] w-[18px] shrink-0 ${
                            active ? 'text-[#E5C47A]' : 'text-[#8B92A2]'
                          }`}
                        />
                        {!compact && <span className="truncate">{item.label}</span>}
                      </span>

                      {!compact && item.id === 'alertas' && alertCount > 0 && (
                        <span className="shrink-0 rounded-md border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 font-mono text-xs font-medium text-amber-300">
                          {alertCount}
                        </span>
                      )}

                      {!compact && restrictedForWorker && (
                        <span
                          title="Requiere rol de Administrador"
                          className="inline-flex shrink-0 items-center gap-1 rounded border border-[#2E333E] bg-[#20232B] px-1.5 py-0.5 text-[11px] text-[#949AA8]"
                        >
                          <Lock className="h-3 w-3" />
                          Admin
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>

        {/* Bottom identity & session controls */}
        <div className="space-y-2.5 border-t border-[#272A32] p-3">
          {!compact && (
            <div className="rounded-lg border border-[#E5C47A]/25 bg-[#1D2028] px-3 py-2.5">
              <div className="flex items-center justify-between gap-2">
                <p className="truncate text-sm font-medium text-[#F4F5F7]">
                  {session.nombre || session.usuario}
                </p>
                <span
                  className={`shrink-0 rounded border px-2 py-0.5 text-[11px] font-medium ${
                    isCompanyAdmin
                      ? 'border-[#E5C47A]/40 bg-[#E5C47A]/12 text-[#F3DDA8]'
                      : 'border-[#323744] bg-[#252932] text-[#C4C8D4]'
                  }`}
                >
                  {isCompanyAdmin ? 'Administrador' : 'Trabajador'}
                </span>
              </div>
              <p className="mt-0.5 truncate text-xs text-[#949AA8]">
                {session.email || session.usuario}
              </p>
            </div>
          )}

          <button
            type="button"
            onClick={onLogout}
            title={compact ? 'Cerrar sesión' : undefined}
            className={`flex w-full cursor-pointer items-center gap-2.5 rounded-lg border border-rose-500/25 bg-rose-500/10 px-3 py-2 text-xs font-medium text-rose-300 transition-colors hover:bg-rose-500/18 hover:text-rose-200 ${
              compact ? 'justify-center px-0' : ''
            }`}
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!compact && <span>Cerrar sesión</span>}
          </button>
        </div>
      </div>
    );
  };

  return (
    <div className="owner-shadcn-theme min-h-screen w-full overflow-x-clip">
      {/* Desktop fixed sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-30 hidden transition-[width] duration-200 lg:block ${
          collapsed ? 'w-[72px]' : 'w-[268px]'
        }`}
      >
        {renderSidebarBody(false)}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/65 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 h-full w-[276px] max-w-[85vw]">
            {renderSidebarBody(true)}
          </aside>
        </div>
      )}

      {/* Full-width workspace column */}
      <div
        className={`flex min-h-screen w-full flex-col transition-[padding] duration-200 ${
          collapsed ? 'lg:pl-[72px]' : 'lg:pl-[268px]'
        }`}
      >
        {/* Sticky Shadcn executive header */}
        <header className="sticky top-0 z-20 flex min-h-16 flex-col justify-between gap-3 border-b border-[#272A32] bg-[#16181D]/95 px-4 py-2.5 backdrop-blur-md sm:px-7 xl:flex-row xl:items-center">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setCollapsed((prev) => !prev)}
              aria-label={collapsed ? 'Expandir menú lateral' : 'Contraer menú lateral'}
              className="hidden h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-[#2A2E37] bg-[#1E212A] text-[#C4C8D4] transition-colors hover:border-[#3A404F] hover:text-white lg:inline-flex"
            >
              <PanelLeft className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Abrir menú"
              className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-[#2A2E37] bg-[#1E212A] text-[#C4C8D4] hover:text-white lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <div className="hidden h-5 w-px bg-[#2A2E37] sm:block" />

            <div className="flex min-w-0 flex-wrap items-center gap-2 text-sm">
              <span className="hidden text-[#949AA8] sm:inline">{companyName}</span>
              <ChevronRight className="hidden h-4 w-4 text-[#646B7A] sm:inline" />
              <span className="truncate font-semibold text-[#F4F5F7]">
                {currentMeta.label}
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-md border border-[#E5C47A]/40 bg-[#E5C47A]/12 px-2.5 py-0.5 text-xs font-medium text-[#F3DDA8]">
                <Crown className="h-3.5 w-3.5" />
                Plan {effectivePlan.name} · ${effectivePlan.priceMonthlyUsd}/mes
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            {session.companyId && (
              <span className="rounded-md border border-[#E5C47A]/35 bg-[#1D1B17] px-2.5 py-1 font-mono text-[#F3DDA8]">
                {session.companyId}
              </span>
            )}
            <span className="rounded-md border border-[#2A2E37] bg-[#14161B] px-2.5 py-1 font-medium text-[#CBD0DC]">
              Rol: <strong className="text-[#F4F5F7]">{session.rol || (isCompanyAdmin ? 'Administrador' : 'Operador')}</strong>
            </span>
          </div>
        </header>

        {/* Full-width executive workspace */}
        <main className="w-full flex-1 px-4 py-6 sm:px-7">{children}</main>
      </div>
    </div>
  );
}
