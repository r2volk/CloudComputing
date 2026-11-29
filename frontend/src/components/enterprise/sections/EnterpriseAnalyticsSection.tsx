import { useEffect, useState } from 'react';
import {
  CategoryBarChart,
  StatusDonutChart,
} from '@/components/client/ClientCharts';
import {
  ClientCard,
  InventoryStatusPill,
} from '@/components/client/ClientPrimitives';
import {
  EvolutionLineChart,
  MultiWarehouseComparisonChart,
  ValuationByCategoryChart,
} from '@/components/enterprise/EnterpriseCharts';
import { apiRequest } from '@/lib/api';
import type { DashboardResumen } from '@/types';
import type {
  EnterpriseAnalyticsPayload,
  EnterpriseWarehouse,
} from '@/types/enterpriseDashboard';

interface EnterpriseAnalyticsSectionProps {
  resumen?: DashboardResumen | null;
  warehouses?: EnterpriseWarehouse[];
}

const penFormatter = new Intl.NumberFormat('es-PE', {
  style: 'currency',
  currency: 'PEN',
  minimumFractionDigits: 2,
});

export function EnterpriseAnalyticsSection({
  resumen: _resumen,
  warehouses = [],
}: EnterpriseAnalyticsSectionProps) {
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [selectedWarehouse, setSelectedWarehouse] = useState('all');
  const [timeframeMonths, setTimeframeMonths] = useState<3 | 6 | 12>(6);
  const [analytics, setAnalytics] = useState<EnterpriseAnalyticsPayload | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const params = new URLSearchParams({ months: String(timeframeMonths) });
    if (selectedCategory !== 'all') params.set('category_id', selectedCategory);
    if (selectedWarehouse !== 'all') params.set('ubicacion', selectedWarehouse);
    void apiRequest<EnterpriseAnalyticsPayload>(`/empresa/analitica?${params}`)
      .then((payload) => {
        if (!cancelled) setAnalytics(payload);
      })
      .catch(() => {
        if (!cancelled) setAnalytics(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedCategory, selectedWarehouse, timeframeMonths]);

  const palette = ['#10B981', '#3B82F6', '#E5C47A', '#F43F5E', '#64748B'];
  const statusSlices = (analytics?.by_status ?? []).map((row, idx) => ({
    label: row.status,
    count: row.count,
    color: palette[idx % palette.length],
  }));

  const warehouseOptions =
    analytics?.warehouses && analytics.warehouses.length > 0
      ? analytics.warehouses
      : warehouses.map((w) => w.locationKey);

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Analítica empresarial
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Evolución histórica verificada, comparación entre sedes, valoración por categorías y rendimiento operativo sobre todo el catálogo.
        </p>
      </div>

      {/* Interactive analytics filter bar */}
      <ClientCard
        title="Filtros analíticos de activos"
        subtitle="Consultas agregadas en tiempo real sobre todo el inventario corporativo"
        executive
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <label className="block space-y-1.5">
            <span className="text-sm font-medium text-[#C4C8D4]">Categoría</span>
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
            >
              <option value="all">Todas las categorías</option>
              {(analytics?.categories ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>

          <label className="block space-y-1.5">
            <span className="text-sm font-medium text-[#C4C8D4]">Almacén</span>
            <select
              value={selectedWarehouse}
              onChange={(e) => setSelectedWarehouse(e.target.value)}
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
            >
              <option value="all">Todos los almacenes</option>
              {warehouseOptions.map((loc) => (
                <option key={loc} value={loc}>
                  {loc}
                </option>
              ))}
            </select>
          </label>

          <label className="block space-y-1.5">
            <span className="text-sm font-medium text-[#C4C8D4]">
              Ventana histórica real
            </span>
            <select
              value={timeframeMonths}
              onChange={(e) => setTimeframeMonths(Number(e.target.value) as 3 | 6 | 12)}
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
            >
              <option value={3}>Últimos 3 meses</option>
              <option value={6}>Últimos 6 meses</option>
              <option value={12}>Últimos 12 meses</option>
            </select>
          </label>
        </div>

        {analytics && (
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
              <span className="text-xs text-[#949AA8]">Activos analizados</span>
              <p className="mt-0.5 font-mono text-lg font-semibold text-[#F4F5F7]">
                {analytics.total_assets}
              </p>
            </div>
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
              <span className="text-xs text-[#949AA8]">Disponibilidad</span>
              <p className="mt-0.5 font-mono text-lg font-semibold text-emerald-300">
                {analytics.availability_pct}% ({analytics.available_assets})
              </p>
            </div>
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
              <span className="text-xs text-[#949AA8]">Alquiler / Servicio técnico</span>
              <p className="mt-0.5 font-mono text-lg font-semibold text-blue-300">
                {analytics.rented_assets} / {analytics.incident_assets}
              </p>
            </div>
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
              <span className="text-xs text-[#949AA8]">Valorización filtrada</span>
              <p className="mt-0.5 font-mono text-lg font-semibold text-[#F3DDA8]">
                {penFormatter.format(analytics.total_valuation_pen)}
              </p>
            </div>
          </div>
        )}
      </ClientCard>

      {/* Evolution & Asset valuation */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ClientCard
          title={
            analytics?.history_complete === false
              ? 'Evolución histórica (con conciliación legada)'
              : 'Evolución histórica comprobada'
          }
          subtitle={
            loading
              ? 'Consultando registros históricos...'
              : analytics?.has_history
                ? analytics?.history_complete === false
                  ? 'Movimientos mensuales y valorización con saldo legado conciliado'
                  : 'Movimientos mensuales y valorización acumulada comprobada'
                : 'Aún no existe historial suficiente registrado'
          }
        >
          {analytics?.history_notice && (
            <p className="mb-3 rounded-lg border border-amber-500/25 bg-amber-500/8 px-3 py-2 text-xs text-amber-200/90">
              {analytics.history_notice}
            </p>
          )}
          <EvolutionLineChart data={analytics?.monthly_evolution ?? []} />
        </ClientCard>

        <ClientCard
          title="Valor real de activos por categoría"
          subtitle={
            loading
              ? 'Calculando valorización...'
              : `Total en selección: ${penFormatter.format(analytics?.total_valuation_pen ?? 0)} (${analytics?.total_assets ?? 0} activos)`
          }
        >
          <ValuationByCategoryChart
            items={(analytics?.by_category ?? []).map((row) => ({
              category: row.category,
              count: row.count,
              totalValuePen: row.total_value_pen,
            }))}
          />
        </ClientCard>
      </div>

      {/* Category, Status & Warehouse breakdowns */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <ClientCard
          title="Disponibilidad por categoría"
          subtitle="Stock disponible frente al total por categoría"
          className="xl:col-span-5"
        >
          <CategoryBarChart
            items={(analytics?.by_category ?? []).map((c) => ({
              category: c.category,
              total: c.count,
              available: c.available,
            }))}
          />
        </ClientCard>

        <ClientCard
          title="Distribución por estado"
          subtitle="Composición real según filtros activos"
          className="xl:col-span-3"
        >
          <StatusDonutChart slices={statusSlices} total={analytics?.total_assets ?? 0} />
        </ClientCard>

        <ClientCard
          title="Comparación entre almacenes"
          subtitle="Ocupación real distribuida por sede"
          className="xl:col-span-4"
        >
          <MultiWarehouseComparisonChart
            items={(analytics?.by_warehouse ?? []).map((w) => ({
              code: w.code,
              name: w.name,
              region: w.region || 'Sede',
              used: w.used,
              available: w.available,
              capacity: w.capacity,
            }))}
          />
        </ClientCard>
      </div>

      {/* Top valued assets table */}
      <ClientCard
        title="Activos de mayor valor en catálogo"
        subtitle="Ordenado por precio de adquisición registrado"
      >
        <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
          <table className="w-full min-w-[700px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                <th className="px-4 py-3.5">SKU</th>
                <th className="px-4 py-3.5">Descripción</th>
                <th className="px-4 py-3.5">Categoría</th>
                <th className="px-4 py-3.5">Ubicación</th>
                <th className="px-4 py-3.5">Estado</th>
                <th className="px-4 py-3.5 text-right">Valor compra</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252932] text-sm">
              {(analytics?.top_assets ?? []).length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-sm text-[#949AA8]">
                    {loading ? 'Cargando activos...' : 'Sin activos en los filtros actuales.'}
                  </td>
                </tr>
              ) : (
                (analytics?.top_assets ?? []).map((item) => (
                  <tr key={item.id} className="transition-colors hover:bg-[#1E212A]">
                    <td className="px-4 py-3.5 font-mono text-xs text-blue-300">
                      {item.sku}
                    </td>
                    <td className="px-4 py-3.5 font-medium text-[#F4F5F7]">
                      {item.marca} · {item.descripcion || '—'}
                    </td>
                    <td className="px-4 py-3.5 text-[#C4C8D4]">{item.categoria}</td>
                    <td className="px-4 py-3.5 text-[#C4C8D4]">{item.ubicacion}</td>
                    <td className="px-4 py-3.5">
                      <InventoryStatusPill status={item.estado} />
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono text-xs font-semibold text-[#F3DDA8]">
                      {penFormatter.format(item.precio || 0)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </ClientCard>
    </div>
  );
}
