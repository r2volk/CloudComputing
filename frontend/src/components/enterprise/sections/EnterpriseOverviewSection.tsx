import {
  ArrowRight,
  BellRing,
  Boxes,
  CheckCircle2,
  CircleDollarSign,
  History,
  Warehouse,
} from 'lucide-react';
import {
  CategoryBarChart,
  StatusDonutChart,
} from '@/components/client/ClientCharts';
import {
  ClientCard,
  ClientKpiTile,
  QuotaMeter,
} from '@/components/client/ClientPrimitives';
import {
  EvolutionLineChart,
  MultiWarehouseComparisonChart,
} from '@/components/enterprise/EnterpriseCharts';
import { ENTERPRISE_PLAN_SPEC } from '@/data/enterpriseDashboardConfig';
import type { DashboardResumen } from '@/types';
import type { ClientPlanSpec, SaasUsagePayload } from '@/types/clientDashboard';
import type {
  EnterpriseSection,
  EnterpriseWarehouse,
} from '@/types/enterpriseDashboard';

interface EnterpriseOverviewSectionProps {
  resumen: DashboardResumen | null;
  usage: SaasUsagePayload | null;
  effectivePlan?: ClientPlanSpec;
  warehouses: EnterpriseWarehouse[];
  alertCount: number;
  isCompanyAdmin: boolean;
  onNavigateSection: (section: EnterpriseSection, route: string) => void;
}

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

export function EnterpriseOverviewSection({
  resumen,
  usage,
  effectivePlan = ENTERPRISE_PLAN_SPEC,
  warehouses,
  alertCount,
  isCompanyAdmin,
  onNavigateSection,
}: EnterpriseOverviewSectionProps) {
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
  const others = Math.max(0, resumen.inventarioTotal - available - rented - maintenance);
  const availabilityRate =
    resumen.inventarioTotal > 0
      ? Math.round((available / resumen.inventarioTotal) * 100)
      : 0;
  const activeStockLocations = resumen.inventarioPorUbicacion.filter(
    (u) => u.total > 0,
  ).length;

  const usersUsed = usage?.used?.users ?? 0;
  const productsUsed = usage?.used?.products ?? resumen.inventarioTotal;
  const warehousesUsed = usage?.used?.warehouses ?? warehouses.length;
  const maxUsers = usage?.limits?.users ?? effectivePlan.maxUsers;
  const maxProducts = usage?.limits?.products ?? effectivePlan.maxProducts;
  const maxWarehouses = usage?.limits?.warehouses ?? effectivePlan.maxWarehouses;

  const statusSlices = [
    { label: 'Disponible', count: available, color: '#10B981' },
    { label: 'En alquiler', count: rented, color: '#3B82F6' },
    { label: 'Servicio técnico', count: maintenance, color: '#E5C47A' },
    { label: 'Otros estados', count: others, color: '#64748B' },
  ].filter((s) => s.count > 0);

  const warehouseMetrics = warehouses.map((wh) => {
    const live = resumen.inventarioPorUbicacion.find((u) => u.ubicacion === wh.locationKey);
    return {
      code: wh.code,
      name: wh.name,
      region: wh.region || 'Sede',
      used: live?.total ?? wh.total ?? 0,
      available: live?.disponibles ?? wh.disponibles ?? 0,
      capacity: wh.capacity,
    };
  });

  const evolutionData = (resumen.tendenciaMensual ?? []).map((point) => ({
    month: point.month,
    movements: point.movements,
    availability_pct: point.availabilityPct,
  }));

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Executive page heading */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Dashboard ejecutivo empresarial
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            Valoración corporativa de activos, disponibilidad multi-sede, alertas operativas y actividad reciente.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => onNavigateSection('alertas', '/empresa/alertas')}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#2E333E] bg-[#1B1E26] px-4 py-2 text-sm font-medium text-[#E2E5EC] hover:border-[#3D4354]"
          >
            <BellRing className="h-4 w-4 text-amber-300" />
            Alertas ({alertCount})
          </button>
          <button
            type="button"
            onClick={() => onNavigateSection('analitica', '/empresa/analitica')}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#E5C47A] px-4 py-2 text-sm font-semibold text-[#111216] transition-colors hover:bg-[#F3DDA8]"
          >
            Analítica avanzada
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Primary 4-column executive KPI Bento */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <ClientKpiTile
          label="Valor del inventario"
          value={priceFormatter.format(resumen.valorInventario)}
          delta={`${resumen.categorias.length} cat.`}
          hint="Valorización real según precio de compra"
          icon={<CircleDollarSign className="h-4 w-4" />}
          executiveAccent
          onClick={() => onNavigateSection('analitica', '/empresa/analitica')}
        />
        <ClientKpiTile
          label="Total de activos"
          value={resumen.inventarioTotal.toLocaleString('en-US')}
          delta={`Máx ${maxProducts.toLocaleString('en-US')}`}
          hint="Catálogo multiempresa sincronizado"
          icon={<Boxes className="h-4 w-4" />}
          accent
          onClick={() => onNavigateSection('inventario', '/empresa/inventario')}
        />
        <ClientKpiTile
          label="Disponibilidad operativa"
          value={`${availabilityRate}%`}
          delta={`${available} disp.`}
          deltaTone="positive"
          hint={`${rented} en alquiler · ${maintenance} en taller`}
          icon={<CheckCircle2 className="h-4 w-4" />}
        />
        <ClientKpiTile
          label="Red de almacenes"
          value={`${activeStockLocations} / ${warehouses.length}`}
          delta={`Hasta ${maxWarehouses}`}
          hint="Sedes con stock activo en servidor"
          icon={<Warehouse className="h-4 w-4" />}
          onClick={() => onNavigateSection('almacenes', '/empresa/almacenes')}
        />
      </section>

      {/* Enterprise resource consumption */}
      <ClientCard
        title={`Capacidad corporativa del Plan ${effectivePlan.name}`}
        subtitle={`Consumo real reportado por el servidor frente a los límites de ${maxUsers} usuarios, ${maxProducts.toLocaleString('en-US')} productos y ${maxWarehouses} ${maxWarehouses === 1 ? 'almacén' : 'almacenes'}`}
        executive
        action={
          isCompanyAdmin ? (
            <button
              type="button"
              onClick={() => onNavigateSection('suscripcion', '/empresa/suscripcion')}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#E5C47A]/40 bg-[#E5C47A]/12 px-3.5 py-2 text-xs font-medium text-[#F3DDA8] hover:bg-[#E5C47A]/20"
            >
              Detalle de suscripción
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          ) : undefined
        }
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <QuotaMeter
            label="Usuarios corporativos"
            used={usersUsed}
            limit={maxUsers}
          />
          <QuotaMeter
            label="Productos en catálogo"
            used={productsUsed}
            limit={maxProducts}
          />
          <QuotaMeter
            label="Almacenes habilitados"
            used={warehousesUsed}
            limit={maxWarehouses}
          />
        </div>
      </ClientCard>

      {/* 12-col Category + Status distribution */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <ClientCard
          title="Distribución ejecutiva por categorías"
          subtitle="Stock disponible frente al inventario total por familia de activos"
          className="xl:col-span-8"
          action={
            <button
              type="button"
              onClick={() => onNavigateSection('analitica', '/empresa/analitica')}
              className="cursor-pointer text-xs font-medium text-blue-400 hover:text-blue-300"
            >
              Abrir analítica →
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
          title="Distribución de activos"
          subtitle="Composición operativa en tiempo real"
          className="xl:col-span-4"
        >
          <StatusDonutChart slices={statusSlices} total={resumen.inventarioTotal} />
        </ClientCard>
      </div>

      {/* Multi-warehouse & Illustrative evolution */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ClientCard
          title="Comparativa de red de almacenes"
          subtitle="Stock real por sede frente a capacidad referencial configurada"
          action={
            <button
              type="button"
              onClick={() => onNavigateSection('almacenes', '/empresa/almacenes')}
              className="cursor-pointer text-xs font-medium text-[#E5C47A] hover:text-[#F3DDA8]"
            >
              Ver hasta 10 sedes →
            </button>
          }
        >
          <MultiWarehouseComparisonChart items={warehouseMetrics} />
        </ClientCard>

        <ClientCard
          title="Tendencia y rendimiento operativo"
          subtitle="Evolución mensual calculada desde los movimientos registrados en la organización"
        >
          <EvolutionLineChart data={evolutionData} />
        </ClientCard>
      </div>

      {/* Live recent activity */}
      <ClientCard
        title="Actividad reciente en la organización"
        subtitle="Últimos movimientos registrados en auditoría"
        action={
          <button
            type="button"
            onClick={() => onNavigateSection('movimientos', '/empresa/movimientos')}
            className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-blue-400 hover:text-blue-300"
          >
            Ver movimientos
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        }
      >
        {resumen.movimientosRecientes.length === 0 ? (
          <p className="py-6 text-center text-sm text-[#949AA8]">
            Aún no hay movimientos registrados.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {resumen.movimientosRecientes.slice(0, 6).map((mov) => (
              <div
                key={mov.id}
                className="flex items-start justify-between gap-3 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#2E333E] bg-[#22252E] text-[#E5C47A]">
                    <History className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-[#F4F5F7]">{mov.usuario}</span>
                      <span className="rounded border border-blue-500/30 bg-blue-500/12 px-2 py-0.5 text-xs font-medium text-blue-300">
                        {mov.accion}
                      </span>
                      <span className="font-mono text-xs text-[#E5C47A]">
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
    </div>
  );
}
