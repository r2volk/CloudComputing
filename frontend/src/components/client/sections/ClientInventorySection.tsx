import { useMemo, useState } from 'react';
import {
  Edit3,
  Eye,
  Package,
  Plus,
  QrCode,
  RefreshCw,
  ScanLine,
  Search,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react';
import {
  ClientCard,
  ClientModal,
  InventoryStatusPill,
} from '@/components/client/ClientPrimitives';
import { InventoryModal } from '@/components/modals/InventoryModal';
import { InventoryScannerModal } from '@/components/modals/InventoryScannerModal';
import { esEstadoInmutable } from '@/lib/inventoryStates';
import type { UbicacionFiltro } from '@/pages/InventarioPage';
import type {
  InventarioCategoria,
  InventarioCategoriaId,
  InventarioRegistro,
} from '@/types';
import type { ClientPlanSpec, DemoWarehouse } from '@/types/clientDashboard';

const CATEGORIAS_BASE: InventarioCategoria[] = [
  { id: 'laptops', label: 'Laptops', codigo: 1 },
  { id: 'computadoras', label: 'Computadoras', codigo: 2 },
  { id: 'monitores', label: 'Monitores', codigo: 3 },
  { id: 'tablets', label: 'Tablets', codigo: 4 },
  { id: 'televisores', label: 'Televisores', codigo: 5 },
  { id: 'impresoras', label: 'Impresoras', codigo: 6 },
  { id: 'proyectores', label: 'Proyectores', codigo: 7 },
];

const DEFAULT_WAREHOUSE_LOCATIONS = ['Almacén 1', 'Almacén 2', 'Almacén 3'];

const priceFormatter = new Intl.NumberFormat('es-PE', {
  style: 'currency',
  currency: 'PEN',
  minimumFractionDigits: 2,
});

interface ClientInventorySectionProps {
  effectivePlan: ClientPlanSpec;
  canEditInventory: boolean;
  warehouses?: DemoWarehouse[];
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

export function ClientInventorySection({
  effectivePlan,
  canEditInventory,
  warehouses = [],
  estadoActivo,
  onEstadoChange,
  registrosInventario,
  categoriaActiva,
  ubicacionActiva,
  pagina,
  paginas,
  totalRegistros,
  onCategoriaChange,
  onUbicacionChange,
  onPaginaChange,
  onRefresh,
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
}: ClientInventorySectionProps) {
  const [search, setSearch] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [scannerOpen, setScannerOpen] = useState(false);
  const [editingRegistro, setEditingRegistro] = useState<InventarioRegistro | null>(null);
  const [detailRegistro, setDetailRegistro] = useState<InventarioRegistro | null>(null);
  const [configOpen, setConfigOpen] = useState(false);

  const [newStateName, setNewStateName] = useState('');
  const [renamingState, setRenamingState] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');

  const allCategories = useMemo(
    () => [...CATEGORIAS_BASE, ...categoriasPersonalizadas],
    [categoriasPersonalizadas],
  );

  const categoryLabel = (id: InventarioCategoriaId) =>
    allCategories.find((c) => c.id === id)?.label ?? id;

  const visibleRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return registrosInventario;
    return registrosInventario.filter((item) =>
      [item.sku, item.qr, item.marca, item.descripcion, item.numeroSerial, item.ubicacion]
        .join(' ')
        .toLowerCase()
        .includes(q),
    );
  }, [registrosInventario, search]);

  const handleDelete = (registro: InventarioRegistro) => {
    if (registro.pedidoActivo) return;
    if (
      window.confirm(
        `¿Eliminar el producto ${registro.sku} (${registro.descripcion || registro.marca})?`,
      )
    ) {
      onEliminarRegistro(registro);
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Page header */}
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Catálogo de inventario
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            Consumo actual:{' '}
            <strong className="font-semibold text-[#F4F5F7]">
              {totalRegistros.toLocaleString('en-US')}
            </strong>{' '}
            / {effectivePlan.maxProducts.toLocaleString('en-US')} productos permitidos en el Plan{' '}
            {effectivePlan.name}.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => setScannerOpen(true)}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#1B1E26] px-3.5 py-2 text-sm font-medium text-[#E2E5EC] transition-colors hover:border-[#3D4354] hover:text-white"
          >
            <ScanLine className="h-4 w-4 text-blue-400" />
            Escanear QR
          </button>

          {canEditInventory && (
            <>
              <button
                type="button"
                onClick={() => setConfigOpen(true)}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#1B1E26] px-3.5 py-2 text-sm font-medium text-[#E2E5EC] transition-colors hover:border-[#3D4354] hover:text-white"
              >
                <SlidersHorizontal className="h-4 w-4" />
                Categorías y estados
              </button>
              <button
                type="button"
                onClick={() => {
                  setEditingRegistro(null);
                  setModalOpen(true);
                }}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-4 py-2 text-sm font-semibold text-[#111216] transition-colors hover:bg-white"
              >
                <Plus className="h-4 w-4" />
                Nuevo producto
              </button>
            </>
          )}

          <button
            type="button"
            onClick={onRefresh}
            aria-label="Actualizar inventario"
            className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-[#2E333E] bg-[#1B1E26] text-[#C4C8D4] hover:border-[#3D4354] hover:text-white"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      <ClientCard
        title="Listado de activos"
        subtitle="Búsqueda por SKU, código QR, marca o serie y filtros conectados al servidor"
      >
        {/* Filter controls */}
        <div className="mb-5 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
          <div className="relative">
            <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8B92A2]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar SKU, QR, marca o serie..."
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] pl-10 pr-4 text-sm text-[#F4F5F7] placeholder-[#7A8191] focus:border-blue-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filtrar por categoría"
            value={categoriaActiva}
            onChange={(e) => {
              onCategoriaChange(e.target.value as InventarioCategoriaId | 'all');
            }}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
          >
            <option value="all">Todas las categorías</option>
            {allCategories.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filtrar por ubicación"
            value={ubicacionActiva}
            onChange={(e) => onUbicacionChange(e.target.value as UbicacionFiltro)}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
          >
            {(() => {
              const warehouseNames =
                warehouses.length > 0
                  ? Array.from(new Set(warehouses.map((w) => w.locationKey).filter(Boolean)))
                  : DEFAULT_WAREHOUSE_LOCATIONS.slice(0, effectivePlan.capabilities.maxWarehouses);
              const options: Array<{ id: string; label: string }> = [
                { id: 'all', label: 'Todas las ubicaciones' },
                ...warehouseNames.map((name) => ({ id: name, label: name })),
                { id: 'Taller', label: 'Taller' },
                { id: 'Alquilado', label: 'Alquilado' },
              ];
              if (
                ubicacionActiva !== 'all' &&
                !options.some((o) => o.id === ubicacionActiva)
              ) {
                options.splice(1, 0, { id: ubicacionActiva, label: ubicacionActiva });
              }
              return options.map((loc) => (
                <option key={loc.id} value={loc.id}>
                  {loc.label}
                </option>
              ));
            })()}
          </select>

          <select
            aria-label="Filtrar por estado"
            value={estadoActivo}
            onChange={(e) => onEstadoChange(e.target.value)}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
          >
            <option value="all">Todos los estados</option>
            <option value="disponibles">Solo disponibles</option>
            <option value="alquiler">En alquiler</option>
            <option value="mantenimiento">En servicio técnico</option>
            {estadosInventario.map((st) => (
              <option key={st} value={`custom:${st}`}>
                {st}
              </option>
            ))}
          </select>
        </div>

        {/* Clean Shadcn dark charcoal DataTable */}
        <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
          <table className="w-full min-w-[940px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                <th className="px-4 py-3.5">Producto</th>
                <th className="px-4 py-3.5">SKU / QR</th>
                <th className="px-4 py-3.5">Categoría</th>
                <th className="px-4 py-3.5">Ubicación</th>
                <th className="px-4 py-3.5">Precio</th>
                <th className="px-4 py-3.5">Estado</th>
                <th className="px-4 py-3.5 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252932] text-sm">
              {visibleRows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-sm text-[#949AA8]">
                    No se encontraron productos con los filtros seleccionados.
                  </td>
                </tr>
              ) : (
                visibleRows.map((registro) => (
                  <tr
                    key={registro.id}
                    className="transition-colors hover:bg-[#1E212A]"
                  >
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-3">
                        {registro.foto ? (
                          <img
                            src={registro.foto}
                            alt={registro.descripcion || registro.sku}
                            className="h-11 w-11 shrink-0 rounded-lg border border-[#2E333E] bg-[#14161B] object-cover"
                          />
                        ) : (
                          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-[#2E333E] bg-[#20232B] text-[#8B92A2]">
                            <Package className="h-4 w-4" />
                          </div>
                        )}
                        <div className="min-w-0">
                          <p className="max-w-[260px] truncate font-medium text-[#F4F5F7]">
                            {registro.descripcion || registro.marca || 'Producto sin descripción'}
                          </p>
                          <p className="mt-0.5 truncate text-xs text-[#949AA8]">
                            {registro.marca || 'Sin marca'}
                            {registro.numeroSerial ? ` · S/N: ${registro.numeroSerial}` : ''}
                          </p>
                        </div>
                      </div>
                    </td>

                    <td className="px-4 py-3.5">
                      <p className="font-mono text-xs font-medium text-[#F4F5F7]">
                        {registro.sku}
                      </p>
                      <p className="mt-0.5 inline-flex items-center gap-1 font-mono text-xs text-blue-400">
                        <QrCode className="h-3.5 w-3.5" />
                        {registro.qr}
                      </p>
                    </td>

                    <td className="px-4 py-3.5 text-[#D5DAE4]">
                      {categoryLabel(registro.categoriaId)}
                    </td>

                    <td className="px-4 py-3.5 text-[#C4C8D4]">{registro.ubicacion}</td>

                    <td className="px-4 py-3.5 font-mono text-xs font-semibold text-[#F4F5F7]">
                      {priceFormatter.format(registro.precio || 0)}
                    </td>

                    <td className="px-4 py-3.5">
                      <InventoryStatusPill status={registro.estado} />
                    </td>

                    <td className="px-4 py-3.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => setDetailRegistro(registro)}
                          aria-label={`Ver detalle de ${registro.sku}`}
                          className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] p-2 text-[#C4C8D4] transition-colors hover:border-[#3D4354] hover:text-white"
                        >
                          <Eye className="h-4 w-4" />
                        </button>

                        {canEditInventory && (
                          <>
                            <button
                              type="button"
                              disabled={Boolean(registro.pedidoActivo)}
                              onClick={() => {
                                setEditingRegistro(registro);
                                setModalOpen(true);
                              }}
                              aria-label={`Editar ${registro.sku}`}
                              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] p-2 text-[#C4C8D4] transition-colors hover:border-[#3D4354] hover:text-white disabled:opacity-35"
                            >
                              <Edit3 className="h-4 w-4" />
                            </button>
                            <button
                              type="button"
                              disabled={Boolean(registro.pedidoActivo)}
                              onClick={() => handleDelete(registro)}
                              aria-label={`Eliminar ${registro.sku}`}
                              className="cursor-pointer rounded-lg border border-rose-500/30 bg-rose-500/12 p-2 text-rose-300 transition-colors hover:bg-rose-500/20 disabled:opacity-35"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <footer className="mt-4 flex flex-col justify-between gap-3 text-sm text-[#949AA8] sm:flex-row sm:items-center">
          <span>
            {totalRegistros.toLocaleString('en-US')} productos totales · página {pagina} de{' '}
            {Math.max(1, paginas)}
          </span>
          <div className="inline-flex items-center gap-2">
            <button
              type="button"
              disabled={pagina <= 1}
              onClick={() => onPaginaChange(pagina - 1)}
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-3.5 py-1.5 text-xs font-medium text-[#F4F5F7] hover:border-[#3D4354] disabled:opacity-40"
            >
              Anterior
            </button>
            <button
              type="button"
              disabled={pagina >= paginas}
              onClick={() => onPaginaChange(pagina + 1)}
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-3.5 py-1.5 text-xs font-medium text-[#F4F5F7] hover:border-[#3D4354] disabled:opacity-40"
            >
              Siguiente
            </button>
          </div>
        </footer>
      </ClientCard>

      {/* Real Inventory CRUD Modal */}
      <InventoryModal
        isOpen={modalOpen}
        onClose={() => {
          setModalOpen(false);
          setEditingRegistro(null);
        }}
        onCreate={async (registro) => {
          await onAgregarRegistro(registro);
          setModalOpen(false);
        }}
        editingRegistro={editingRegistro}
        onUpdate={async (registro) => {
          await onActualizarRegistro(registro);
          setEditingRegistro(null);
          setModalOpen(false);
        }}
        categorias={allCategories}
        onCreateCategory={onAgregarCategoria}
        estados={estadosInventario}
        existingSkus={registrosInventario
          .filter((r) => r.id !== editingRegistro?.id)
          .map((r) => r.sku)}
        existingQrs={registrosInventario
          .filter((r) => r.id !== editingRegistro?.id)
          .map((r) => r.qr)}
        ubicaciones={
          warehouses.length > 0
            ? [
                ...Array.from(new Set(warehouses.map((w) => w.locationKey).filter(Boolean))),
                'Taller',
                'Alquilado',
              ]
            : [
                ...DEFAULT_WAREHOUSE_LOCATIONS.slice(0, effectivePlan.capabilities.maxWarehouses),
                'Taller',
                'Alquilado',
              ]
        }
        dark
      />

      {/* Real QR Scanner Modal */}
      <InventoryScannerModal
        isOpen={scannerOpen}
        onClose={() => setScannerOpen(false)}
        onFound={(registro) => {
          setScannerOpen(false);
          setDetailRegistro(registro);
        }}
        dark
      />

      {/* Detail preview modal */}
      <ClientModal
        open={detailRegistro !== null}
        onClose={() => setDetailRegistro(null)}
        title={detailRegistro ? `Ficha de ${detailRegistro.sku}` : 'Detalle'}
        subtitle={detailRegistro?.descripcion || detailRegistro?.marca}
        maxWidthClass="max-w-2xl"
      >
        {detailRegistro && (
          <div className="space-y-5">
            <div className="flex flex-col items-start gap-4 sm:flex-row">
              {detailRegistro.foto ? (
                <img
                  src={detailRegistro.foto}
                  alt={detailRegistro.sku}
                  className="h-32 w-32 rounded-xl border border-[#2E333E] object-cover"
                />
              ) : (
                <div className="flex h-32 w-32 items-center justify-center rounded-xl border border-[#2E333E] bg-[#20232B] text-[#8B92A2]">
                  <Package className="h-8 w-8" />
                </div>
              )}

              <div className="flex-1 space-y-2.5 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-md border border-[#2E333E] bg-[#20232B] px-2.5 py-1 font-mono text-xs text-[#F4F5F7]">
                    {detailRegistro.sku}
                  </span>
                  <span className="rounded-md border border-blue-500/35 bg-blue-500/15 px-2.5 py-1 font-mono text-xs text-blue-300">
                    {detailRegistro.qr}
                  </span>
                  <InventoryStatusPill status={detailRegistro.estado} />
                </div>
                <p className="text-base font-medium text-[#F4F5F7]">
                  {detailRegistro.marca} · {detailRegistro.descripcion}
                </p>
                <p className="text-[#949AA8]">
                  Ubicación:{' '}
                  <strong className="text-[#F4F5F7]">{detailRegistro.ubicacion}</strong> ·
                  Categoría:{' '}
                  <strong className="text-[#F4F5F7]">
                    {categoryLabel(detailRegistro.categoriaId)}
                  </strong>
                </p>
                <p className="text-[#949AA8]">
                  Serial:{' '}
                  <span className="font-mono text-[#F4F5F7]">
                    {detailRegistro.numeroSerial || '—'}
                  </span>{' '}
                  · Precio:{' '}
                  <span className="font-mono text-[#F4F5F7]">
                    {priceFormatter.format(detailRegistro.precio || 0)}
                  </span>
                </p>
              </div>
            </div>

            {detailRegistro.observaciones && (
              <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4 text-sm text-[#D5DAE4]">
                <span className="mb-1 block text-xs font-medium uppercase tracking-wider text-[#949AA8]">
                  Observaciones
                </span>
                {detailRegistro.observaciones}
              </div>
            )}
          </div>
        )}
      </ClientModal>

      {/* Categories and States management modal */}
      <ClientModal
        open={configOpen}
        onClose={() => setConfigOpen(false)}
        title="Categorías y estados personalizados"
        subtitle="Administra los catálogos operativos conectados al inventario."
        maxWidthClass="max-w-2xl"
      >
        <div className="space-y-6">
          <div>
            <h4 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-[#949AA8]">
              Categorías personalizadas ({categoriasPersonalizadas.length})
            </h4>
            {categoriasPersonalizadas.length === 0 ? (
              <p className="text-sm text-[#949AA8]">
                Puedes crear categorías personalizadas directamente desde el botón “Nuevo producto”.
              </p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {categoriasPersonalizadas.map((cat) => (
                  <span
                    key={cat.id}
                    className="inline-flex items-center gap-2 rounded-md border border-[#2E333E] bg-[#20232B] px-3 py-1 text-xs font-medium text-[#F4F5F7]"
                  >
                    {cat.label}
                    <button
                      type="button"
                      onClick={() => onEliminarCategoria(cat.id)}
                      aria-label={`Eliminar categoría ${cat.label}`}
                      className="cursor-pointer text-rose-300 hover:text-rose-200"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="space-y-3 border-t border-[#2A2E37] pt-5">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-[#949AA8]">
              Estados del inventario
            </h4>

            <div className="flex gap-2">
              <input
                type="text"
                value={newStateName}
                onChange={(e) => setNewStateName(e.target.value)}
                placeholder="Nuevo estado personalizado..."
                className="h-10 flex-1 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
              <button
                type="button"
                onClick={() => {
                  const clean = newStateName.trim();
                  if (!clean) return;
                  onAgregarEstado(clean);
                  setNewStateName('');
                }}
                className="cursor-pointer rounded-lg bg-[#F4F5F7] px-4 text-sm font-semibold text-[#111216] hover:bg-white"
              >
                Agregar
              </button>
            </div>

            <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
              {estadosInventario.map((st) => {
                const immutable = esEstadoInmutable(st);
                const isRenaming = renamingState === st;
                return (
                  <div
                    key={st}
                    className="flex items-center justify-between gap-2 rounded-lg border border-[#2A2E37] bg-[#1D2028] px-3.5 py-2.5 text-sm"
                  >
                    {isRenaming ? (
                      <div className="flex flex-1 items-center gap-2">
                        <input
                          type="text"
                          value={renameValue}
                          onChange={(e) => setRenameValue(e.target.value)}
                          className="h-8 flex-1 rounded border border-[#2E333E] bg-[#14161B] px-2.5 text-sm text-[#F4F5F7]"
                        />
                        <button
                          type="button"
                          onClick={() => {
                            if (renameValue.trim()) {
                              onRenombrarEstado(st, renameValue.trim());
                            }
                            setRenamingState(null);
                          }}
                          className="cursor-pointer text-xs font-medium text-emerald-300"
                        >
                          Guardar
                        </button>
                      </div>
                    ) : (
                      <span className="text-[#F4F5F7]">{st}</span>
                    )}

                    {immutable ? (
                      <span className="text-xs text-[#7A8191]">Sistema</span>
                    ) : (
                      <div className="inline-flex items-center gap-3 text-xs font-medium">
                        <button
                          type="button"
                          onClick={() => {
                            setRenamingState(st);
                            setRenameValue(st);
                          }}
                          className="cursor-pointer text-blue-400 hover:text-blue-300"
                        >
                          Renombrar
                        </button>
                        <button
                          type="button"
                          onClick={() => onEliminarEstado(st)}
                          className="cursor-pointer text-rose-300 hover:text-rose-200"
                        >
                          Eliminar
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </ClientModal>
    </div>
  );
}
