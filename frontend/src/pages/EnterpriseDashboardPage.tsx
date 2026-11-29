import { useCallback, useEffect, useState } from 'react';
import '@/styles/owner-shadcn-dark.css';
import '@/styles/client-dashboard.css';
import { AdminOnlyNotice } from '@/components/client/ClientPrimitives';
import { EnterpriseShell } from '@/components/enterprise/EnterpriseShell';
import { EnterpriseAlertsSection } from '@/components/enterprise/sections/EnterpriseAlertsSection';
import { EnterpriseAnalyticsSection } from '@/components/enterprise/sections/EnterpriseAnalyticsSection';
import { EnterpriseInventorySection } from '@/components/enterprise/sections/EnterpriseInventorySection';
import { EnterpriseMovementsSection } from '@/components/enterprise/sections/EnterpriseMovementsSection';
import { EnterpriseOverviewSection } from '@/components/enterprise/sections/EnterpriseOverviewSection';
import { EnterpriseReportsSection } from '@/components/enterprise/sections/EnterpriseReportsSection';
import { EnterpriseSecuritySection } from '@/components/enterprise/sections/EnterpriseSecuritySection';
import { EnterpriseSubscriptionSection } from '@/components/enterprise/sections/EnterpriseSubscriptionSection';
import { EnterpriseWarehousesSection } from '@/components/enterprise/sections/EnterpriseWarehousesSection';
import { EnterpriseWorkersSection } from '@/components/enterprise/sections/EnterpriseWorkersSection';
import { useToast } from '@/context/ToastContext';
import {
  ENTERPRISE_NAV_ITEMS,
  ENTERPRISE_PLAN_SPEC,
} from '@/data/enterpriseDashboardConfig';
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
  SaasUsagePayload,
} from '@/types/clientDashboard';
import type {
  EnterpriseAlertItem,
  EnterpriseSection,
  EnterpriseWarehouse,
  EnterpriseWarehouseStatus,
} from '@/types/enterpriseDashboard';

interface WarehouseApiRow {
  id: string;
  codigo: string;
  nombre: string;
  ubicacionClave: string;
  direccion: string;
  responsable: string;
  capacidad: number;
  estado: string;
  region: string;
  total: number;
  disponibles: number;
  alquiler: number;
  mantenimiento: number;
}

interface AlertsApiResponse {
  items: EnterpriseAlertItem[];
  unread_count: number;
  total_count: number;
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

interface EnterpriseDashboardPageProps {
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

const ROUTE_SECTION_MAP = new Map<string, EnterpriseSection>(
  ENTERPRISE_NAV_ITEMS.map((item) => [item.route, item.id]),
);

export function parseEnterpriseSection(pathname: string): EnterpriseSection {
  const normalized = pathname.replace(/\/+$/, '') || '/empresa';
  return ROUTE_SECTION_MAP.get(normalized) ?? 'ejecutivo';
}

function warehouseFromApi(row: WarehouseApiRow): EnterpriseWarehouse {
  const validStatus: EnterpriseWarehouseStatus =
    row.estado === 'Alta ocupación' || row.estado === 'En ajuste' ? row.estado : 'Operativo';
  return {
    id: row.id,
    name: row.nombre,
    code: row.codigo,
    locationKey: row.ubicacionClave,
    region: row.region || 'Sede Regional',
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
 * Phase 5 Executive Dashboard exclusive to Plan Empresarial ($200 USD/mes) on /empresa/*.
 */
export function EnterpriseDashboardPage({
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
}: EnterpriseDashboardPageProps) {
  const { notify } = useToast();
  const activeSection = parseEnterpriseSection(pathname);

  const [usage, setUsage] = useState<SaasUsagePayload | null>(null);
  const [warehouses, setWarehouses] = useState<EnterpriseWarehouse[]>([]);
  const [alerts, setAlerts] = useState<EnterpriseAlertItem[]>([]);
  const [unreadAlertsCount, setUnreadAlertsCount] = useState(0);
  const [loadingAlerts, setLoadingAlerts] = useState(false);

  const isCompanyAdmin = session.rol === 'Administrador' || session.superAdmin;
  const sessionModulesKey = session.modulos.join(',');
  const hasModule = useCallback(
    (mod: string) => isCompanyAdmin || (sessionModulesKey ? sessionModulesKey.split(',').includes(mod) : false),
    [isCompanyAdmin, sessionModulesKey],
  );
  const canEditInventory = session.rol !== 'Consulta' && hasModule('inventario');

  const refreshUsage = useCallback(() => {
    void apiRequest<SaasUsagePayload>('/saas/usage')
      .then(setUsage)
      .catch(() => undefined);
  }, []);

  const refreshWarehouses = useCallback(() => {
    if (!hasModule('dashboard') && !hasModule('inventario') && !hasModule('reportes')) return;
    void apiRequest<WarehouseApiRow[]>('/almacenes')
      .then((rows) => setWarehouses(rows.map(warehouseFromApi)))
      .catch(() => undefined);
  }, [hasModule]);

  const refreshAlerts = useCallback(() => {
    if (!hasModule('dashboard') && !hasModule('inventario') && !hasModule('reportes')) return;
    setLoadingAlerts(true);
    void apiRequest<AlertsApiResponse>('/empresa/alertas')
      .then((res) => {
        setAlerts(res.items);
        setUnreadAlertsCount(res.unread_count);
      })
      .catch(() => undefined)
      .finally(() => setLoadingAlerts(false));
  }, [hasModule]);

  useEffect(() => {
    refreshUsage();
    refreshWarehouses();
    refreshAlerts();
  }, [refreshUsage, refreshWarehouses, refreshAlerts, totalRegistros]);

  const companyName = usage?.company?.name || session.companyName || 'Corporación Empresarial';
  const effectiveEnterprisePlan: ClientPlanSpec = usage?.plan
    ? {
        ...ENTERPRISE_PLAN_SPEC,
        name: usage.plan.name || ENTERPRISE_PLAN_SPEC.name,
        priceMonthlyUsd: usage.plan.price_monthly_usd ?? ENTERPRISE_PLAN_SPEC.priceMonthlyUsd,
        compareAtUsd: usage.plan.compare_at_usd ?? ENTERPRISE_PLAN_SPEC.compareAtUsd,
        maxUsers: usage.limits?.users ?? usage.plan.users ?? ENTERPRISE_PLAN_SPEC.maxUsers,
        maxProducts: usage.limits?.products ?? usage.plan.products ?? ENTERPRISE_PLAN_SPEC.maxProducts,
        maxWarehouses:
          usage.limits?.warehouses ?? usage.plan.warehouses ?? ENTERPRISE_PLAN_SPEC.maxWarehouses,
        tagline: usage.plan.tagline || ENTERPRISE_PLAN_SPEC.tagline,
        features:
          usage.plan.benefits && usage.plan.benefits.length > 0
            ? usage.plan.benefits
            : ENTERPRISE_PLAN_SPEC.features,
        capabilities: {
          ...ENTERPRISE_PLAN_SPEC.capabilities,
          maxWarehouses:
            usage.limits?.warehouses ?? usage.plan.warehouses ?? ENTERPRISE_PLAN_SPEC.maxWarehouses,
        },
      }
    : ENTERPRISE_PLAN_SPEC;

  const handleSelectSection = (_section: EnterpriseSection, route: string) => {
    onNavigate(route);
  };

  const handleCreateWarehouse = async (payload: Omit<EnterpriseWarehouse, 'id'>) => {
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
        region: payload.region,
      }),
    });
    refreshWarehouses();
    refreshUsage();
    refreshAlerts();
    onRefreshDashboard();
    notify(`Almacén "${payload.name}" registrado correctamente.`);
  };

  const handleUpdateWarehouse = async (id: string, payload: Omit<EnterpriseWarehouse, 'id'>) => {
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
        region: payload.region,
      }),
    });
    refreshWarehouses();
    refreshUsage();
    refreshAlerts();
    onRefreshDashboard();
    notify(`Almacén "${payload.name}" actualizado correctamente.`);
  };

  const handleDeleteWarehouse = async (wh: EnterpriseWarehouse) => {
    try {
      await apiRequest<void>(`/almacenes/${encodeURIComponent(wh.id)}`, {
        method: 'DELETE',
      });
      refreshWarehouses();
      refreshUsage();
      refreshAlerts();
      onRefreshDashboard();
      notify(`Almacén "${wh.name}" eliminado.`);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo eliminar el almacén.');
    }
  };

  const handleToggleAlertRead = async (alertId: string, nextRead: boolean) => {
    try {
      const updated = await apiRequest<{
        alert_key: string;
        is_read: boolean;
        read_by: string | null;
        read_at: string | null;
      }>(`/empresa/alertas/${encodeURIComponent(alertId)}/estado`, {
        method: 'POST',
        body: JSON.stringify({ is_read: nextRead }),
      });
      setAlerts((prev) => {
        const nextList = prev.map((a) =>
          a.id === alertId
            ? {
                ...a,
                is_read: updated.is_read,
                read_by: updated.read_by,
                read_at: updated.read_at,
              }
            : a,
        );
        setUnreadAlertsCount(
          nextList.filter((a) => !a.is_read && a.severity !== 'Informativa').length,
        );
        return nextList;
      });
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo actualizar la alerta.');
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
    refreshAlerts();
    onRefreshDashboard();
    notify(`Renovación empresarial simulada hasta ${res.company.expires}.`);
  };

  const handleSimulateChangePlan = async (
    targetPlan: 'basic' | 'professional',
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
    onRefreshDashboard();
    notify(`Suscripción cambiada a Plan ${res.plan.name} (pago simulado).`);
    if (res.dashboard_route !== '/empresa') {
      onNavigate('/app', { replace: true });
    }
  };

  return (
    <EnterpriseShell
      session={session}
      companyName={companyName}
      effectivePlan={effectiveEnterprisePlan}
      isCompanyAdmin={isCompanyAdmin}
      activeSection={activeSection}
      alertCount={unreadAlertsCount}
      onSelectSection={handleSelectSection}
      onLogout={onLogout}
    >
      {activeSection === 'ejecutivo' && (
        hasModule('dashboard') ? (
          <EnterpriseOverviewSection
            resumen={resumen}
            usage={usage}
            effectivePlan={effectiveEnterprisePlan}
            warehouses={warehouses}
            alertCount={unreadAlertsCount}
            isCompanyAdmin={isCompanyAdmin}
            onNavigateSection={handleSelectSection}
          />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Dashboard ejecutivo"
            reason="Tu cuenta no tiene permiso asignado para visualizar el resumen ejecutivo."
            onBackToDashboard={() => onNavigate('/empresa/inventario')}
          />
        )
      )}

      {activeSection === 'inventario' && (
        hasModule('inventario') || hasModule('reportes') ? (
          <EnterpriseInventorySection
            effectivePlan={effectiveEnterprisePlan}
            canEditInventory={canEditInventory}
            warehouses={warehouses}
            onBulkImported={() => {
              refreshUsage();
              refreshAlerts();
              onRefreshDashboard();
            }}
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
            reason="Tu cuenta no tiene permiso asignado para acceder al inventario corporativo."
            onBackToDashboard={() => onNavigate('/empresa')}
          />
        )
      )}

      {activeSection === 'almacenes' && (
        hasModule('inventario') ? (
          <EnterpriseWarehousesSection
            effectivePlan={effectiveEnterprisePlan}
            warehouses={warehouses}
            resumen={resumen}
            conteoUbicaciones={conteoUbicaciones}
            isCompanyAdmin={isCompanyAdmin}
            onCreateWarehouse={handleCreateWarehouse}
            onUpdateWarehouse={handleUpdateWarehouse}
            onDeleteWarehouse={handleDeleteWarehouse}
            onInspectWarehouseInventory={(locationKey) => {
              onUbicacionChange(locationKey);
              onPaginaChange(1);
              onNavigate('/empresa/inventario');
            }}
          />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Almacenes"
            reason="Tu cuenta no tiene permiso asignado para consultar la red de almacenes."
            onBackToDashboard={() => onNavigate('/empresa')}
          />
        )
      )}

      {activeSection === 'movimientos' && (
        hasModule('movimientos') ? (
          <EnterpriseMovementsSection />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Movimientos"
            reason="Tu cuenta no tiene permiso asignado para acceder al historial de movimientos."
            onBackToDashboard={() => onNavigate('/empresa')}
          />
        )
      )}

      {activeSection === 'reportes' && (
        hasModule('reportes') ? (
          <EnterpriseReportsSection resumen={resumen} usage={usage} warehouses={warehouses} />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Reportes"
            reason="Tu cuenta no tiene permiso asignado para generar o descargar reportes."
            onBackToDashboard={() => onNavigate('/empresa')}
          />
        )
      )}

      {activeSection === 'trabajadores' && (
        <EnterpriseWorkersSection
          effectivePlan={effectiveEnterprisePlan}
          currentUserId={session.id}
          companyCode={usage?.company?.id || session.companyId}
          isCompanyAdmin={isCompanyAdmin}
          onUsersChanged={() => {
            refreshUsage();
            refreshAlerts();
          }}
          onBackToDashboard={() => onNavigate('/empresa')}
          onOpenSubscription={() => onNavigate('/empresa/suscripcion')}
        />
      )}

      {activeSection === 'analitica' && (
        hasModule('dashboard') || hasModule('inventario') || hasModule('reportes') ? (
          <EnterpriseAnalyticsSection resumen={resumen} warehouses={warehouses} />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Analítica empresarial"
            reason="Tu cuenta no tiene permisos para consultar analítica empresarial."
            onBackToDashboard={() => onNavigate('/empresa')}
          />
        )
      )}

      {activeSection === 'alertas' && (
        hasModule('dashboard') || hasModule('inventario') || hasModule('reportes') ? (
          <EnterpriseAlertsSection
            alerts={alerts}
            loading={loadingAlerts}
            onToggleAlertRead={handleToggleAlertRead}
            onNavigate={(route) => onNavigate(route)}
          />
        ) : (
          <AdminOnlyNotice
            sectionTitle="Centro de alertas"
            reason="Tu cuenta no tiene permisos para acceder al centro de alertas."
            onBackToDashboard={() => onNavigate('/empresa')}
          />
        )
      )}

      {activeSection === 'seguridad' && (
        <EnterpriseSecuritySection
          isCompanyAdmin={isCompanyAdmin}
          onBackToDashboard={() => onNavigate('/empresa')}
        />
      )}

      {activeSection === 'suscripcion' && (
        <EnterpriseSubscriptionSection
          companyName={companyName}
          usage={usage}
          effectivePlan={effectiveEnterprisePlan}
          isCompanyAdmin={isCompanyAdmin}
          onSimulateRenew={handleSimulateRenew}
          onSimulateChangePlan={handleSimulateChangePlan}
          onBackToDashboard={() => onNavigate('/empresa')}
        />
      )}
    </EnterpriseShell>
  );
}
