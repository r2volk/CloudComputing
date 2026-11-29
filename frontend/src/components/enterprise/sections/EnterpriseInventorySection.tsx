import { useState, type ChangeEvent } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileUp,
} from 'lucide-react';
import { ClientCard, ClientModal } from '@/components/client/ClientPrimitives';
import { ClientInventorySection } from '@/components/client/sections/ClientInventorySection';
import { useToast } from '@/context/ToastContext';
import { ENTERPRISE_PLAN_SPEC } from '@/data/enterpriseDashboardConfig';
import { apiDownload, apiRequest } from '@/lib/api';
import type { UbicacionFiltro } from '@/pages/InventarioPage';
import type {
  InventarioCategoria,
  InventarioCategoriaId,
  InventarioRegistro,
} from '@/types';
import type {
  BulkCsvValidationResult,
  EnterpriseWarehouse,
} from '@/types/enterpriseDashboard';
import type { ClientPlanSpec } from '@/types/clientDashboard';

interface EnterpriseInventorySectionProps {
  effectivePlan?: ClientPlanSpec;
  canEditInventory: boolean;
  warehouses?: EnterpriseWarehouse[];
  onBulkImported?: () => void;
  estadoActivo: string;
  onEstadoChange: (estado: string) => void;
  registrosInventario: InventarioRegistro[];
  categoriaActiva: InventarioCategoriaId | 'all';
  ubicacionActiva: UbicacionFiltro;
  pagina: number;
  paginas: number;
  totalRegistros: number;
  onCategoriaChange: (categoriaId: InventarioCategoriaId | 'all') => void;
  onUbicacionChange: (ubicacion: UbicacionFiltro) => void;
  onPaginaChange: (pagina: number) => void;
  onRefresh: () => void;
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

export function EnterpriseInventorySection(props: EnterpriseInventorySectionProps) {
  const { notify } = useToast();
  const effectivePlan = props.effectivePlan ?? ENTERPRISE_PLAN_SPEC;
  const [bulkBusy, setBulkBusy] = useState('');
  const [importOpen, setImportOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [validating, setValidating] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [validation, setValidation] = useState<BulkCsvValidationResult | null>(null);
  const [importError, setImportError] = useState('');

  const handleBulkExportCsv = async () => {
    setBulkBusy('csv');
    try {
      await apiDownload(
        '/reportes/inventario/csv',
        `inventario-empresarial-${new Date().toISOString().slice(0, 10)}.csv`,
      );
      notify('Exportación masiva CSV descargada desde el servidor.');
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo exportar el CSV masivo.');
    } finally {
      setBulkBusy('');
    }
  };

  const handleBulkExportPdf = async () => {
    setBulkBusy('pdf');
    try {
      await apiDownload(
        '/reportes/inventario/pdf',
        `inventario-empresarial-${new Date().toISOString().slice(0, 10)}.pdf`,
      );
      notify('Reporte masivo PDF descargado.');
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo descargar el PDF.');
    } finally {
      setBulkBusy('');
    }
  };

  const downloadSampleTemplate = async () => {
    try {
      await apiDownload(
        '/inventario/importacion/plantilla',
        'plantilla-importacion-empresarial.csv',
      );
      notify('Plantilla CSV oficial descargada.');
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo descargar la plantilla.');
    }
  };

  const handleCsvFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    setImportError('');
    setValidation(null);
    setSelectedFile(null);
    if (!file) return;
    setSelectedFile(file);
    setValidating(true);
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await apiRequest<BulkCsvValidationResult>('/inventario/importacion/validar', {
        method: 'POST',
        body: form,
      });
      setValidation(res);
    } catch (error) {
      setImportError(
        error instanceof Error ? error.message : 'No se pudo validar el archivo CSV.',
      );
    } finally {
      setValidating(false);
    }
  };

  const handleConfirmImport = async () => {
    if (!selectedFile || !validation?.can_commit) return;
    setCommitting(true);
    setImportError('');
    try {
      const form = new FormData();
      form.append('file', selectedFile);
      const res = await apiRequest<{ imported: number; total_rows: number }>(
        '/inventario/importacion/confirmar',
        { method: 'POST', body: form },
      );
      notify(`Importación masiva completada: ${res.imported} productos agregados al catálogo.`);
      setImportOpen(false);
      setSelectedFile(null);
      setValidation(null);
      props.onRefresh();
      props.onBulkImported?.();
    } catch (error) {
      setImportError(
        error instanceof Error ? error.message : 'La importación fue rechazada por el servidor.',
      );
    } finally {
      setCommitting(false);
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Enterprise bulk import/export toolbar */}
      <ClientCard
        title="Operaciones masivas empresariales"
        subtitle="Importación masiva atómica con validación en servidor y exportación corporativa CSV/PDF"
        executive
        action={
          <div className="flex flex-wrap items-center gap-2.5">
            {props.canEditInventory && (
              <button
                type="button"
                onClick={() => {
                  setImportError('');
                  setImportOpen(true);
                }}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#E5C47A]/40 bg-[#E5C47A]/12 px-3.5 py-2 text-xs font-medium text-[#F3DDA8] hover:bg-[#E5C47A]/20 sm:text-sm"
              >
                <FileUp className="h-4 w-4" />
                Importación masiva CSV
              </button>
            )}

            <button
              type="button"
              onClick={() => void handleBulkExportCsv()}
              disabled={bulkBusy !== ''}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#20232B] px-3.5 py-2 text-xs font-medium text-[#F4F5F7] hover:border-[#3D4354] disabled:opacity-50 sm:text-sm"
            >
              <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
              {bulkBusy === 'csv' ? 'Exportando...' : 'Exportación masiva CSV'}
            </button>

            <button
              type="button"
              onClick={() => void handleBulkExportPdf()}
              disabled={bulkBusy !== ''}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-4 py-2 text-xs font-semibold text-[#111216] hover:bg-white disabled:opacity-50 sm:text-sm"
            >
              <Download className="h-4 w-4" />
              {bulkBusy === 'pdf' ? 'Generando PDF...' : 'Exportar PDF completo'}
            </button>
          </div>
        }
      >
        <p className="text-sm text-[#949AA8]">
          Exclusivo del Plan {effectivePlan.name}: valida duplicados, categorías, estados, ubicaciones registradas y cuota de hasta {effectivePlan.maxProducts.toLocaleString('en-US')} productos antes de guardar de forma atómica.
        </p>
      </ClientCard>

      {/* Reuses shared inventory CRUD cleanly with server-synced product limit */}
      <ClientInventorySection
        effectivePlan={effectivePlan}
        canEditInventory={props.canEditInventory}
        warehouses={props.warehouses}
        estadoActivo={props.estadoActivo}
        onEstadoChange={props.onEstadoChange}
        registrosInventario={props.registrosInventario}
        categoriaActiva={props.categoriaActiva}
        ubicacionActiva={props.ubicacionActiva}
        pagina={props.pagina}
        paginas={props.paginas}
        totalRegistros={props.totalRegistros}
        onCategoriaChange={props.onCategoriaChange}
        onUbicacionChange={props.onUbicacionChange}
        onPaginaChange={props.onPaginaChange}
        onRefresh={props.onRefresh}
        estadosInventario={props.estadosInventario}
        categoriasPersonalizadas={props.categoriasPersonalizadas}
        onAgregarCategoria={props.onAgregarCategoria}
        onEliminarCategoria={props.onEliminarCategoria}
        onAgregarEstado={props.onAgregarEstado}
        onRenombrarEstado={props.onRenombrarEstado}
        onEliminarEstado={props.onEliminarEstado}
        onAgregarRegistro={props.onAgregarRegistro}
        onActualizarRegistro={props.onActualizarRegistro}
        onEliminarRegistro={props.onEliminarRegistro}
      />

      {/* Real atomic bulk CSV import modal */}
      <ClientModal
        open={importOpen}
        onClose={() => !committing && setImportOpen(false)}
        title="Importación masiva de inventario (CSV)"
        subtitle="Validación previa en servidor, detección de duplicados, control de cuotas e inserción atómica."
        maxWidthClass="max-w-3xl"
      >
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-dashed border-[#323744] bg-[#14161B] p-4">
            <div>
              <p className="text-sm font-medium text-[#F4F5F7]">
                {selectedFile ? `Archivo seleccionado: ${selectedFile.name}` : 'Selecciona un archivo .csv'}
              </p>
              <p className="mt-0.5 text-xs text-[#949AA8]">
                Columnas obligatorias: sku, categoria · Opcionales: qr, marca, descripcion, numero_serial, ubicacion, estado, precio, proveedor, fecha_compra, factura, observaciones
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void downloadSampleTemplate()}
                className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-3.5 py-2 text-xs font-medium text-[#E2E5EC] hover:text-white"
              >
                Descargar plantilla
              </button>
              <label className="cursor-pointer rounded-lg bg-[#F4F5F7] px-4 py-2 text-xs font-semibold text-[#111216] hover:bg-white">
                {validating ? 'Validando...' : 'Cargar y validar CSV'}
                <input
                  type="file"
                  accept=".csv,text/csv"
                  disabled={validating || committing}
                  className="hidden"
                  onChange={(e) => void handleCsvFileChange(e)}
                />
              </label>
            </div>
          </div>

          {importError && (
            <p className="rounded-lg border border-rose-500/35 bg-rose-500/12 px-3.5 py-2.5 text-sm text-rose-200">
              {importError}
            </p>
          )}

          {validation && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
                  <span className="text-xs text-[#949AA8]">Filas válidas</span>
                  <p className="mt-0.5 font-mono text-lg font-bold text-emerald-300">
                    {validation.valid_count} / {validation.total_rows}
                  </p>
                </div>
                <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
                  <span className="text-xs text-[#949AA8]">Errores</span>
                  <p className="mt-0.5 font-mono text-lg font-bold text-rose-300">
                    {validation.error_count}
                  </p>
                </div>
                <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
                  <span className="text-xs text-[#949AA8]">Duplicados</span>
                  <p className="mt-0.5 font-mono text-lg font-bold text-amber-300">
                    {validation.duplicate_count}
                  </p>
                </div>
                <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3">
                  <span className="text-xs text-[#949AA8]">Cuota proyectada</span>
                  <p className="mt-0.5 font-mono text-sm font-bold text-[#F4F5F7]">
                    {validation.quota.projected} / {validation.quota.limit}
                  </p>
                </div>
              </div>

              {validation.errors.length > 0 && (
                <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-lg border border-rose-500/35 bg-rose-500/10 p-3 text-xs text-rose-200">
                  <p className="flex items-center gap-1.5 font-semibold text-rose-100">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Detalle de incidencias (corrígelas antes de importar; no se guardará una carga incompleta):
                  </p>
                  {validation.errors.map((err, idx) => (
                    <p key={`${err.row}-${idx}`}>
                      {err.row > 0 ? `Fila ${err.row} (${err.sku}): ` : ''}
                      {err.error}
                    </p>
                  ))}
                </div>
              )}

              {validation.preview.length > 0 && (
                <div className="max-h-52 overflow-x-auto rounded-lg border border-[#2A2E37]">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#2A2E37] bg-[#20232B] text-[#949AA8]">
                        <th className="px-3 py-2.5">SKU</th>
                        <th className="px-3 py-2.5">Categoría</th>
                        <th className="px-3 py-2.5">Marca / Desc.</th>
                        <th className="px-3 py-2.5">Ubicación</th>
                        <th className="px-3 py-2.5">Estado</th>
                        <th className="px-3 py-2.5 text-right">Precio</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#252932]">
                      {validation.preview.map((row) => (
                        <tr key={`${row.row}-${row.sku}`}>
                          <td className="px-3 py-2 font-mono text-blue-300">{row.sku}</td>
                          <td className="px-3 py-2 text-[#D5DAE4]">{row.categoria}</td>
                          <td className="px-3 py-2 text-[#F4F5F7]">
                            {row.marca} · {row.descripcion}
                          </td>
                          <td className="px-3 py-2 text-[#C4C8D4]">{row.ubicacion}</td>
                          <td className="px-3 py-2 text-emerald-300">{row.estado}</td>
                          <td className="px-3 py-2 text-right font-mono text-[#F3DDA8]">
                            S/ {row.precio.toFixed(2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="flex items-center justify-between gap-3">
                <span className="inline-flex items-center gap-1.5 text-xs text-[#949AA8]">
                  <CheckCircle2 className={`h-4 w-4 ${validation.can_commit ? 'text-emerald-400' : 'text-[#646B7A]'}`} />
                  {validation.can_commit
                    ? 'Archivo listo para importación atómica'
                    : 'Resuelve los errores para habilitar la importación'}
                </span>
                <button
                  type="button"
                  disabled={!validation.can_commit || committing}
                  onClick={() => void handleConfirmImport()}
                  className="cursor-pointer rounded-lg bg-[#E5C47A] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-[#F3DDA8] disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {committing ? 'Importando...' : `Confirmar importación (${validation.valid_count})`}
                </button>
              </div>
            </div>
          )}
        </div>
      </ClientModal>
    </div>
  );
}
