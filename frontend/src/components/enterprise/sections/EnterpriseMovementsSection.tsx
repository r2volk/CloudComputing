import { useCallback, useEffect, useMemo, useState } from 'react';
import { Download, FileSpreadsheet, RefreshCw, Search } from 'lucide-react';
import { ClientCard } from '@/components/client/ClientPrimitives';
import { useToast } from '@/context/ToastContext';
import { apiDownload, apiRequest } from '@/lib/api';
import type { PaginatedApi } from '@/lib/operationsApi';
import type {
  MovimientoAccion,
  MovimientoAuditoria,
  MovimientoModulo,
} from '@/types';

type ModuloFiltro = 'Todos' | MovimientoModulo;
type AccionFiltro = 'Todas' | MovimientoAccion;

const MODULOS: ModuloFiltro[] = ['Todos', 'Inventario', 'Configuración'];
const ACCIONES: AccionFiltro[] = [
  'Todas',
  'Creó',
  'Editó',
  'Eliminó',
  'Agregó',
  'Modificó',
  'Guardó',
];
const formatter = new Intl.DateTimeFormat('es-PE', {
  dateStyle: 'medium',
  timeStyle: 'short',
});

export function EnterpriseMovementsSection() {
  const { notify } = useToast();
  const [items, setItems] = useState<MovimientoAuditoria[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState('');
  const [moduleFilter, setModuleFilter] = useState<ModuloFiltro>('Todos');
  const [actionFilter, setActionFilter] = useState<AccionFiltro>('Todas');
  const [desde, setDesde] = useState('');
  const [hasta, setHasta] = useState('');
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState('');

  const buildQuery = useCallback(
    (includePage = true) => {
      const params = new URLSearchParams();
      if (moduleFilter !== 'Todos') params.set('module', moduleFilter);
      if (actionFilter !== 'Todas') params.set('action', actionFilter);
      if (desde) params.set('desde', desde);
      if (hasta) params.set('hasta', hasta);
      if (search.trim()) params.set('search', search.trim());
      if (includePage) {
        params.set('page', String(page));
        params.set('page_size', '50');
      }
      return params.toString();
    },
    [moduleFilter, actionFilter, desde, hasta, search, page],
  );

  const load = useCallback(async () => {
    if (desde && hasta && desde > hasta) {
      notify('La fecha inicial no puede ser posterior a la fecha final.');
      return;
    }
    setLoading(true);
    try {
      const response = await apiRequest<PaginatedApi<MovimientoAuditoria>>(
        `/movimientos?${buildQuery(true)}`,
      );
      setItems(response.items);
      setTotal(response.total);
      setPages(response.pages);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo cargar el historial.');
    } finally {
      setLoading(false);
    }
  }, [buildQuery, desde, hasta, notify]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 250);
    return () => window.clearTimeout(timer);
  }, [load]);

  useEffect(() => {
    setPage(1);
  }, [moduleFilter, actionFilter, desde, hasta, search]);

  const filteredItems = useMemo(() => {
    if (actionFilter === 'Todas') return items;
    return items.filter((item) => item.accion === actionFilter);
  }, [items, actionFilter]);

  const download = async (format: 'csv' | 'pdf') => {
    setDownloading(format);
    try {
      await apiDownload(
        `/movimientos/export?format=${format}&${buildQuery(false)}`,
        `movimientos-empresarial.${format}`,
      );
      notify(`Historial descargado en ${format.toUpperCase()}.`);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo descargar el historial.');
    } finally {
      setDownloading('');
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Page heading */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Historial detallado de movimientos
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            {total.toLocaleString('en-US')} registros reales en auditoría con rango de fechas, módulo y acción.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => void download('csv')}
            disabled={downloading !== ''}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#1B1E26] px-3.5 py-2 text-sm font-medium text-[#E2E5EC] hover:border-[#3D4354] hover:text-white disabled:opacity-50"
          >
            <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
            {downloading === 'csv' ? 'Generando...' : 'Exportar CSV'}
          </button>
          <button
            type="button"
            onClick={() => void download('pdf')}
            disabled={downloading !== ''}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-4 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:opacity-50"
          >
            <Download className="h-4 w-4" />
            {downloading === 'pdf' ? 'Generando...' : 'Exportar PDF'}
          </button>
          <button
            type="button"
            onClick={() => void load()}
            aria-label="Actualizar historial"
            className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-[#2E333E] bg-[#1B1E26] text-[#C4C8D4] hover:border-[#3D4354] hover:text-white"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      <ClientCard>
        {/* Advanced filters */}
        <div className="mb-5 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5">
          <div className="relative xl:col-span-2">
            <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8B92A2]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar usuario, SKU, detalle o elemento..."
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] pl-10 pr-4 text-sm text-[#F4F5F7] placeholder-[#7A8191] focus:border-blue-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filtrar por módulo"
            value={moduleFilter}
            onChange={(e) => setModuleFilter(e.target.value as ModuloFiltro)}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3 text-sm text-[#F4F5F7]"
          >
            {MODULOS.map((m) => (
              <option key={m} value={m}>
                {m === 'Todos' ? 'Todos los módulos' : m}
              </option>
            ))}
          </select>

          <select
            aria-label="Filtrar por acción"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value as AccionFiltro)}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3 text-sm text-[#F4F5F7]"
          >
            {ACCIONES.map((a) => (
              <option key={a} value={a}>
                {a === 'Todas' ? 'Todas las acciones' : a}
              </option>
            ))}
          </select>

          <div className="grid grid-cols-2 gap-2">
            <input
              type="date"
              aria-label="Desde"
              value={desde}
              onChange={(e) => setDesde(e.target.value)}
              className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-2.5 text-xs text-[#F4F5F7]"
            />
            <input
              type="date"
              aria-label="Hasta"
              value={hasta}
              onChange={(e) => setHasta(e.target.value)}
              className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-2.5 text-xs text-[#F4F5F7]"
            />
          </div>
        </div>

        <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
          <table className="w-full min-w-[900px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                <th className="px-4 py-3.5">Fecha</th>
                <th className="px-4 py-3.5">Usuario</th>
                <th className="px-4 py-3.5">Módulo</th>
                <th className="px-4 py-3.5">Acción</th>
                <th className="px-4 py-3.5">Elemento</th>
                <th className="px-4 py-3.5">Descripción</th>
                <th className="px-4 py-3.5">IP / Dispositivo</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252932] text-sm">
              {filteredItems.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-sm text-[#949AA8]">
                    {loading
                      ? 'Cargando movimientos...'
                      : 'No se encontraron movimientos con los filtros aplicados.'}
                  </td>
                </tr>
              ) : (
                filteredItems.map((item) => (
                  <tr key={item.id} className="transition-colors hover:bg-[#1E212A]">
                    <td className="whitespace-nowrap px-4 py-3.5 text-xs text-[#C4C8D4]">
                      {formatter.format(new Date(item.fecha))}
                    </td>
                    <td className="px-4 py-3.5 font-medium text-[#F4F5F7]">{item.usuario}</td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex rounded-md border px-2.5 py-0.5 text-xs font-medium ${
                          item.modulo === 'Configuración'
                            ? 'border-[#323744] bg-[#22252E] text-[#D5DAE4]'
                            : 'border-blue-500/30 bg-blue-500/12 text-blue-300'
                        }`}
                      >
                        {item.modulo}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 font-medium text-[#F3DDA8]">{item.accion}</td>
                    <td className="px-4 py-3.5 font-mono text-xs text-blue-300">
                      {item.elemento}
                    </td>
                    <td className="min-w-[260px] px-4 py-3.5 text-xs text-[#C4C8D4]">
                      {item.detalle}
                    </td>
                    <td className="max-w-[180px] px-4 py-3.5 text-xs text-[#949AA8]">
                      <span className="block font-mono">{item.ip || '—'}</span>
                      <span className="block truncate" title={item.dispositivo}>
                        {item.dispositivo || '—'}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <footer className="mt-4 flex flex-col justify-between gap-3 text-sm text-[#949AA8] sm:flex-row sm:items-center">
          <span>
            {total} movimientos totales · página {page} de {Math.max(1, pages)}
          </span>
          <div className="inline-flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-3.5 py-1.5 text-xs font-medium text-[#F4F5F7] disabled:opacity-40"
            >
              Anterior
            </button>
            <button
              type="button"
              disabled={page >= pages}
              onClick={() => setPage((p) => p + 1)}
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-3.5 py-1.5 text-xs font-medium text-[#F4F5F7] disabled:opacity-40"
            >
              Siguiente
            </button>
          </div>
        </footer>
      </ClientCard>
    </div>
  );
}
