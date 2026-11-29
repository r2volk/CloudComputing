import { useEffect, useState } from 'react';
import {
  ArrowLeftRight,
  Boxes,
  Download,
  FileSpreadsheet,
  Lock,
} from 'lucide-react';
import {
  CategoryBarChart,
  StatusDonutChart,
} from '@/components/client/ClientCharts';
import {
  ClientCard,
  UpgradeLockCard,
} from '@/components/client/ClientPrimitives';
import { useToast } from '@/context/ToastContext';
import { apiDownload, apiRequest } from '@/lib/api';
import { asegurarEstadosInventario } from '@/lib/inventoryStates';
import type { InventoryStateApi } from '@/lib/operationsApi';
import type {
  DashboardResumen,
  InventarioCategoria,
} from '@/types';
import type { ClientPlanSpec, DemoWarehouse } from '@/types/clientDashboard';

const DEFAULT_UBICACIONES = ['Almacén 1', 'Almacén 2', 'Almacén 3', 'Taller', 'Alquilado'];
const MODULOS = ['Inventario', 'Configuración'];

function inputDate(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(
    date.getDate(),
  ).padStart(2, '0')}`;
}

interface ClientReportsSectionProps {
  effectivePlan: ClientPlanSpec;
  resumen: DashboardResumen | null;
  warehouses?: DemoWarehouse[];
  isCompanyAdmin: boolean;
  onOpenUpgrade: () => void;
}

export function ClientReportsSection({
  effectivePlan,
  resumen,
  warehouses = [],
  isCompanyAdmin,
  onOpenUpgrade,
}: ClientReportsSectionProps) {
  const ubicacionesDisponibles =
    warehouses.length > 0
      ? [
          ...Array.from(new Set(warehouses.map((w) => w.locationKey).filter(Boolean))),
          'Taller',
          'Alquilado',
        ]
      : DEFAULT_UBICACIONES;
  const { notify } = useToast();
  const [desde, setDesde] = useState(() => {
    const today = new Date();
    return inputDate(new Date(today.getFullYear(), today.getMonth(), 1));
  });
  const [hasta, setHasta] = useState(() => {
    const today = new Date();
    return inputDate(new Date(today.getFullYear(), today.getMonth() + 1, 0));
  });
  const [categoria, setCategoria] = useState('');
  const [estadoInventario, setEstadoInventario] = useState('');
  const [ubicacion, setUbicacion] = useState('');
  const [modulo, setModulo] = useState('');
  const [busqueda, setBusqueda] = useState('');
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

  const downloadInventoryCsv = async () => {
    const params = new URLSearchParams();
    if (categoria) params.set('categoria_id', categoria);
    if (estadoInventario) params.set('estado', estadoInventario);
    if (ubicacion) params.set('ubicacion', ubicacion);
    await downloadBinary(
      'inv-csv',
      `/reportes/inventario/csv?${params}`,
      `inventario-${inputDate(new Date())}.csv`,
      'Reporte CSV de inventario',
    );
  };

  const downloadInventoryPdf = () => {
    if (!effectivePlan.capabilities.pdfReports) {
      onOpenUpgrade();
      return;
    }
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
  };

  const downloadMovementsReport = (format: 'pdf' | 'csv') => {
    if (!effectivePlan.capabilities.advancedReports) {
      onOpenUpgrade();
      return;
    }
    if (desde && hasta && desde > hasta) {
      notify('La fecha inicial no puede ser posterior a la fecha final.');
      return;
    }
    const params = new URLSearchParams();
    if (desde) params.set('desde', desde);
    if (hasta) params.set('hasta', hasta);
    if (modulo) params.set('module', modulo);
    if (busqueda.trim()) params.set('search', busqueda.trim());

    if (format === 'csv') {
      void downloadBinary(
        'mov-csv',
        `/movimientos/export?format=csv&${params}`,
        `reporte-movimientos-${hasta || 'hoy'}.csv`,
        'Reporte CSV de movimientos',
      );
      return;
    }
    void downloadBinary(
      'mov-pdf',
      `/reportes/movimientos/pdf?${params}`,
      `reporte-movimientos-${hasta || 'hoy'}.pdf`,
      'Reporte PDF de movimientos',
    );
  };

  const statusSlices = resumen
    ? [
        {
          label: 'Disponible',
          count: resumen.inventarioPorEstado.Disponible ?? 0,
          color: '#10B981',
        },
        {
          label: 'En alquiler',
          count: resumen.inventarioPorEstado.Alquiler ?? 0,
          color: '#3B82F6',
        },
        {
          label: 'Otros estados',
          count: Math.max(
            0,
            resumen.inventarioTotal -
              (resumen.inventarioPorEstado.Disponible ?? 0) -
              (resumen.inventarioPorEstado.Alquiler ?? 0),
          ),
          color: '#F59E0B',
        },
      ].filter((s) => s.count > 0)
    : [];

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Reportes y exportación
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Descarga listados filtrados en CSV o PDF corporativo y revisa la vista previa estadística.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ClientCard
          title="Reporte de inventario"
          subtitle="Listado consolidado por categoría, ubicación, estado y valorización"
          action={<Boxes className="h-5 w-5 text-blue-400" />}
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
                <span className="text-sm font-medium text-[#C4C8D4]">Ubicación</span>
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
                onClick={() => void downloadInventoryCsv()}
                disabled={loadingKey !== ''}
                className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2.5 text-sm font-medium text-[#F4F5F7] hover:border-[#3D4354] disabled:opacity-50"
              >
                <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
                {loadingKey === 'inv-csv' ? 'Exportando...' : 'Descargar CSV'}
              </button>

              <button
                type="button"
                onClick={downloadInventoryPdf}
                disabled={loadingKey !== ''}
                className={`inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold transition-colors ${
                  effectivePlan.capabilities.pdfReports
                    ? 'bg-[#F4F5F7] text-[#111216] hover:bg-white'
                    : 'border border-violet-500/35 bg-violet-500/15 text-violet-300 hover:bg-violet-500/25'
                }`}
              >
                {effectivePlan.capabilities.pdfReports ? (
                  <Download className="h-4 w-4" />
                ) : (
                  <Lock className="h-4 w-4" />
                )}
                {loadingKey === 'inv-pdf'
                  ? 'Generando PDF...'
                  : effectivePlan.capabilities.pdfReports
                    ? 'Descargar PDF'
                    : 'PDF (Plan Profesional)'}
              </button>
            </div>
          </div>
        </ClientCard>

        {effectivePlan.capabilities.advancedReports ? (
          <ClientCard
            title="Reporte de movimientos y auditoría"
            subtitle="Trazabilidad por rango de fechas, módulo y usuario (Plan Profesional)"
            action={<ArrowLeftRight className="h-5 w-5 text-violet-400" />}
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
                    <option value="">Todos los módulos</option>
                    {MODULOS.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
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
                  onClick={() => downloadMovementsReport('csv')}
                  disabled={loadingKey !== ''}
                  className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2.5 text-sm font-medium text-[#F4F5F7] hover:border-[#3D4354]"
                >
                  <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
                  {loadingKey === 'mov-csv' ? 'Generando...' : 'Descargar CSV'}
                </button>
                <button
                  type="button"
                  onClick={() => downloadMovementsReport('pdf')}
                  disabled={loadingKey !== ''}
                  className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#F4F5F7] px-4 py-2.5 text-sm font-semibold text-[#111216] hover:bg-white"
                >
                  <Download className="h-4 w-4" />
                  {loadingKey === 'mov-pdf' ? 'Generando PDF...' : 'Descargar PDF'}
                </button>
              </div>
            </div>
          </ClientCard>
        ) : (
          <UpgradeLockCard
            title="Reportes avanzados de auditoría y exportación PDF"
            description="El Plan Básico incluye exportación de inventario en formato CSV. Mejora a Plan Profesional para emitir reportes oficiales en PDF corporativo y auditorías filtradas de movimientos por rango de fechas."
            highlights={[
              'Exportación PDF de inventario y auditoría',
              'Filtros por rango de fechas y usuario',
              'Tablas con numeración y totales',
            ]}
            canManageSubscription={isCompanyAdmin}
            onUpgradeClick={onOpenUpgrade}
          />
        )}
      </div>

      {/* Live Statistics preview */}
      <ClientCard
        title="Vista previa de estadísticas"
        subtitle="Resumen visual en tiempo real previo a la exportación"
      >
        {!resumen ? (
          <p className="text-sm text-[#949AA8]">Cargando estadísticas de la empresa...</p>
        ) : (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <div className="xl:col-span-8">
              <CategoryBarChart
                items={resumen.categorias.map((c) => ({
                  category: c.categoria,
                  total: c.total,
                  available: c.disponibles,
                }))}
              />
            </div>
            <div className="xl:col-span-4">
              <StatusDonutChart slices={statusSlices} total={resumen.inventarioTotal} />
            </div>
          </div>
        )}
      </ClientCard>
    </div>
  );
}
