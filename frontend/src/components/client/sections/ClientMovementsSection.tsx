import { useCallback, useEffect, useState } from 'react';
import { Download, FileSpreadsheet, Lock, RefreshCw, Search } from 'lucide-react';
import { ClientCard } from '@/components/client/ClientPrimitives';
import { useToast } from '@/context/ToastContext';
import { apiDownload, apiRequest } from '@/lib/api';
import type { PaginatedApi } from '@/lib/operationsApi';
import type { MovimientoAuditoria, MovimientoModulo } from '@/types';
import type { ClientPlanSpec } from '@/types/clientDashboard';

type ModuloFiltro = 'Todos' | MovimientoModulo;
const MODULOS: ModuloFiltro[] = ['Todos', 'Inventario', 'Configuración'];
const formatter = new Intl.DateTimeFormat('es-PE', {
  dateStyle: 'medium',
  timeStyle: 'short',
});

interface ClientMovementsSectionProps {
  effectivePlan: ClientPlanSpec;
  onOpenUpgrade: () => void;
}

export function ClientMovementsSection({
  effectivePlan,
  onOpenUpgrade,
}: ClientMovementsSectionProps) {
  const { notify } = useToast();
  const [items, setItems] = useState<MovimientoAuditoria[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState('');
  const [moduleFilter, setModuleFilter] = useState<ModuloFiltro>('Todos');
  const [fecha, setFecha] = useState('');
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState('');

  const buildQuery = useCallback(
    (includePage = true) => {
      const params = new URLSearchParams();
      if (moduleFilter !== 'Todos') params.set('module', moduleFilter);
      if (fecha) {
        params.set('desde', fecha);
        params.set('hasta', fecha);
      }
      if (search.trim()) params.set('search', search.trim());
      if (includePage) {
        params.set('page', String(page));
        params.set('page_size', '50');
      }
      return params.toString();
    },
    [moduleFilter, fecha, search, page],
  );

  const load = useCallback(async () => {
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
  }, [buildQuery, notify]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 250);
    return () => window.clearTimeout(timer);
  }, [load]);

  useEffect(() => {
    setPage(1);
  }, [moduleFilter, fecha, search]);

  const download = async (format: 'csv' | 'pdf') => {
    if (format === 'pdf' && !effectivePlan.capabilities.pdfReports) {
      onOpenUpgrade();
      return;
    }
    setDownloading(format);
    try {
      await apiDownload(
        `/movimientos/export?format=${format}&${buildQuery(false)}`,
        `movimientos.${format}`,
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
      {/* Page header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Historial de movimientos
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            {total.toLocaleString('en-US')} registros sincronizados con usuario, acción, IP y dispositivo.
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
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold transition-colors ${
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
            {downloading === 'pdf'
              ? 'Generando...'
              : effectivePlan.capabilities.pdfReports
                ? 'Exportar PDF'
                : 'PDF (Plan Profesional)'}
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
        {/* Filter bar */}
        <div className="mb-5 grid grid-cols-1 gap-3 md:grid-cols-[1fr_200px_200px]">
          <div className="relative">
            <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8B92A2]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar usuario, acción, SKU o descripción..."
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] pl-10 pr-4 text-sm text-[#F4F5F7] placeholder-[#7A8191] focus:border-blue-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filtrar por módulo"
            value={moduleFilter}
            onChange={(e) => setModuleFilter(e.target.value as ModuloFiltro)}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
          >
            {MODULOS.map((m) => (
              <option key={m} value={m}>
                {m === 'Todos' ? 'Todos los módulos' : m}
              </option>
            ))}
          </select>

          <input
            type="date"
            aria-label="Filtrar por fecha"
            value={fecha}
            onChange={(e) => setFecha(e.target.value)}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
          />
        </div>

        {/* DataTable */}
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
              {items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-sm text-[#949AA8]">
                    {loading
                      ? 'Cargando movimientos...'
                      : 'No se encontraron movimientos con los filtros seleccionados.'}
                  </td>
                </tr>
              ) : (
                items.map((item) => (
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
                    <td className="px-4 py-3.5 text-[#E2E5EC]">{item.accion}</td>
                    <td className="px-4 py-3.5 font-mono text-xs text-violet-300">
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
            {total} movimientos · página {page} de {Math.max(1, pages)}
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
