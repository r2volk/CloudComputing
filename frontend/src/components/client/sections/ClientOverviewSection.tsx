import { useState } from 'react';
import {
  ArrowRight,
  Boxes,
  CheckCircle2,
  CircleDollarSign,
  History,
  Layers,
  RotateCcw,
  Wrench,
} from 'lucide-react';
import {
  ActivityTrendChart,
  CategoryBarChart,
  StatusDonutChart,
  WarehouseOccupancyChart,
} from '@/components/client/ClientCharts';
import {
  ClientCard,
  ClientKpiTile,
  ClientModal,
  QuotaMeter,
  UpgradeLockCard,
} from '@/components/client/ClientPrimitives';
import type { DashboardResumen } from '@/types';
import type {
  ClientPlanSpec,
  ClientSection,
  DemoWarehouse,
  SaasUsagePayload,
} from '@/types/clientDashboard';

interface ClientOverviewSectionProps {
  resumen: DashboardResumen | null;
  usage: SaasUsagePayload | null;
  effectivePlan: ClientPlanSpec;
  professionalPlan?: {
    priceMonthlyUsd: number;
    users: number;
    products: number;
    warehouses: number;
  };
  warehouses: DemoWarehouse[];
  isCompanyAdmin: boolean;
  onNavigateSection: (section: ClientSection, route: string) => void;
  onOpenUpgrade: () => void;
}

type CounterType = 'total' | 'available' | 'rented' | 'maintenance' | 'categories' | 'value';

const TECHNICAL_STATUSES = [
  'Revisar',
  'Mantenimiento',
  'Diagnóstico',
  'Reparación',
  'Reemplazo requerido',
  'Reservado para reemplazo',
];

const priceFormatter = new Intl.NumberFormat('es-PE', {
  style: 'currency',
  currency: 'PEN',
  minimumFractionDigits: 2,
});

const dateFormatter = new Intl.DateTimeFormat('es-PE', {
  dateStyle: 'medium',
  timeStyle: 'short',
});

export function ClientOverviewSection({
  resumen,
  usage,
  effectivePlan,
  professionalPlan = { priceMonthlyUsd: 59, users: 10, products: 2000, warehouses: 3 },
  warehouses,
  isCompanyAdmin,
  onNavigateSection,
  onOpenUpgrade,
}: ClientOverviewSectionProps) {
  const [selectedCounter, setSelectedCounter] = useState<CounterType | null>(null);

  if (!resumen) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 animate-pulse">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-36 rounded-xl border border-[#2A2E37] bg-[#181A20]" />
        ))}
      </div>
    );
  }

  const available = resumen.inventarioPorEstado.Disponible ?? 0;
  const rented = resumen.inventarioPorEstado.Alquiler ?? 0;
  const maintenance = TECHNICAL_STATUSES.reduce(
    (sum, s) => sum + (resumen.inventarioPorEstado[s] ?? 0),
    0,
  );
  const othersCount = Math.max(0, resumen.inventarioTotal - available - rented - maintenance);
  const availablePct =
    resumen.inventarioTotal > 0
      ? Math.round((available / resumen.inventarioTotal) * 100)
      : 0;

  const usersUsed = usage?.used?.users ?? 0;
  const productsUsed = usage?.used?.products ?? resumen.inventarioTotal;
  const warehousesUsed = usage?.used?.warehouses ?? warehouses.length;

  const statusSlices = [
    { label: 'Disponible', count: available, color: '#10B981' },
    { label: 'En alquiler', count: rented, color: '#3B82F6' },
    { label: 'Servicio técnico', count: maintenance, color: '#F59E0B' },
    { label: 'Otros estados', count: othersCount, color: '#64748B' },
  ].filter((s) => s.count > 0);

  const visibleWarehouses = warehouses
    .slice(0, effectivePlan.capabilities.maxWarehouses)
    .map((wh) => {
      const match = resumen.inventarioPorUbicacion.find(
        (u) => u.ubicacion === wh.locationKey,
      );
      return {
        name: wh.name,
        used: match?.total ?? 0,
        capacity: wh.capacity,
      };
    });

  const modalRows = (() => {
    switch (selectedCounter) {
      case 'available':
        return {
          title: 'Productos disponibles',
          subtitle: 'Stock operativo listo para asignación o despacho',
          rows: resumen.inventarioPorUbicacion.map((loc) => ({
            label: loc.ubicacion,
            value: `${loc.disponibles} / ${loc.total}`,
          })),
        };
      case 'rented':
        return {
          title: 'Productos en alquiler',
          subtitle: 'Equipos asignados fuera de almacén',
          rows: resumen.inventarioPorUbicacion
            .filter((loc) => loc.alquiler > 0)
            .map((loc) => ({ label: loc.ubicacion, value: `${loc.alquiler} equipos` })),
        };
      case 'maintenance':
        return {
          title: 'En servicio técnico',
          subtitle: 'Diagnóstico, reparación o revisión activa',
          rows: TECHNICAL_STATUSES.map((state) => ({
            label: state,
            value: `${resumen.inventarioPorEstado[state] ?? 0} equipos`,
          })).filter((r) => !r.value.startsWith('0 ')),
        };
      case 'categories':
      case 'value':
        return {
          title:
            selectedCounter === 'value'
              ? 'Composición del valor registrado'
              : 'Categorías activas',
          subtitle:
            selectedCounter === 'value'
              ? `Valor total acumulado: ${priceFormatter.format(resumen.valorInventario)}`
              : 'Resumen por categoría de inventario',
          rows: resumen.categorias.map((c) => ({
            label: c.categoria,
            value: `${c.disponibles} disp. / ${c.total} total`,
          })),
        };
      case 'total':
      default:
        return {
          title: 'Desglose total de productos',
          subtitle: 'Distribución por estado operativo',
          rows: Object.entries(resumen.inventarioPorEstado).map(([state, val]) => ({
            label: state,
            value: `${val} equipos`,
          })),
        };
    }
  })();

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Page heading */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Dashboard operativo
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            Indicadores de inventario, disponibilidad actual, límites del plan y actividad reciente.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => onNavigateSection('inventario', '/app/inventario')}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-500"
          >
            Ir al inventario
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Primary 4-column KPI Bento */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <ClientKpiTile
          label="Total de productos"
          value={resumen.inventarioTotal.toLocaleString('en-US')}
          delta={`${resumen.categorias.length} cat.`}
          hint="Clic para ver desglose por estado"
          icon={<Boxes className="h-4 w-4" />}
          onClick={() => setSelectedCounter('total')}
          accent
        />
        <ClientKpiTile
          label="Disponibles"
          value={available.toLocaleString('en-US')}
          delta={`${availablePct}%`}
          deltaTone="positive"
          hint="Listos para asignar o despachar"
          icon={<CheckCircle2 className="h-4 w-4" />}
          onClick={() => setSelectedCounter('available')}
        />
        <ClientKpiTile
          label="En alquiler / Taller"
          value={`${rented} / ${maintenance}`}
          deltaTone={maintenance > 0 ? 'warning' : 'neutral'}
          delta={maintenance > 0 ? 'Revisión' : 'Al día'}
          hint="En alquiler vs servicio técnico"
          icon={maintenance > 0 ? <Wrench className="h-4 w-4" /> : <RotateCcw className="h-4 w-4" />}
          onClick={() => setSelectedCounter(maintenance > 0 ? 'maintenance' : 'rented')}
        />
        <ClientKpiTile
          label="Valor del inventario"
          value={priceFormatter.format(resumen.valorInventario)}
          delta={`${resumen.categorias.length} líneas`}
          hint="Precio acumulado de adquisición"
          icon={<CircleDollarSign className="h-4 w-4" />}
          onClick={() => setSelectedCounter('value')}
        />
      </section>

      {/* Subscription limits consumption */}
      <ClientCard
        title={`Consumo del Plan ${effectivePlan.name}`}
        subtitle={`Capacidad incluida en tu suscripción mensual de $${effectivePlan.priceMonthlyUsd} USD/mes`}
        action={
          isCompanyAdmin ? (
            <button
              type="button"
              onClick={() => onNavigateSection('suscripcion', '/app/suscripcion')}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#20232B] px-3.5 py-2 text-xs font-medium text-[#E2E5EC] transition-colors hover:border-[#3D4354] hover:text-white"
            >
              Administrar plan
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          ) : (
            <span className="rounded-md border border-[#2E333E] bg-[#20232B] px-2.5 py-1 text-xs text-[#949AA8]">
              Vista de equipo
            </span>
          )
        }
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <QuotaMeter
            label="Usuarios de la empresa"
            used={usersUsed}
            limit={effectivePlan.maxUsers}
          />
          <QuotaMeter
            label="Productos registrados"
            used={productsUsed}
            limit={effectivePlan.maxProducts}
          />
          <QuotaMeter
            label="Almacenes habilitados"
            used={warehousesUsed}
            limit={effectivePlan.maxWarehouses}
          />
        </div>
      </ClientCard>

      {/* 12-col Category & Status distribution */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <ClientCard
          title="Distribución por categorías"
          subtitle="Stock disponible frente al total registrado por categoría"
          className="xl:col-span-8"
          action={
            <button
              type="button"
              onClick={() => setSelectedCounter('categories')}
              className="inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-blue-400 hover:text-blue-300"
            >
              <Layers className="h-3.5 w-3.5" />
              Detalle
            </button>
          }
        >
          <CategoryBarChart
            items={resumen.categorias.map((c) => ({
              category: c.categoria,
              total: c.total,
              available: c.disponibles,
            }))}
          />
        </ClientCard>

        <ClientCard
          title="Estado del stock"
          subtitle="Proporción operativa actual"
          className="xl:col-span-4"
        >
          <StatusDonutChart slices={statusSlices} total={resumen.inventarioTotal} />
        </ClientCard>
      </div>

      {/* Plan-differentiated analytics block */}
      {effectivePlan.capabilities.advancedStats ? (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <ClientCard
            title="Ocupación por almacén"
            subtitle="Comparativa multi-almacén incluida en tu Plan Profesional"
          >
            <WarehouseOccupancyChart items={visibleWarehouses} />
          </ClientCard>

          <ClientCard
            title="Tendencia mensual de operaciones"
            subtitle="Historial real de movimientos registrados en tu empresa"
          >
            <ActivityTrendChart data={resumen.tendenciaMensual ?? []} />
          </ClientCard>
        </div>
      ) : (
        <UpgradeLockCard
          title="Estadísticas avanzadas y comparativa multi-almacén"
          description={`El Plan Básico incluye indicadores y distribución esenciales. Actualiza al Plan Profesional ($${professionalPlan.priceMonthlyUsd} USD/mes) para desbloquear tendencias mensuales, comparativas de hasta ${professionalPlan.warehouses} almacenes y reportes en PDF.`}
          highlights={[
            `Comparativa de hasta ${professionalPlan.warehouses} almacenes`,
            'Tendencia mensual interactiva',
            `Hasta ${professionalPlan.products.toLocaleString('en-US')} productos y ${professionalPlan.users} usuarios`,
          ]}
          canManageSubscription={isCompanyAdmin}
          onUpgradeClick={onOpenUpgrade}
        />
      )}

      {/* Recent movements */}
      <ClientCard
        title="Movimientos recientes"
        subtitle="Últimas acciones registradas en tu organización"
        action={
          <button
            type="button"
            onClick={() => onNavigateSection('movimientos', '/app/movimientos')}
            className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-blue-400 hover:text-blue-300"
          >
            Ver historial completo
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        }
      >
        {resumen.movimientosRecientes.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[#2E333E] py-8 text-center text-sm text-[#949AA8]">
            Aún no hay movimientos registrados.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {resumen.movimientosRecientes.slice(0, 6).map((mov) => (
              <div
                key={mov.id}
                className="flex items-start justify-between gap-3 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#2E333E] bg-[#22252E] text-blue-400">
                    <History className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-[#F4F5F7]">{mov.usuario}</span>
                      <span className="rounded border border-blue-500/30 bg-blue-500/12 px-2 py-0.5 text-xs font-medium text-blue-300">
                        {mov.accion}
                      </span>
                      <span className="font-mono text-xs text-violet-300">
                        {mov.elemento}
                      </span>
                    </div>
                    <p className="mt-1 truncate text-xs text-[#949AA8]">{mov.detalle}</p>
                  </div>
                </div>
                <span className="shrink-0 text-xs text-[#7A8191]">
                  {dateFormatter.format(new Date(mov.fecha))}
                </span>
              </div>
            ))}
          </div>
        )}
      </ClientCard>

      {/* KPI drilldown modal */}
      <ClientModal
        open={selectedCounter !== null}
        onClose={() => setSelectedCounter(null)}
        title={modalRows.title}
        subtitle={modalRows.subtitle}
      >
        <div className="space-y-2.5">
          {modalRows.rows.length === 0 ? (
            <p className="py-6 text-center text-sm text-[#949AA8]">
              Sin registros en este indicador.
            </p>
          ) : (
            modalRows.rows.map((row) => (
              <div
                key={row.label}
                className="flex items-center justify-between rounded-lg border border-[#2A2E37] bg-[#1D2028] px-4 py-3 text-sm"
              >
                <span className="font-medium text-[#F4F5F7]">{row.label}</span>
                <span className="font-mono text-xs font-semibold text-blue-300">{row.value}</span>
              </div>
            ))
          )}
        </div>
      </ClientModal>
    </div>
  );
}
