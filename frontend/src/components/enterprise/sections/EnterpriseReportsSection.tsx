import { useEffect, useState } from 'react';
import {
  ArrowLeftRight,
  Boxes,
  Crown,
  Download,
  FileSpreadsheet,
} from 'lucide-react';
import { ClientCard } from '@/components/client/ClientPrimitives';
import { useToast } from '@/context/ToastContext';
import { ENTERPRISE_LOCATION_KEYS } from '@/data/enterpriseDashboardConfig';
import { apiDownload, apiRequest } from '@/lib/api';
import { asegurarEstadosInventario } from '@/lib/inventoryStates';
import type { InventoryStateApi } from '@/lib/operationsApi';
import type {
  DashboardResumen,
  InventarioCategoria,
} from '@/types';
import type { SaasUsagePayload } from '@/types/clientDashboard';
import type {
  EnterprisePeriodComparison,
  EnterpriseWarehouse,
} from '@/types/enterpriseDashboard';

function inputDate(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(
    date.getDate(),
  ).padStart(2, '0')}`;
}

const penFormatter = new Intl.NumberFormat('es-PE', {
  style: 'currency',
  currency: 'PEN',
  minimumFractionDigits: 2,
});

interface EnterpriseReportsSectionProps {
  resumen: DashboardResumen | null;
  usage: SaasUsagePayload | null;
  warehouses?: EnterpriseWarehouse[];
}

export function EnterpriseReportsSection({
  resumen: _resumen,
  usage: _usage,
  warehouses = [],
}: EnterpriseReportsSectionProps) {
  const { notify } = useToast();
  const [desde, setDesde] = useState(() => {
    const t = new Date();
    return inputDate(new Date(t.getFullYear(), t.getMonth(), 1));
  });
  const [hasta, setHasta] = useState(() => {
    const t = new Date();
    return inputDate(new Date(t.getFullYear(), t.getMonth() + 1, 0));
  });
  const [categoria, setCategoria] = useState('');
  const [estadoInventario, setEstadoInventario] = useState('');
  const [ubicacion, setUbicacion] = useState('');
  const [modulo, setModulo] = useState('');
  const [busqueda, setBusqueda] = useState('');
  const [periodView, setPeriodView] = useState<'30d' | '90d' | '180d'>('30d');
  const [comparison, setComparison] = useState<EnterprisePeriodComparison | null>(null);
  const [loadingComp, setLoadingComp] = useState(true);

  const [categorias, setCategorias] = useState<InventarioCategoria[]>([]);
  const [estadosInventario, setEstadosInventario] = useState<string[]>([]);
  const [loadingKey, setLoadingKey] = useState('');

  useEffect(() => {
    void Promise.all([
      apiRequest<InventarioCategoria[]>('/inventario/categorias'),
      apiRequest<InventoryStateApi[]>('/inventario/estados'),
    ])
      .then(([catRows, stateRows]) => {
        setCategorias(catRows);
        setEstadosInventario(
          asegurarEstadosInventario(stateRows.map((s) => s.nombre)).filter(
            (s) => s !== 'Taller',
          ),
        );
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    setLoadingComp(true);
    void apiRequest<EnterprisePeriodComparison>(`/empresa/reportes/comparativa?period=${periodView}`)
      .then(setComparison)
      .catch(() => setComparison(null))
      .finally(() => setLoadingComp(false));
  }, [periodView]);

  const ubicacionesDisponibles =
    warehouses.length > 0
      ? [
          ...Array.from(new Set(warehouses.map((w) => w.locationKey).filter(Boolean))),
          'Taller',
          'Alquilado',
        ]
      : [...ENTERPRISE_LOCATION_KEYS, 'Taller', 'Alquilado'];

  const downloadBinary = async (
    key: string,
    path: string,
    filename: string,
    label: string,
  ) => {
    setLoadingKey(key);
    try {
      await apiDownload(path, filename);
      notify(`${label} descargado correctamente.`);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo generar el reporte.');
    } finally {
      setLoadingKey('');
    }
  };

  const downloadInventoryCsv = () => {
    const params = new URLSearchParams();
    if (categoria) params.set('categoria_id', categoria);
    if (estadoInventario) params.set('estado', estadoInventario);
    if (ubicacion) params.set('ubicacion', ubicacion);
    void downloadBinary(
      'inv-csv',
      `/reportes/inventario/csv?${params}`,
      `inventario-empresarial-${inputDate(new Date())}.csv`,
      'Reporte CSV de inventario',
    );
  };

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Page heading */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Reportes ejecutivos y operativos
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            Exportaciones oficiales PDF/CSV, reporte ejecutivo consolidado y comparativas reales entre períodos.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={loadingKey !== ''}
            onClick={() =>
              void downloadBinary(
                'exec-csv',
                '/empresa/reportes/ejecutivo/csv',
                `resumen-ejecutivo-${inputDate(new Date())}.csv`,
                'Resumen ejecutivo CSV',
              )
            }
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#E5C47A]/40 bg-[#E5C47A]/12 px-4 py-2 text-sm font-medium text-[#F3DDA8] transition-colors hover:bg-[#E5C47A]/20 disabled:opacity-50"
          >
            <FileSpreadsheet className="h-4 w-4" />
            {loadingKey === 'exec-csv' ? 'Exportando...' : 'Resumen ejecutivo (CSV)'}
          </button>

          <button
            type="button"
            disabled={loadingKey !== ''}
            onClick={() =>
              void downloadBinary(
                'exec-pdf',
                '/empresa/reportes/ejecutivo/pdf',
                `reporte-ejecutivo-${inputDate(new Date())}.pdf`,
                'Reporte ejecutivo PDF',
              )
            }
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#E5C47A] px-4 py-2 text-sm font-semibold text-[#111216] transition-colors hover:bg-[#F3DDA8] disabled:opacity-50"
          >
            <Crown className="h-4 w-4" />
            {loadingKey === 'exec-pdf' ? 'Generando PDF...' : 'Reporte ejecutivo (PDF)'}
          </button>
        </div>
      </div>

      {/* Operational PDF & CSV reports */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ClientCard
          title="Reporte corporativo de inventario"
          subtitle="Descarga en PDF y CSV filtrada por categoría, estado y sede"
          executive
          action={<Boxes className="h-5 w-5 text-[#E5C47A]" />}
        >
          <div className="space-y-4">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Categoría</span>
              <select
                value={categoria}
                onChange={(e) => setCategoria(e.target.value)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              >
                <option value="">Todas las categorías</option>
                {categorias.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Estado</span>
                <select
                  value={estadoInventario}
                  onChange={(e) => setEstadoInventario(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                >
                  <option value="">Todos</option>
                  {estadosInventario.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Almacén / Ubicación</span>
                <select
                  value={ubicacion}
                  onChange={(e) => setUbicacion(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                >
                  <option value="">Todas</option>
                  {ubicacionesDisponibles.map((loc) => (
                    <option key={loc} value={loc}>
                      {loc}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 pt-2 sm:grid-cols-2">
              <button
                type="button"
                onClick={downloadInventoryCsv}
                disabled={loadingKey !== ''}
                className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2.5 text-sm font-medium text-[#F4F5F7] hover:border-[#3D4354]"
              >
                <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
                {loadingKey === 'inv-csv' ? 'Exportando...' : 'Descargar CSV'}
              </button>
              <button
                type="button"
                onClick={() => {
                  const params = new URLSearchParams();
                  if (categoria) params.set('categoria_id', categoria);
                  if (estadoInventario) params.set('estado', estadoInventario);
                  if (ubicacion) params.set('ubicacion', ubicacion);
                  void downloadBinary(
                    'inv-pdf',
                    `/reportes/inventario/pdf?${params}`,
                    `reporte-inventario-${inputDate(new Date())}.pdf`,
                    'Reporte PDF de inventario',
                  );
                }}
                disabled={loadingKey !== ''}
                className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#F4F5F7] px-4 py-2.5 text-sm font-semibold text-[#111216] hover:bg-white"
              >
                <Download className="h-4 w-4" />
                {loadingKey === 'inv-pdf' ? 'Generando PDF...' : 'Descargar PDF'}
              </button>
            </div>
          </div>
        </ClientCard>

        <ClientCard
          title="Reporte de auditoría y movimientos"
          subtitle="Exportación oficial PDF y CSV filtrada por rango de fechas, módulo y búsqueda"
          action={<ArrowLeftRight className="h-5 w-5 text-blue-400" />}
        >
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Desde</span>
                <input
                  type="date"
                  value={desde}
                  onChange={(e) => setDesde(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Hasta</span>
                <input
                  type="date"
                  value={hasta}
                  onChange={(e) => setHasta(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Módulo</span>
                <select
                  value={modulo}
                  onChange={(e) => setModulo(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                >
                  <option value="">Todos</option>
                  <option value="Inventario">Inventario</option>
                  <option value="Configuración">Configuración</option>
                </select>
              </label>
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Búsqueda</span>
                <input
                  type="text"
                  value={busqueda}
                  onChange={(e) => setBusqueda(e.target.value)}
                  placeholder="Usuario o SKU..."
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 pt-2 sm:grid-cols-2">
              <button
                type="button"
                onClick={() => {
                  const params = new URLSearchParams();
                  if (desde) params.set('desde', desde);
                  if (hasta) params.set('hasta', hasta);
                  if (modulo) params.set('module', modulo);
                  if (busqueda.trim()) params.set('search', busqueda.trim());
                  void downloadBinary(
                    'mov-csv',
                    `/movimientos/export?format=csv&${params}`,
                    `reporte-movimientos-${hasta || 'hoy'}.csv`,
                    'Reporte CSV de movimientos',
                  );
                }}
                disabled={loadingKey !== ''}
                className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2.5 text-sm font-medium text-[#F4F5F7] hover:border-[#3D4354]"
              >
                <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
                {loadingKey === 'mov-csv' ? 'Generando...' : 'Descargar CSV'}
              </button>
              <button
                type="button"
                onClick={() => {
                  const params = new URLSearchParams();
                  if (desde) params.set('desde', desde);
                  if (hasta) params.set('hasta', hasta);
                  if (modulo) params.set('module', modulo);
                  if (busqueda.trim()) params.set('search', busqueda.trim());
                  void downloadBinary(
                    'mov-pdf',
                    `/reportes/movimientos/pdf?${params}`,
                    `reporte-movimientos-${hasta || 'hoy'}.pdf`,
                    'Reporte PDF de movimientos',
                  );
                }}
                disabled={loadingKey !== ''}
                className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#F4F5F7] px-4 py-2.5 text-sm font-semibold text-[#111216] hover:bg-white"
              >
                <Download className="h-4 w-4" />
                {loadingKey === 'mov-pdf' ? 'Generando PDF...' : 'Descargar PDF'}
              </button>
            </div>
          </div>
        </ClientCard>
      </div>

      {/* Real period comparison from backend */}
      <ClientCard
        title="Comparativa ejecutiva por períodos"
        subtitle="Cálculo real entre la ventana actual y el período inmediatamente anterior"
        action={
          <div className="inline-flex items-center gap-1 rounded-lg border border-[#2A2E37] bg-[#14161B] p-1 text-xs font-medium">
            {(
              [
                { id: '30d', label: '30 días' },
                { id: '90d', label: 'Trimestre' },
                { id: '180d', label: 'Semestre' },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setPeriodView(opt.id)}
                className={`cursor-pointer rounded-md px-3 py-1 transition-colors ${
                  periodView === opt.id
                    ? 'bg-[#262A35] text-white'
                    : 'text-[#949AA8] hover:text-white'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        }
      >
        {loadingComp ? (
          <p className="py-6 text-center text-sm text-[#949AA8]">Calculando comparativa real...</p>
        ) : !comparison ? (
          <p className="py-6 text-center text-sm text-[#949AA8]">
            No se pudo obtener la comparativa de períodos.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Movimientos últimos {comparison.days} días</p>
              <p className="mt-1 text-2xl font-bold text-[#F4F5F7]">
                {comparison.movements_current}
              </p>
              <p className="mt-1 text-xs text-[#949AA8]">
                Período previo: <strong className="text-[#D5DAE4]">{comparison.movements_previous}</strong>
              </p>
            </div>
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Variación de actividad</p>
              <p className="mt-1 text-2xl font-bold text-[#F3DDA8]">
                {comparison.movements_delta_pct !== null
                  ? `${comparison.movements_delta_pct >= 0 ? '+' : ''}${comparison.movements_delta_pct}%`
                  : 'Sin base previa'}
              </p>
              <p className="mt-1 text-xs text-[#949AA8]">
                {comparison.has_previous_data
                  ? 'Comparado frente a los días anteriores equivalentes'
                  : 'Se requiere actividad en el período previo para calcular porcentaje'}
              </p>
            </div>
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Altas e inversión en el período</p>
              <p className="mt-1 text-xl font-bold text-emerald-300">
                {comparison.assets_added_current} activos ·{' '}
                {penFormatter.format(comparison.value_added_current)}
              </p>
              <p className="mt-1 text-xs text-[#949AA8]">
                Previo: {comparison.assets_added_previous} activos (
                {penFormatter.format(comparison.value_added_previous)})
              </p>
            </div>
          </div>
        )}
      </ClientCard>
    </div>
  );
}
