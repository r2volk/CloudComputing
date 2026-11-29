import { useCallback, useEffect, useState } from 'react';
import '@/styles/owner-shadcn-dark.css';
import '@/styles/client-dashboard.css';
import { ClientShell } from '@/components/client/ClientShell';
import { AdminOnlyNotice } from '@/components/client/ClientPrimitives';
import { ClientInventorySection } from '@/components/client/sections/ClientInventorySection';
import { ClientMovementsSection } from '@/components/client/sections/ClientMovementsSection';
import { ClientOverviewSection } from '@/components/client/sections/ClientOverviewSection';
import { ClientReportsSection } from '@/components/client/sections/ClientReportsSection';
import { ClientSubscriptionSection } from '@/components/client/sections/ClientSubscriptionSection';
import { ClientWarehousesSection } from '@/components/client/sections/ClientWarehousesSection';
import { ClientWorkersSection } from '@/components/client/sections/ClientWorkersSection';
import { useToast } from '@/context/ToastContext';
import { ADMIN_CONFIG } from '@/config/site';
import { CLIENT_PLANS } from '@/data/clientDashboardConfig';
import type { AuthSession, TenantPlanId } from '@/hooks/useAuth';
import { apiRequest } from '@/lib/api';
import type { UbicacionFiltro } from '@/pages/InventarioPage';
import type {
  DashboardResumen,
  InventarioCategoria,
  InventarioCategoriaId,
  InventarioRegistro,
} from '@/types';
import type {
  ClientPlanSpec,
  ClientPlanTier,
  ClientSection,
  DemoWarehouse,
  SaasUsagePayload,
  WarehouseStatus,
} from '@/types/clientDashboard';

interface WarehouseApiRow {
  id: string;
  codigo: string;
  nombre: string;
  ubicacionClave: string;
  direccion: string;
  responsable: string;
  capacidad: number;
  estado: string;
  total: number;
  disponibles: number;
  alquiler: number;
  mantenimiento: number;
}

interface SubscriptionMutationResult {
  company: {
    id: string;
    name: string;
    plan_id: TenantPlanId;
    expires: string;
    status: string;
  };
  plan: {
    id: TenantPlanId;
    name: string;
  };
  dashboard_route: string;
}

interface ClientDashboardPageProps {
  session: AuthSession;
  pathname: string;
  search?: string;
  onNavigate: (to: string, options?: { replace?: boolean }) => void;
  onLogout: () => void;
  onSessionUpdated: (partial: Partial<AuthSession>) => void;
  onRefreshDashboard: () => void;
  resumen: DashboardResumen | null;
  estadoActivo: string;
  onEstadoChange: (estado: string) => void;
  registrosInventario: InventarioRegistro[];
  conteoUbicaciones: Array<{ ubicacion: string; total: number; disponibles: number }>;
  categoriaActiva: InventarioCategoriaId | 'all';
  ubicacionActiva: UbicacionFiltro;
  pagina: number;
  paginas: number;
  totalRegistros: number;
  onCategoriaChange: (categoriaId: InventarioCategoriaId | 'all') => void;
  onUbicacionChange: (ubicacion: UbicacionFiltro) => void;
  onPaginaChange: (pagina: number) => void;
  onRefreshInventory: () => void;
  estadosInventario: string[];
  categoriasPersonalizadas: InventarioCategoria[];
  onAgregarCategoria: (categoria: InventarioCategoria) => void;
  onEliminarCategoria: (categoriaId: InventarioCategoriaId) => void;
  onAgregarEstado: (estado: string) => void;
  onRenombrarEstado: (anterior: string, nuevo: string) => void;
  onEliminarEstado: (estado: string) => void;
  onAgregarRegistro: (registro: InventarioRegistro) => Promise<void> | void;
  onActualizarRegistro: (registro: InventarioRegistro) => Promise<void> | void;
  onEliminarRegistro: (registro: InventarioRegistro) => void;
}

const ROUTE_MAP: Record<string, ClientSection> = {
  '/app': 'dashboard',
  '/app/dashboard': 'dashboard',
  '/dashboard': 'dashboard',
  '/app/inventario': 'inventario',
  '/inventario': 'inventario',
  '/app/almacenes': 'almacenes',
  '/almacenes': 'almacenes',
  '/app/movimientos': 'movimientos',
  '/movimientos': 'movimientos',
  '/app/reportes': 'reportes',
  '/reportes': 'reportes',
  '/app/trabajadores': 'trabajadores',
  '/app/configuracion': 'trabajadores',
  '/configuracion': 'trabajadores',
  '/app/suscripcion': 'suscripcion',
  '/suscripcion': 'suscripcion',
};

export function parseClientSection(pathname: string): ClientSection {
  const normalized = pathname.replace(/\/+$/, '') || '/app';
  return ROUTE_MAP[normalized] ?? 'dashboard';
}

function warehouseFromApi(row: WarehouseApiRow): DemoWarehouse {
  const validStatus: WarehouseStatus =
    row.estado === 'Alta ocupación' || row.estado === 'En ajuste' ? row.estado : 'Operativo';
  return {
    id: row.id,
    name: row.nombre,
    code: row.codigo,
    locationKey: row.ubicacionClave,
    address: row.direccion,
    manager: row.responsable,
    capacity: row.capacidad,
    status: validStatus,
    total: row.total,
    disponibles: row.disponibles,
    alquiler: row.alquiler,
    mantenimiento: row.mantenimiento,
  };
}

/**
 * Phase 4 SaaS Client Company Dashboard (Plans Básico & Profesional).
 * Connected to real backend inventory, warehouses, movements, reports, users,
 * quota enforcement, and simulated subscription lifecycle.
 */
export function ClientDashboardPage({
  session,
  pathname,
  onNavigate,
  onLogout,
  onSessionUpdated,
  onRefreshDashboard,
  resumen,
  estadoActivo,
  onEstadoChange,
  registrosInventario,
  conteoUbicaciones,
  categoriaActiva,
  ubicacionActiva,
  pagina,
  paginas,
  totalRegistros,
  onCategoriaChange,
  onUbicacionChange,
  onPaginaChange,
  onRefreshInventory,
  estadosInventario,
  categoriasPersonalizadas,
  onAgregarCategoria,
  onEliminarCategoria,
  onAgregarEstado,
  onRenombrarEstado,
  onEliminarEstado,
  onAgregarRegistro,
  onActualizarRegistro,
  onEliminarRegistro,
}: ClientDashboardPageProps) {
  const { notify } = useToast();
  const activeSection = parseClientSection(pathname);

  const [usage, setUsage] = useState<SaasUsagePayload | null>(null);
  const [warehouses, setWarehouses] = useState<DemoWarehouse[]>([]);
  const [proCatalog, setProCatalog] = useState<{
    priceMonthlyUsd: number;
    users: number;
    products: number;
    warehouses: number;
  }>({ priceMonthlyUsd: 59, users: 10, products: 2000, warehouses: 3 });

  useEffect(() => {
    if (!ADMIN_CONFIG.apiUrl) return;
    let active = true;
    void fetch(`${ADMIN_CONFIG.apiUrl}/saas/public-plans`, { credentials: 'include' })
      .then(async (res) =>
        res.ok
          ? ((await res.json()) as Array<{
              id: string;
              price_monthly_usd: number;
              users: number;
              products: number;
              warehouses: number;
            }>)
          : null,
      )
      .then((rows) => {
        if (!active || !Array.isArray(rows)) return;
        const pro = rows.find((p) => p.id === 'professional');
        if (pro) {
          setProCatalog({
            priceMonthlyUsd: pro.price_monthly_usd,
            users: pro.users,
            products: pro.products,
            warehouses: pro.warehouses,
          });
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const refreshUsage = useCallback(() => {
    void apiRequest<SaasUsagePayload>('/saas/usage')
      .then(setUsage)
      .catch(() => undefined);
  }, []);

  const refreshWarehouses = useCallback(() => {
    void apiRequest<WarehouseApiRow[]>('/almacenes')
      .then((rows) => setWarehouses(rows.map(warehouseFromApi)))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    refreshUsage();
    refreshWarehouses();
  }, [refreshUsage, refreshWarehouses, totalRegistros]);

  const realPlanTier: ClientPlanTier =
    usage?.company?.plan_id === 'professional' || session.planId === 'professional'
      ? 'professional'
      : 'basic';
  const basePlan = CLIENT_PLANS[realPlanTier];
  const effectivePlan: ClientPlanSpec = usage?.plan
    ? {
        ...basePlan,
        name: usage.plan.name || basePlan.name,
        priceMonthlyUsd: usage.plan.price_monthly_usd ?? basePlan.priceMonthlyUsd,
        compareAtUsd: usage.plan.compare_at_usd ?? basePlan.compareAtUsd,
        maxUsers: usage.limits?.users ?? usage.plan.users ?? basePlan.maxUsers,
        maxProducts: usage.limits?.products ?? usage.plan.products ?? basePlan.maxProducts,
        maxWarehouses: usage.limits?.warehouses ?? usage.plan.warehouses ?? basePlan.maxWarehouses,
        tagline: usage.plan.tagline || basePlan.tagline,
        features:
          usage.plan.benefits && usage.plan.benefits.length > 0
            ? usage.plan.benefits
            : basePlan.features,
        capabilities: {
          advancedStats: usage.capabilities?.advanced_stats ?? basePlan.capabilities.advancedStats,
          advancedReports:
            usage.capabilities?.advanced_reports ?? basePlan.capabilities.advancedReports,
          advancedWorkers:
            usage.capabilities?.advanced_workers ?? basePlan.capabilities.advancedWorkers,
          maxWarehouses:
            usage.limits?.warehouses ?? usage.plan.warehouses ?? basePlan.capabilities.maxWarehouses,
          pdfReports: usage.capabilities?.pdf_reports ?? basePlan.capabilities.pdfReports,
          csvExport: usage.capabilities?.csv_export ?? basePlan.capabilities.csvExport,
        },
      }
    : basePlan;

  const isCompanyAdmin = session.rol === 'Administrador' || session.superAdmin;
  const hasModule = (mod: string) => isCompanyAdmin || session.modulos.includes(mod as never);
  const canEditInventory = session.rol !== 'Consulta' && hasModule('inventario');

  const companyName = usage?.company?.name || session.companyName || 'Mi Empresa';

  const handleSelectSection = (_section: ClientSection, route: string) => {
    onNavigate(route);
  };

  const handleOpenUpgrade = () => {
    if (isCompanyAdmin) {
      onNavigate('/app/suscripcion');
      return;
    }
    notify('Solicita al administrador de tu empresa actualizar el plan.');
  };

  const handleCreateWarehouse = async (payload: Omit<DemoWarehouse, 'id'>) => {
    await apiRequest<WarehouseApiRow>('/almacenes', {
      method: 'POST',
      body: JSON.stringify({
        codigo: payload.code,
        nombre: payload.name,
        ubicacionClave: payload.locationKey,
        direccion: payload.address,
        responsable: payload.manager,
        capacidad: payload.capacity,
        estado: payload.status,
      }),
    });
    refreshWarehouses();
    refreshUsage();
    onRefreshDashboard();
    notify(`Almacén "${payload.name}" registrado correctamente.`);
  };

  const handleUpdateWarehouse = async (id: string, payload: Omit<DemoWarehouse, 'id'>) => {
    await apiRequest<WarehouseApiRow>(`/almacenes/${encodeURIComponent(id)}`, {
      method: 'PUT',
      body: JSON.stringify({
        codigo: payload.code,
        nombre: payload.name,
        ubicacionClave: payload.locationKey,
        direccion: payload.address,
        responsable: payload.manager,
        capacidad: payload.capacity,
        estado: payload.status,
      }),
    });
    refreshWarehouses();
    refreshUsage();
    onRefreshDashboard();
    notify(`Almacén "${payload.name}" actualizado correctamente.`);
  };

  const handleDeleteWarehouse = async (wh: DemoWarehouse) => {
    try {
      await apiRequest<void>(`/almacenes/${encodeURIComponent(wh.id)}`, {
        method: 'DELETE',
      });
      refreshWarehouses();
      refreshUsage();
      onRefreshDashboard();
      notify(`Almacén "${wh.name}" eliminado.`);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo eliminar el almacén.');
    }
  };

  const handleSimulateRenew = async (paymentMethod: string) => {
    const res = await apiRequest<SubscriptionMutationResult>('/saas/subscription/renew', {
      method: 'POST',
      body: JSON.stringify({
        payment_method: paymentMethod,
        simulated_payment_confirmed: true,
      }),
    });
    refreshUsage();
    onRefreshDashboard();
    notify(`Renovación mensual simulada completada hasta ${res.company.expires}.`);
  };

  const handleSimulateChangePlan = async (
    targetPlan: ClientPlanTier | 'enterprise',
    paymentMethod: string,
  ) => {
    const res = await apiRequest<SubscriptionMutationResult>('/saas/subscription/change-plan', {
      method: 'POST',
      body: JSON.stringify({
        plan_id: targetPlan,
        payment_method: paymentMethod,
        simulated_payment_confirmed: true,
      }),
    });
    onSessionUpdated({ planId: res.company.plan_id });
    refreshUsage();
    refreshWarehouses();
    onRefreshDashboard();
    notify(`Suscripción actualizada a Plan ${res.plan.name} (pago simulado).`);
    if (res.dashboard_route === '/empresa') {
      onNavigate('/empresa', { replace: true });
    }
  };

  return (
    <ClientShell
      session={session}
      companyName={companyName}
      effectivePlan={effectivePlan}
      isCompanyAdmin={isCompanyAdmin}
      activeSection={activeSection}
      onSelectSection={handleSelectSection}
      onLogout={onLogout}
    >
      {activeSection === 'dashboard' && (
        <ClientOverviewSection
          resumen={resumen}
          usage={usage}
          effectivePlan={effectivePlan}
          professionalPlan={proCatalog}
          warehouses={warehouses}
          isCompanyAdmin={isCompanyAdmin}
          onNavigateSection={handleSelectSection}
          onOpenUpgrade={handleOpenUpgrade}
        />
      )}

      {activeSection === 'inventario' && (
        hasModule('inventario') || hasModule('reportes') ? (
          <ClientInventorySection
            effectivePlan={effectivePlan}
            canEditInventory={canEditInventory}
            warehouses={warehouses}
            estadoActivo={estadoActivo}
            onEstadoChange={onEstadoChange}
            registrosInventario={registrosInventario}
            categoriaActiva={categoriaActiva}
            ubicacionActiva={ubicacionActiva}
            pagina={pagina}
            paginas={paginas}
            totalRegistros={totalRegistros}
            onCategoriaChange={onCategoriaChange}
            onUbicacionChange={onUbicacionChange}
            onPaginaChange={onPaginaChange}
            onRefresh={onRefreshInventory}
            estadosInventario={estadosInventario}
            categoriasPersonalizadas={categoriasPersonalizadas}
            onAgregarCategoria={onAgregarCategoria}
            onEliminarCategoria={onEliminarCategoria}
            onAgregarEstado={onAgregarEstado}
            onRenombrarEstado={onRenombrarEstado}
            onEliminarEstado={onEliminarEstado}
            onAgregarRegistro={onAgregarRegistro}
            onActualizarRegistro={onActualizarRegistro}
            onEliminarRegistro={onEliminarRegistro}
          />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Inventario"
            reason="Tu cuenta no tiene permiso asignado para acceder al módulo de inventario."
            onBackToDashboard={() => onNavigate('/app')}
          />
        )
      )}

      {activeSection === 'almacenes' && (
        hasModule('inventario') ? (
          <ClientWarehousesSection
            warehouses={warehouses}
            effectivePlan={effectivePlan}
            resumen={resumen}
            conteoUbicaciones={conteoUbicaciones}
            isCompanyAdmin={isCompanyAdmin}
            onCreateWarehouse={handleCreateWarehouse}
            onUpdateWarehouse={handleUpdateWarehouse}
            onDeleteWarehouse={handleDeleteWarehouse}
            onInspectWarehouseInventory={(locationKey) => {
              onUbicacionChange(locationKey);
              onPaginaChange(1);
              onNavigate('/app/inventario');
            }}
            onOpenUpgrade={handleOpenUpgrade}
          />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Almacenes"
            reason="Tu cuenta no tiene permiso asignado para consultar los almacenes."
            onBackToDashboard={() => onNavigate('/app')}
          />
        )
      )}

      {activeSection === 'movimientos' && (
        hasModule('movimientos') ? (
          <ClientMovementsSection
            effectivePlan={effectivePlan}
            onOpenUpgrade={handleOpenUpgrade}
          />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Movimientos"
            reason="Tu cuenta no tiene permiso asignado para consultar el historial de movimientos."
            onBackToDashboard={() => onNavigate('/app')}
          />
        )
      )}

      {activeSection === 'reportes' && (
        hasModule('reportes') ? (
          <ClientReportsSection
            effectivePlan={effectivePlan}
            resumen={resumen}
            warehouses={warehouses}
            isCompanyAdmin={isCompanyAdmin}
            onOpenUpgrade={handleOpenUpgrade}
          />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Reportes"
            reason="Tu cuenta no tiene permiso asignado para generar o descargar reportes."
            onBackToDashboard={() => onNavigate('/app')}
          />
        )
      )}

      {activeSection === 'trabajadores' && (
        <ClientWorkersSection
          currentUserId={session.id}
          companyCode={usage?.company?.id || session.companyId}
          isCompanyAdmin={isCompanyAdmin}
          effectivePlan={effectivePlan}
          onUsersChanged={refreshUsage}
          onBackToDashboard={() => onNavigate('/app')}
          onOpenUpgrade={handleOpenUpgrade}
        />
      )}

      {activeSection === 'suscripcion' && (
        <ClientSubscriptionSection
          companyName={companyName}
          usage={usage}
          effectivePlan={effectivePlan}
          isCompanyAdmin={isCompanyAdmin}
          onSimulateRenew={handleSimulateRenew}
          onSimulateChangePlan={handleSimulateChangePlan}
          onBackToDashboard={() => onNavigate('/app')}
        />
      )}
    </ClientShell>
  );
}
