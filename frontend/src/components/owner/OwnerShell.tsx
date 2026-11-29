import { useEffect, useState, type ComponentType, type FormEvent, type ReactNode } from 'react';
import {
  BarChart3,
  Building2,
  ChevronRight,
  CreditCard,
  ExternalLink,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeft,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  X,
} from 'lucide-react';
import { AvatarInitials } from '@/components/owner/OwnerPrimitives';
import { BrandMark } from '@/components/BrandLogo';
import { ADMIN_CONFIG, PLATFORM_ADMIN_LABEL } from '@/config/site';
import { OWNER_NAV_ITEMS } from '@/data/ownerDashboardDemo';
import type { AuthSession } from '@/hooks/useAuth';
import type { OwnerSection } from '@/types/ownerDashboard';

const SIDEBAR_STORAGE_KEY = 'saas_owner_sidebar_collapsed';

const SECTION_ICONS: Record<OwnerSection, ComponentType<{ className?: string }>> = {
  general: LayoutDashboard,
  empresas: Building2,
  planes: Layers,
  suscripciones: CreditCard,
  estadisticas: BarChart3,
  seguridad: ShieldCheck,
  configuracion: Settings,
};

const NAV_GROUPS: Array<{ label: string; ids: OwnerSection[] }> = [
  { label: 'General', ids: ['general'] },
  { label: 'Gestión comercial', ids: ['empresas', 'planes', 'suscripciones', 'estadisticas'] },
  { label: 'Plataforma', ids: ['seguridad', 'configuracion'] },
];

interface OwnerShellProps {
  session: AuthSession;
  activeSection: OwnerSection;
  companyCount: number;
  activeSubCount: number;
  searchQuery: string;
  onSearchSubmit: (query: string) => void;
  onQuickCreateCompany: () => void;
  onSelectSection: (section: OwnerSection, route: string) => void;
  onOpenPublicHome: () => void;
  onLogout: () => void;
  children: ReactNode;
}

/**
 * Shadcn UI Kit inspired dark-charcoal shell for the SaaS Owner Console:
 * grouped collapsible sidebar, sticky utility header with quick search & CTA,
 * and full-width responsive canvas (#111216).
 */
export function OwnerShell({
  session,
  activeSection,
  companyCount,
  activeSubCount,
  searchQuery,
  onSearchSubmit,
  onQuickCreateCompany,
  onSelectSection,
  onOpenPublicHome,
  onLogout,
  children,
}: OwnerShellProps) {
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(SIDEBAR_STORAGE_KEY) === '1';
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);
  const [draftSearch, setDraftSearch] = useState(searchQuery);

  useEffect(() => {
    setDraftSearch(searchQuery);
  }, [searchQuery]);

  useEffect(() => {
    try {
      localStorage.setItem(SIDEBAR_STORAGE_KEY, collapsed ? '1' : '0');
    } catch {
      // ignore storage errors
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
    OWNER_NAV_ITEMS.find((item) => item.id === activeSection) ?? OWNER_NAV_ITEMS[0];

  const handleNavClick = (section: OwnerSection, route: string) => {
    onSelectSection(section, route);
    setMobileOpen(false);
  };

  const handleSearchForm = (event: FormEvent) => {
    event.preventDefault();
    onSearchSubmit(draftSearch);
  };

  const getBadgeCount = (id: OwnerSection): number | null => {
    if (id === 'empresas') return companyCount;
    if (id === 'suscripciones') return activeSubCount;
    return null;
  };

  const renderSidebarBody = (isMobile = false) => {
    const compact = collapsed && !isMobile;

    return (
      <div className="flex h-full flex-col border-r border-[#272A32] bg-[#16181D] select-none">
        {/* Brand header */}
        <div className="flex h-16 items-center justify-between gap-2 border-b border-[#272A32] px-4">
          <button
            type="button"
            onClick={() => handleNavClick('general', '/admin')}
            aria-label="Stockvia · Inicio del panel"
            className="flex min-w-0 cursor-pointer items-center gap-3 text-left"
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
              <BrandMark />
            </div>
            {!compact && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-[#F4F5F7]">
                  {ADMIN_CONFIG.name}
                </p>
                <p className="truncate text-xs text-[#949AA8]">Administración de plataforma</p>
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
          aria-label="Navegación de administración de plataforma"
        >
          {NAV_GROUPS.map((group) => {
            const items = group.ids
              .map((id) => OWNER_NAV_ITEMS.find((item) => item.id === id))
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
                  const count = getBadgeCount(item.id);

                  return (
                    <button
                      key={item.id}
                      type="button"
                      title={compact ? item.label : undefined}
                      onClick={() => handleNavClick(item.id, item.route)}
                      className={`flex w-full cursor-pointer items-center justify-between gap-2.5 rounded-lg px-3 py-2.5 text-sm transition-colors ${
                        compact ? 'justify-center px-0' : ''
                      } ${
                        active
                          ? 'border border-[#323746] bg-[#242833] font-medium text-white shadow-xs'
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

                      {!compact && count !== null && (
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium tabular-nums ${
                            active
                              ? 'bg-blue-500/20 text-blue-300'
                              : 'bg-[#22252E] text-[#949AA8]'
                          }`}
                        >
                          {count}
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
            <div className="flex items-center gap-3 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-2.5">
              <AvatarInitials name={session.nombre || session.usuario} tone="blue" />
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-1.5">
                  <p className="truncate text-sm font-medium text-[#F4F5F7]">
                    {session.nombre || session.usuario}
                  </p>
                  <span
                    title={PLATFORM_ADMIN_LABEL}
                    className="shrink-0 rounded border border-blue-500/35 bg-blue-500/15 px-1.5 py-0.5 text-[11px] font-medium text-blue-300"
                  >
                    Admin
                  </span>
                </div>
                <p className="truncate text-xs text-[#949AA8]">
                  {session.email || `${session.usuario}@plataforma.cloud`}
                </p>
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={onOpenPublicHome}
            title={compact ? 'Ver portada pública' : undefined}
            className={`flex w-full cursor-pointer items-center gap-2.5 rounded-lg border border-[#2A2E37] bg-[#1B1E26] px-3 py-2 text-xs font-medium text-[#C4C8D4] transition-colors hover:border-[#3A404F] hover:text-white ${
              compact ? 'justify-center px-0' : ''
            }`}
          >
            <ExternalLink className="h-4 w-4 shrink-0" />
            {!compact && <span>Ver portada pública</span>}
          </button>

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
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-[#272A32] bg-[#16181D]/95 px-4 backdrop-blur-md sm:px-7">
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

            <div className="flex min-w-0 items-center gap-1.5 text-sm">
              <span className="hidden text-[#949AA8] sm:inline">{PLATFORM_ADMIN_LABEL}</span>
              <ChevronRight className="hidden h-4 w-4 text-[#646B7A] sm:inline" />
              <span className="truncate font-semibold text-[#F4F5F7]">
                {currentMeta.label}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5 sm:gap-3">
            <form onSubmit={handleSearchForm} className="relative hidden md:block">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8B92A2]" />
              <input
                type="search"
                value={draftSearch}
                onChange={(e) => {
                  const val = e.target.value;
                  setDraftSearch(val);
                  if (activeSection === 'empresas') {
                    onSearchSubmit(val);
                  }
                }}
                placeholder="Buscar empresa o código..."
                className="h-9 w-56 rounded-lg border border-[#2A2E37] bg-[#111216] pl-9 pr-3 text-sm text-[#F4F5F7] placeholder-[#7A8191] focus:border-blue-500 focus:outline-none xl:w-64"
              />
            </form>

            <span className="hidden items-center rounded-md border border-blue-500/30 bg-blue-500/12 px-2.5 py-1 text-xs font-medium text-blue-300 xl:inline-flex">
              Stockvia · En vivo
            </span>

            <button
              type="button"
              onClick={onQuickCreateCompany}
              className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-3.5 text-xs font-semibold text-[#111216] transition-colors hover:bg-white sm:text-sm"
            >
              <Plus className="h-4 w-4" />
              <span>Nueva empresa</span>
            </button>
          </div>
        </header>

        {/* Full-width workspace container */}
        <main className="w-full flex-1 px-4 py-6 sm:px-7">{children}</main>
      </div>
    </div>
  );
}
