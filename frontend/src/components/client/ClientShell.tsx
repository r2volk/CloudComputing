import { useEffect, useState, type ComponentType, type ReactNode } from 'react';
import {
  ArrowLeftRight,
  Boxes,
  ChevronRight,
  CreditCard,
  FileText,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  PanelLeft,
  Users,
  Warehouse,
  X,
} from 'lucide-react';
import { PlanTierBadge } from '@/components/client/ClientPrimitives';
import { BrandMark } from '@/components/BrandLogo';
import { ADMIN_CONFIG } from '@/config/site';
import { CLIENT_NAV_ITEMS } from '@/data/clientDashboardConfig';
import type { AuthSession } from '@/hooks/useAuth';
import type { ClientPlanSpec, ClientSection } from '@/types/clientDashboard';

const SIDEBAR_STORAGE_KEY = 'saas_client_sidebar_collapsed';

const SECTION_ICONS: Record<ClientSection, ComponentType<{ className?: string }>> = {
  dashboard: LayoutDashboard,
  inventario: Boxes,
  almacenes: Warehouse,
  movimientos: ArrowLeftRight,
  reportes: FileText,
  trabajadores: Users,
  suscripcion: CreditCard,
};

const NAV_GROUPS: Array<{ label: string; ids: ClientSection[] }> = [
  { label: 'General', ids: ['dashboard'] },
  { label: 'Operación', ids: ['inventario', 'almacenes', 'movimientos', 'reportes'] },
  { label: 'Administración', ids: ['trabajadores', 'suscripcion'] },
];

interface ClientShellProps {
  session: AuthSession;
  companyName: string;
  effectivePlan: ClientPlanSpec;
  isCompanyAdmin: boolean;
  activeSection: ClientSection;
  onSelectSection: (section: ClientSection, route: string) => void;
  onLogout: () => void;
  children: ReactNode;
}

/**
 * Shadcn UI Kit inspired dark-charcoal shell for Básico & Profesional companies:
 * grouped collapsible sidebar, sticky header, and full-width workspace canvas (#111216).
 */
export function ClientShell({
  session,
  companyName,
  effectivePlan,
  isCompanyAdmin,
  activeSection,
  onSelectSection,
  onLogout,
  children,
}: ClientShellProps) {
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
    CLIENT_NAV_ITEMS.find((item) => item.id === activeSection) ?? CLIENT_NAV_ITEMS[0];

  const handleNavClick = (item: (typeof CLIENT_NAV_ITEMS)[number]) => {
    onSelectSection(item.id, item.route);
    setMobileOpen(false);
  };

  const renderSidebarBody = (isMobile = false) => {
    const compact = collapsed && !isMobile;

    return (
      <div className="flex h-full flex-col border-r border-[#272A32] bg-[#16181D] select-none">
        {/* Brand header */}
        <div className="flex h-16 items-center justify-between gap-2 border-b border-[#272A32] px-4">
          <button
            type="button"
            onClick={() => handleNavClick(CLIENT_NAV_ITEMS[0])}
            aria-label="Stockvia · Inicio del panel"
            className="flex min-w-0 cursor-pointer items-center gap-3 text-left"
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
              <BrandMark />
            </div>
            {!compact && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-[#F4F5F7]">
                  {companyName || ADMIN_CONFIG.name}
                </p>
                <p className="truncate text-xs text-[#949AA8]">Stockvia · Plan {effectivePlan.name}</p>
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

        {/* Grouped Navigation */}
        <nav
          className="flex-1 space-y-5 overflow-y-auto px-3 py-5"
          aria-label="Menú principal de empresa"
        >
          {NAV_GROUPS.map((group) => {
            const items = group.ids
              .map((id) => CLIENT_NAV_ITEMS.find((item) => item.id === id))
              .filter((item): item is NonNullable<typeof item> => Boolean(item));

            return (
              <div key={group.label} className="space-y-1">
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
                      onClick={() => handleNavClick(item)}
                      className={`flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-sm transition-colors ${
                        compact ? 'justify-center px-0' : ''
                      } ${
                        active
                          ? 'border border-[#323746] bg-[#242833] font-medium text-white shadow-xs'
                          : restrictedForWorker
                            ? 'border border-transparent text-[#7D8494] hover:bg-[#1E212A] hover:text-[#C4C8D4]'
                            : 'border border-transparent text-[#B4BAC6] hover:bg-[#1E212A] hover:text-white'
                      }`}
                    >
                      <span className="flex min-w-0 items-center gap-3">
                        <Icon
                          className={`h-[18px] w-[18px] shrink-0 ${
                            active ? 'text-[#60A5FA]' : 'text-[#8B92A2]'
                          }`}
                        />
                        {!compact && <span className="truncate">{item.label}</span>}
                      </span>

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
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] px-3 py-2.5">
              <div className="flex items-center justify-between gap-2">
                <p className="truncate text-sm font-medium text-[#F4F5F7]">
                  {session.nombre || session.usuario}
                </p>
                <span
                  className={`shrink-0 rounded border px-2 py-0.5 text-[11px] font-medium ${
                    isCompanyAdmin
                      ? 'border-blue-500/35 bg-blue-500/15 text-blue-300'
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
          collapsed ? 'w-[72px]' : 'w-[264px]'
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
          <aside className="relative z-50 h-full w-[272px] max-w-[85vw]">
            {renderSidebarBody(true)}
          </aside>
        </div>
      )}

      {/* Full-width workspace column */}
      <div
        className={`flex min-h-screen w-full flex-col transition-[padding] duration-200 ${
          collapsed ? 'lg:pl-[72px]' : 'lg:pl-[264px]'
        }`}
      >
        {/* Sticky Shadcn utility topbar */}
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
              <PlanTierBadge plan={effectivePlan} />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            {session.companyId && (
              <span className="rounded-md border border-[#2A2E37] bg-[#14161B] px-2.5 py-1 font-mono text-[#CBD0DC]">
                {session.companyId}
              </span>
            )}
            <span className="rounded-md border border-[#2A2E37] bg-[#14161B] px-2.5 py-1 font-medium text-[#CBD0DC]">
              Rol: <strong className="text-[#F4F5F7]">{session.rol || (isCompanyAdmin ? 'Administrador' : 'Operador')}</strong>
            </span>
          </div>
        </header>

        {/* Full-width workspace container */}
        <main className="w-full flex-1 px-4 py-6 sm:px-7">{children}</main>
      </div>
    </div>
  );
}
