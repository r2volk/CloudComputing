import { useMemo, useState, type FormEvent } from 'react';
import {
  ArrowRight,
  Edit3,
  MapPin,
  Plus,
  Search,
  Trash2,
  UserCheck,
  Warehouse,
} from 'lucide-react';
import {
  ClientCard,
  ClientModal,
} from '@/components/client/ClientPrimitives';
import { MultiWarehouseComparisonChart } from '@/components/enterprise/EnterpriseCharts';
import {
  ENTERPRISE_LOCATION_KEYS,
  ENTERPRISE_PLAN_SPEC,
} from '@/data/enterpriseDashboardConfig';
import type { DashboardResumen } from '@/types';
import type { ClientPlanSpec } from '@/types/clientDashboard';
import type {
  EnterpriseWarehouse,
  EnterpriseWarehouseStatus,
} from '@/types/enterpriseDashboard';

interface EnterpriseWarehousesSectionProps {
  effectivePlan?: ClientPlanSpec;
  warehouses: EnterpriseWarehouse[];
  resumen: DashboardResumen | null;
  conteoUbicaciones: Array<{ ubicacion: string; total: number; disponibles: number }>;
  isCompanyAdmin: boolean;
  onCreateWarehouse: (payload: Omit<EnterpriseWarehouse, 'id'>) => Promise<void>;
  onUpdateWarehouse: (id: string, payload: Omit<EnterpriseWarehouse, 'id'>) => Promise<void>;
  onDeleteWarehouse: (wh: EnterpriseWarehouse) => Promise<void>;
  onInspectWarehouseInventory: (locationKey: string) => void;
}

export function EnterpriseWarehousesSection({
  effectivePlan = ENTERPRISE_PLAN_SPEC,
  warehouses,
  resumen,
  conteoUbicaciones,
  isCompanyAdmin,
  onCreateWarehouse,
  onUpdateWarehouse,
  onDeleteWarehouse,
  onInspectWarehouseInventory,
}: EnterpriseWarehousesSectionProps) {
  const [search, setSearch] = useState('');
  const [regionFilter, setRegionFilter] = useState('Todas');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<EnterpriseWarehouse | null>(null);

  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [region, setRegion] = useState('Zona Centro');
  const [locationKey, setLocationKey] = useState('Almacén 1');
  const [address, setAddress] = useState('');
  const [manager, setManager] = useState('');
  const [capacity, setCapacity] = useState(500);
  const [status, setStatus] = useState<EnterpriseWarehouseStatus>('Operativo');
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState('');
  const [formError, setFormError] = useState('');

  const regions = useMemo(
    () => ['Todas', ...Array.from(new Set(warehouses.map((w) => w.region || 'Sede')))],
    [warehouses],
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return warehouses.filter((w) => {
      const reg = w.region || 'Sede';
      if (regionFilter !== 'Todas' && reg !== regionFilter) return false;
      if (!q) return true;
      return (
        w.name.toLowerCase().includes(q) ||
        w.code.toLowerCase().includes(q) ||
        reg.toLowerCase().includes(q) ||
        w.locationKey.toLowerCase().includes(q)
      );
    });
  }, [warehouses, search, regionFilter]);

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

  const maxWarehouses = effectivePlan.maxWarehouses;
  const canAddMore = isCompanyAdmin && warehouses.length < maxWarehouses;

  const suggestLocationKey = () => {
    const used = new Set(warehouses.map((w) => w.locationKey.toLowerCase()));
    for (let i = 1; i <= maxWarehouses; i += 1) {
      const candidate = `Almacén ${i}`;
      if (!used.has(candidate.toLowerCase())) return candidate;
    }
    return `Almacén ${warehouses.length + 1}`;
  };

  const openCreate = () => {
    const nextIdx = warehouses.length + 1;
    setEditing(null);
    setFormError('');
    setName('');
    setCode(`ALM-${String(nextIdx).padStart(2, '0')}`);
    setRegion('Sede Regional');
    setLocationKey(suggestLocationKey());
    setAddress('');
    setManager('');
    setCapacity(500);
    setStatus('Operativo');
    setModalOpen(true);
  };

  const openEdit = (wh: EnterpriseWarehouse) => {
    setEditing(wh);
    setFormError('');
    setName(wh.name);
    setCode(wh.code);
    setRegion(wh.region || 'Sede Regional');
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
    const payload: Omit<EnterpriseWarehouse, 'id'> = {
      name: name.trim(),
      code: code.trim().toUpperCase(),
      region: region.trim() || 'Sede Regional',
      locationKey: locationKey.trim(),
      address: address.trim() || 'Dirección corporativa registrada',
      manager: manager.trim() || 'Supervisión de sede',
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

  const chartItems = filtered.map((wh) => {
    const c = getCounts(wh.locationKey);
    return {
      code: wh.code,
      name: wh.name,
      region: wh.region || 'Sede',
      used: c.total,
      available: c.disponibles,
      capacity: wh.capacity,
    };
  });

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Page heading */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Red de almacenes corporativos
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            {warehouses.length} de {maxWarehouses} almacenes configurados · Gestión multi-almacén persistente.
          </p>
        </div>

        {canAddMore && (
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#E5C47A] px-4 py-2 text-sm font-semibold text-[#111216] transition-colors hover:bg-[#F3DDA8]"
          >
            <Plus className="h-4 w-4" />
            Registrar almacén ({warehouses.length}/{maxWarehouses})
          </button>
        )}
      </div>

      {/* Multi-warehouse comparison chart */}
      <ClientCard
        title="Comparativa corporativa de ocupación"
        subtitle="Stock real por ubicación frente a capacidad referencial"
        executive
      >
        <MultiWarehouseComparisonChart items={chartItems} />
      </ClientCard>

      {/* Warehouse directory */}
      <ClientCard
        title="Sedes configuradas"
        subtitle={`Mostrando ${filtered.length} sedes regionales`}
      >
        <div className="mb-5 flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8B92A2]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar almacén, código o ubicación..."
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] pl-10 pr-4 text-sm text-[#F4F5F7] placeholder-[#7A8191] focus:border-blue-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filtrar por región"
            value={regionFilter}
            onChange={(e) => setRegionFilter(e.target.value)}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
          >
            {regions.map((r) => (
              <option key={r} value={r}>
                {r === 'Todas' ? 'Todas las zonas' : r}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((wh) => {
            const counts = getCounts(wh.locationKey);
            const occPct = Math.min(
              100,
              Math.round((counts.total / Math.max(wh.capacity, 1)) * 100),
            );
            return (
              <article
                key={wh.id}
                className="flex flex-col justify-between space-y-4 rounded-xl border border-[#2A2E37] bg-[#1D2028] p-5"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-3">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[#E5C47A]/35 bg-[#E5C47A]/12 text-[#F3DDA8]">
                        <Warehouse className="h-4 w-4" />
                      </div>
                      <div>
                        <h3 className="text-base font-semibold text-[#F4F5F7]">{wh.name}</h3>
                        <p className="font-mono text-xs text-[#E5C47A]">
                          {wh.code} · {wh.locationKey}
                        </p>
                      </div>
                    </div>
                    <span className="rounded-md border border-[#323744] bg-[#252932] px-2.5 py-0.5 text-xs text-[#D5DAE4]">
                      {wh.region}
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

                  <div className="space-y-2.5 rounded-lg border border-[#2A2E37] bg-[#16181D] p-3.5">
                    <div className="flex justify-between text-xs">
                      <span className="text-[#949AA8]">Stock real / capacidad</span>
                      <span className="font-mono font-semibold text-[#F4F5F7]">
                        {counts.total} / {wh.capacity} ({occPct}%)
                      </span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-[#252932]">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[#3B82F6] to-[#E5C47A]"
                        style={{ width: `${occPct}%` }}
                      />
                    </div>
                    <div className="grid grid-cols-3 gap-2 pt-1 text-center text-xs">
                      <div className="rounded-md bg-[#20232B] py-1.5">
                        <span className="block font-semibold text-emerald-300">
                          {counts.disponibles}
                        </span>
                        <span className="text-[11px] text-[#949AA8]">Disp.</span>
                      </div>
                      <div className="rounded-md bg-[#20232B] py-1.5">
                        <span className="block font-semibold text-blue-300">
                          {counts.alquiler}
                        </span>
                        <span className="text-[11px] text-[#949AA8]">Alquiler</span>
                      </div>
                      <div className="rounded-md bg-[#20232B] py-1.5">
                        <span className="block font-semibold text-amber-300">
                          {counts.mantenimiento}
                        </span>
                        <span className="text-[11px] text-[#949AA8]">Taller</span>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between gap-2 border-t border-[#2A2E37] pt-3">
                  {isCompanyAdmin ? (
                    <div className="inline-flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => openEdit(wh)}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#252932] px-3 py-1.5 text-xs font-medium text-[#E2E5EC] hover:border-[#3D4354] hover:text-white"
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
                    className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-[#E5C47A] hover:text-[#F3DDA8]"
                  >
                    Ver activos
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      </ClientCard>

      {/* Warehouse create/edit modal */}
      <ClientModal
        open={modalOpen}
        onClose={() => !saving && setModalOpen(false)}
        title={editing ? `Editar ${editing.name}` : 'Registrar almacén empresarial'}
        subtitle={`Configuración persistente en servidor (máximo ${maxWarehouses} ${maxWarehouses === 1 ? 'almacén' : 'almacenes'} en Plan ${effectivePlan.name}).`}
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

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Ubicación vinculada</span>
              <input
                type="text"
                list="enterprise-location-keys"
                required
                value={locationKey}
                onChange={(e) => setLocationKey(e.target.value)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3 text-sm text-[#F4F5F7]"
              />
              <datalist id="enterprise-location-keys">
                {ENTERPRISE_LOCATION_KEYS.map((loc) => (
                  <option key={loc} value={loc} />
                ))}
              </datalist>
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Zona / Región</span>
              <input
                type="text"
                value={region}
                onChange={(e) => setRegion(e.target.value)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Capacidad</span>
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
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Estado</span>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as EnterpriseWarehouseStatus)}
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
              {saving ? 'Guardando...' : editing ? 'Guardar cambios' : 'Registrar almacén'}
            </button>
          </div>
        </form>
      </ClientModal>
    </div>
  );
}
