import { useState, type FormEvent } from 'react';
import {
  ArrowRight,
  Edit3,
  MapPin,
  Plus,
  Trash2,
  UserCheck,
  Warehouse,
} from 'lucide-react';
import { WarehouseOccupancyChart } from '@/components/client/ClientCharts';
import {
  ClientCard,
  ClientModal,
  UpgradeLockCard,
} from '@/components/client/ClientPrimitives';
import type { DashboardResumen } from '@/types';
import type {
  ClientPlanSpec,
  DemoWarehouse,
  WarehouseStatus,
} from '@/types/clientDashboard';

interface ClientWarehousesSectionProps {
  warehouses: DemoWarehouse[];
  effectivePlan: ClientPlanSpec;
  resumen: DashboardResumen | null;
  conteoUbicaciones: Array<{ ubicacion: string; total: number; disponibles: number }>;
  isCompanyAdmin: boolean;
  onCreateWarehouse: (warehouse: Omit<DemoWarehouse, 'id'>) => Promise<void>;
  onUpdateWarehouse: (id: string, warehouse: Omit<DemoWarehouse, 'id'>) => Promise<void>;
  onDeleteWarehouse: (wh: DemoWarehouse) => Promise<void>;
  onInspectWarehouseInventory: (locationKey: string) => void;
  onOpenUpgrade: () => void;
}

export function ClientWarehousesSection({
  warehouses,
  effectivePlan,
  resumen,
  conteoUbicaciones,
  isCompanyAdmin,
  onCreateWarehouse,
  onUpdateWarehouse,
  onDeleteWarehouse,
  onInspectWarehouseInventory,
  onOpenUpgrade,
}: ClientWarehousesSectionProps) {
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<DemoWarehouse | null>(null);
  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [locationKey, setLocationKey] = useState('Almacén 1');
  const [address, setAddress] = useState('');
  const [manager, setManager] = useState('');
  const [capacity, setCapacity] = useState(300);
  const [status, setStatus] = useState<WarehouseStatus>('Operativo');
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState('');
  const [formError, setFormError] = useState('');

  const maxAllowed = effectivePlan.capabilities.maxWarehouses;
  const visibleWarehouses = warehouses;
  const canAddMore = isCompanyAdmin && warehouses.length < maxAllowed;

  const getCounts = (locKey: string) => {
    const fromResumen = resumen?.inventarioPorUbicacion.find((u) => u.ubicacion === locKey);
    const fromCounts = conteoUbicaciones.find((u) => u.ubicacion === locKey);
    return {
      total: fromResumen?.total ?? fromCounts?.total ?? 0,
      disponibles: fromResumen?.disponibles ?? fromCounts?.disponibles ?? 0,
      alquiler: fromResumen?.alquiler ?? 0,
      mantenimiento: fromResumen?.mantenimiento ?? 0,
    };
  };

  const suggestLocationKey = () => {
    const used = new Set(warehouses.map((w) => w.locationKey.toLowerCase()));
    for (let i = 1; i <= Math.max(maxAllowed, warehouses.length + 1); i += 1) {
      const candidate = `Almacén ${i}`;
      if (!used.has(candidate.toLowerCase())) return candidate;
    }
    return `Almacén ${warehouses.length + 1}`;
  };

  const openCreate = () => {
    setEditing(null);
    setFormError('');
    setName('');
    setCode(`ALM-${String(warehouses.length + 1).padStart(2, '0')}`);
    setLocationKey(suggestLocationKey());
    setAddress('');
    setManager('');
    setCapacity(350);
    setStatus('Operativo');
    setModalOpen(true);
  };

  const openEdit = (wh: DemoWarehouse) => {
    setEditing(wh);
    setFormError('');
    setName(wh.name);
    setCode(wh.code);
    setLocationKey(wh.locationKey);
    setAddress(wh.address);
    setManager(wh.manager);
    setCapacity(wh.capacity);
    setStatus(wh.status);
    setModalOpen(true);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !code.trim() || !locationKey.trim()) {
      setFormError('Completa el nombre, código y ubicación vinculada del almacén.');
      return;
    }
    const payload: Omit<DemoWarehouse, 'id'> = {
      name: name.trim(),
      code: code.trim().toUpperCase(),
      locationKey: locationKey.trim(),
      address: address.trim() || 'Dirección operativa registrada',
      manager: manager.trim() || 'Responsable de sede',
      capacity: Math.max(1, capacity),
      status,
    };
    setSaving(true);
    setFormError('');
    try {
      if (editing) {
        await onUpdateWarehouse(editing.id, payload);
      } else {
        await onCreateWarehouse(payload);
      }
      setModalOpen(false);
    } catch (error) {
      setFormError(
        error instanceof Error ? error.message : 'No se pudo guardar el almacén.',
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Page header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Almacenes y sedes operativas
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            Plan {effectivePlan.name}: {warehouses.length} de {maxAllowed}{' '}
            {maxAllowed === 1 ? 'almacén permitido' : 'almacenes permitidos'} · Datos persistentes en
            base de datos.
          </p>
        </div>

        {canAddMore && (
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-4 py-2 text-sm font-semibold text-[#111216] transition-colors hover:bg-white"
          >
            <Plus className="h-4 w-4" />
            Nuevo almacén
          </button>
        )}
      </div>

      {/* Warehouse cards */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {visibleWarehouses.map((wh) => {
          const counts = getCounts(wh.locationKey);
          const occupancyPct = Math.min(
            100,
            Math.round((counts.total / Math.max(wh.capacity, 1)) * 100),
          );
          const barColor = occupancyPct >= 85 ? 'bg-amber-400' : 'bg-blue-500';

          return (
            <ClientCard key={wh.id} className="flex flex-col justify-between space-y-5">
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-blue-500/35 bg-blue-500/15 text-blue-300">
                      <Warehouse className="h-4 w-4" />
                    </div>
                    <div>
                      <h3 className="text-base font-semibold text-[#F4F5F7]">{wh.name}</h3>
                      <p className="font-mono text-xs text-blue-400">
                        {wh.code} · {wh.locationKey}
                      </p>
                    </div>
                  </div>
                  <span className="rounded-md border border-emerald-500/30 bg-emerald-500/12 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                    {wh.status}
                  </span>
                </div>

                <div className="space-y-1.5 text-xs text-[#949AA8]">
                  <p className="flex items-center gap-2">
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-[#7A8191]" />
                    {wh.address}
                  </p>
                  <p className="flex items-center gap-2">
                    <UserCheck className="h-3.5 w-3.5 shrink-0 text-[#7A8191]" />
                    {wh.manager}
                  </p>
                </div>

                {/* Occupancy bar */}
                <div className="space-y-2.5 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-[#949AA8]">Ocupación actual</span>
                    <span className="font-mono font-semibold text-[#F4F5F7]">
                      {counts.total} / {wh.capacity} ({occupancyPct}%)
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-[#252932]">
                    <div
                      className={`h-full rounded-full ${barColor}`}
                      style={{ width: `${occupancyPct}%` }}
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2 pt-1 text-center text-xs">
                    <div className="rounded-md bg-[#252932] py-1.5">
                      <span className="block font-semibold text-emerald-300">
                        {counts.disponibles}
                      </span>
                      <span className="text-[11px] text-[#949AA8]">Disp.</span>
                    </div>
                    <div className="rounded-md bg-[#252932] py-1.5">
                      <span className="block font-semibold text-blue-300">
                        {counts.alquiler}
                      </span>
                      <span className="text-[11px] text-[#949AA8]">Alquiler</span>
                    </div>
                    <div className="rounded-md bg-[#252932] py-1.5">
                      <span className="block font-semibold text-amber-300">
                        {counts.mantenimiento}
                      </span>
                      <span className="text-[11px] text-[#949AA8]">Taller</span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 border-t border-[#272A32] pt-3">
                {isCompanyAdmin ? (
                  <div className="inline-flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openEdit(wh)}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#20232B] px-3 py-1.5 text-xs font-medium text-[#E2E5EC] hover:border-[#3D4354] hover:text-white"
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                      Editar
                    </button>
                    {warehouses.length > 1 && (
                      <button
                        type="button"
                        disabled={deletingId === wh.id}
                        title={
                          counts.total > 0
                            ? 'Contiene productos asignados (reubícalos antes de eliminar)'
                            : 'Eliminar almacén'
                        }
                        onClick={async () => {
                          if (!window.confirm(`¿Eliminar el almacén "${wh.name}"?`)) return;
                          setDeletingId(wh.id);
                          try {
                            await onDeleteWarehouse(wh);
                          } finally {
                            setDeletingId('');
                          }
                        }}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/12 px-2.5 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-45"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ) : (
                  <span className="text-xs text-[#7A8191]">Solo lectura</span>
                )}

                <button
                  type="button"
                  onClick={() => onInspectWarehouseInventory(wh.locationKey)}
                  className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-blue-400 hover:text-blue-300"
                >
                  Ver productos
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </ClientCard>
          );
        })}
      </div>

      {effectivePlan.capabilities.advancedStats ? (
        <ClientCard
          title="Comparativa de ocupación multi-almacén"
          subtitle="Distribución de capacidad vs stock actual entre las sedes habilitadas"
        >
          <WarehouseOccupancyChart
            items={visibleWarehouses.map((wh) => ({
              name: wh.name,
              used: getCounts(wh.locationKey).total,
              capacity: wh.capacity,
            }))}
          />
        </ClientCard>
      ) : (
        <UpgradeLockCard
          title="Habilita hasta 3 almacenes conectados con el Plan Profesional"
          description="Tu Plan Básico permite operar 1 almacén centralizado. Actualiza al Plan Profesional ($59 USD/mes) para gestionar hasta 3 almacenes independientes y visualizar su comparativa de ocupación."
          highlights={[
            'Hasta 3 almacenes operativos',
            'Indicadores comparativos de ocupación',
            'Filtros cruzados por sede',
          ]}
          canManageSubscription={isCompanyAdmin}
          onUpgradeClick={onOpenUpgrade}
        />
      )}

      {/* Create / Edit warehouse modal */}
      <ClientModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? `Editar ${editing.name}` : 'Registrar nuevo almacén'}
        subtitle="Configuración persistente de almacén, capacidad y responsable."
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {formError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3.5 py-2.5 text-xs text-rose-200">
              {formError}
            </div>
          )}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Nombre del almacén</span>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Ej. Sede Logística Centro"
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Código</span>
              <input
                type="text"
                required
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 font-mono text-sm text-[#F4F5F7]"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Ubicación vinculada</span>
              <input
                type="text"
                required
                value={locationKey}
                onChange={(e) => setLocationKey(e.target.value)}
                placeholder="Ej. Almacén 1"
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Capacidad máxima</span>
              <input
                type="number"
                min={1}
                value={capacity}
                onChange={(e) => setCapacity(Math.max(1, Number(e.target.value)))}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Responsable</span>
              <input
                type="text"
                value={manager}
                onChange={(e) => setManager(e.target.value)}
                placeholder="Nombre del encargado"
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Estado</span>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as WarehouseStatus)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              >
                <option value="Operativo">Operativo</option>
                <option value="Alta ocupación">Alta ocupación</option>
                <option value="En ajuste">En ajuste</option>
              </select>
            </label>
          </div>

          <label className="block space-y-1.5">
            <span className="text-sm font-medium text-[#C4C8D4]">Dirección</span>
            <input
              type="text"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              placeholder="Dirección física o referencia"
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
            />
          </label>

          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={() => setModalOpen(false)}
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-sm font-medium text-[#C4C8D4]"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={saving}
              className="cursor-pointer rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:opacity-50"
            >
              {saving ? 'Guardando...' : editing ? 'Guardar cambios' : 'Crear almacén'}
            </button>
          </div>
        </form>
      </ClientModal>
    </div>
  );
}
