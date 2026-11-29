import { useState } from 'react';
import {
  Boxes,
  CheckCircle2,
  FileSpreadsheet,
  History,
  Layers,
  LayoutDashboard,
  QrCode,
  ShieldCheck,
  Users,
  Warehouse,
} from 'lucide-react';

type ShowcaseTab = 'dashboard' | 'inventario' | 'movimientos' | 'planes';

const WAREHOUSES = [
  { id: 'all', name: 'Todos los almacenes', total: 412, available: 348, rented: 42, service: 22 },
  { id: 'central', name: 'Almacén Central', total: 215, available: 186, rented: 19, service: 10 },
  { id: 'norte', name: 'Sede Norte', total: 142, available: 120, rented: 16, service: 6 },
  { id: 'taller', name: 'Taller Técnico', total: 55, available: 42, rented: 7, service: 6 },
] as const;

const SAMPLE_ASSETS = [
  {
    sku: 'LAP-0418',
    name: 'Laptop Dell Latitude 5440',
    category: 'Laptops',
    location: 'Almacén Central',
    status: 'Disponible',
    badgeClass: 'border-emerald-400/35 bg-emerald-400/15 text-emerald-200',
  },
  {
    sku: 'MON-0209',
    name: 'Monitor LG UltraWide 29"',
    category: 'Monitores',
    location: 'Sede Norte',
    status: 'Alquiler',
    badgeClass: 'border-[#a9c6ff]/40 bg-[#a9c6ff]/15 text-[#c9dcff]',
  },
  {
    sku: 'IMP-0114',
    name: 'Impresora Epson EcoTank L5590',
    category: 'Impresoras',
    location: 'Taller Técnico',
    status: 'Mantenimiento',
    badgeClass: 'border-amber-400/35 bg-amber-400/15 text-amber-200',
  },
  {
    sku: 'SRV-0082',
    name: 'Estación Lenovo ThinkStation P3',
    category: 'Computadoras',
    location: 'Almacén Central',
    status: 'Disponible',
    badgeClass: 'border-emerald-400/35 bg-emerald-400/15 text-emerald-200',
  },
];

const SAMPLE_MOVEMENTS = [
  {
    initials: 'CM',
    user: 'cmendoza',
    module: 'INVENTARIO',
    detail: 'Registró ingreso de 8 equipos Dell Latitude 5440 · Sede Norte',
    time: 'Hace 4 min',
  },
  {
    initials: 'AR',
    user: 'arojas',
    module: 'REPORTES',
    detail: 'Generó reporte consolidado de activos en formato PDF',
    time: 'Hace 19 min',
  },
  {
    initials: 'LG',
    user: 'lgarcia',
    module: 'USUARIOS',
    detail: 'Asignó rol Operador con permisos de Inventario y Movimientos',
    time: 'Hace 1 h',
  },
];

export function HeroDashboardPreview() {
  const [tab, setTab] = useState<ShowcaseTab>('dashboard');
  const [warehouseId, setWarehouseId] = useState<(typeof WAREHOUSES)[number]['id']>('all');

  const activeWarehouse = WAREHOUSES.find((item) => item.id === warehouseId) ?? WAREHOUSES[0];

  return (
    <div className="ms-liquid-glass ms-liquid-glass--strong rounded-[26px]">
      {/* Window chrome */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/12 bg-white/[0.03] px-5 py-3.5">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-white/30" />
            <span className="h-2.5 w-2.5 rounded-full bg-white/30" />
            <span className="h-2.5 w-2.5 rounded-full bg-white/30" />
          </div>
          <span className="ms-mono rounded-md border border-white/15 bg-black/50 px-3 py-1 text-xs text-white/85">
            app.inventario-cloud.com/empresa-andina
          </span>
        </div>

        <div className="flex items-center gap-2.5">
          <span className="hidden rounded-full border border-white/20 bg-white/[0.06] px-3 py-1 text-xs font-medium text-white/90 sm:inline-flex">
            Plan Profesional · Activo
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/35 bg-emerald-400/15 px-3 py-1 text-xs font-semibold text-emerald-200">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            En vivo
          </span>
        </div>
      </div>

      {/* App layout */}
      <div className="grid lg:grid-cols-12">
        {/* Left sidebar */}
        <aside className="flex flex-row items-center justify-between gap-2 overflow-x-auto border-b border-white/12 bg-black/50 p-3.5 lg:col-span-3 lg:flex-col lg:items-stretch lg:justify-between lg:border-r lg:border-b-0 lg:p-5">
          <div className="flex flex-row gap-1.5 lg:flex-col">
            <p className="ms-mono hidden px-3 pb-2 text-xs tracking-[0.16em] text-[#a9c6ff] uppercase lg:block">
              Módulos
            </p>
            {(
              [
                { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
                { id: 'inventario', label: 'Inventario QR', icon: Boxes },
                { id: 'movimientos', label: 'Movimientos', icon: History },
                { id: 'planes', label: 'Planes y Cuotas', icon: Layers },
              ] as const
            ).map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id)}
                  className={`flex shrink-0 cursor-pointer items-center gap-2.5 rounded-xl px-4 py-3 text-left text-sm font-medium transition-colors ${
                    active
                      ? 'bg-white text-[#0b0d12] shadow-sm'
                      : 'text-white/85 hover:bg-white/[0.08] hover:text-white'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>

          <div className="hidden rounded-xl border border-white/14 bg-white/[0.04] p-4 lg:block">
            <div className="flex items-center justify-between text-xs text-white/90">
              <span className="font-medium">Consumo mensual</span>
              <span className="ms-mono text-[#a9c6ff]">20.6%</span>
            </div>
            <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-white/15">
              <div className="h-full w-[21%] rounded-full bg-[#a9c6ff]" />
            </div>
            <p className="mt-2.5 text-xs text-[#d2d7e2]">412 / 2,000 productos</p>
          </div>
        </aside>

        {/* Main interactive panel */}
        <div className="p-5 sm:p-7 lg:col-span-9">
          {tab === 'dashboard' && (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="ms-mono text-xs tracking-[0.14em] text-[#a9c6ff] uppercase">
                    Indicadores en tiempo real
                  </p>
                  <h3 className="mt-1 text-xl font-medium tracking-[-0.02em] text-white">
                    {activeWarehouse.name}
                  </h3>
                </div>

                <div className="flex flex-wrap gap-2">
                  {WAREHOUSES.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setWarehouseId(item.id)}
                      className={`cursor-pointer rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors ${
                        warehouseId === item.id
                          ? 'border-[#a9c6ff]/60 bg-[#a9c6ff]/20 text-[#dbe8ff]'
                          : 'border-white/15 bg-white/[0.04] text-white/80 hover:text-white'
                      }`}
                    >
                      {item.id === 'all' ? 'Todos' : item.name}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid gap-3.5 sm:grid-cols-3">
                {[
                  {
                    label: 'Total activos',
                    value: activeWarehouse.total,
                    meta: 'Catalogados con SKU',
                  },
                  {
                    label: 'Disponibles',
                    value: activeWarehouse.available,
                    meta: `${Math.round((activeWarehouse.available / activeWarehouse.total) * 100)}% operativos`,
                  },
                  {
                    label: 'En alquiler / taller',
                    value: activeWarehouse.rented + activeWarehouse.service,
                    meta: `${activeWarehouse.rented} alquiler · ${activeWarehouse.service} taller`,
                  },
                ].map((kpi) => (
                  <div
                    key={kpi.label}
                    className="rounded-2xl border border-white/14 bg-white/[0.04] p-5"
                  >
                    <p className="text-sm font-medium text-[#d2d7e2]">{kpi.label}</p>
                    <p className="mt-2 text-4xl font-light tracking-[-0.04em] text-white tabular-nums">
                      {kpi.value}
                    </p>
                    <p className="mt-1.5 text-xs text-[#a9c6ff]">{kpi.meta}</p>
                  </div>
                ))}
              </div>

              <div className="rounded-2xl border border-white/14 bg-white/[0.03] p-5">
                <div className="flex items-center justify-between text-sm text-white/95">
                  <span className="inline-flex items-center gap-2 font-medium">
                    <Warehouse className="h-4 w-4 text-[#a9c6ff]" />
                    Ocupación por sede
                  </span>
                  <span className="ms-mono text-xs text-[#d2d7e2]">3 / 3 almacenes activos</span>
                </div>
                <div className="mt-4 space-y-3.5">
                  {[
                    { name: 'Almacén Central', value: 215, pct: 78, bar: 'bg-white' },
                    { name: 'Sede Norte', value: 142, pct: 54, bar: 'bg-[#a9c6ff]' },
                    { name: 'Taller Técnico', value: 55, pct: 26, bar: 'bg-white/60' },
                  ].map((row) => (
                    <div key={row.name} className="flex items-center gap-3 text-sm">
                      <span className="w-36 shrink-0 truncate text-white/90">{row.name}</span>
                      <span className="h-2 flex-1 overflow-hidden rounded-full bg-white/15">
                        <span className={`block h-full rounded-full ${row.bar}`} style={{ width: `${row.pct}%` }} />
                      </span>
                      <span className="ms-mono w-11 shrink-0 text-right text-white tabular-nums">
                        {row.value}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {tab === 'inventario' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between border-b border-white/12 pb-3.5">
                <div>
                  <p className="ms-mono text-xs tracking-[0.14em] text-[#a9c6ff] uppercase">
                    Catálogo técnico
                  </p>
                  <h3 className="mt-0.5 text-lg font-medium text-white">
                    Activos con código SKU y QR
                  </h3>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/[0.06] px-3.5 py-1.5 text-xs text-white/90">
                  <FileSpreadsheet className="h-4 w-4 text-[#a9c6ff]" /> Exportar PDF / CSV
                </span>
              </div>

              <div className="divide-y divide-white/12 rounded-2xl border border-white/14 bg-white/[0.03]">
                {SAMPLE_ASSETS.map((asset) => (
                  <div
                    key={asset.sku}
                    className="flex flex-wrap items-center justify-between gap-3 px-5 py-4"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2.5">
                        <span className="ms-mono rounded bg-white/15 px-2.5 py-0.5 text-xs text-[#c9dcff]">
                          {asset.sku}
                        </span>
                        <span className="inline-flex items-center gap-1 text-xs text-[#d2d7e2]">
                          <QrCode className="h-3.5 w-3.5" /> QR verificado
                        </span>
                      </div>
                      <p className="mt-1.5 text-base font-medium text-white">{asset.name}</p>
                      <p className="text-sm text-[#c4cad8]">
                        {asset.category} · {asset.location}
                      </p>
                    </div>
                    <span className={`rounded-full border px-3.5 py-1 text-xs font-medium ${asset.badgeClass}`}>
                      {asset.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === 'movimientos' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between border-b border-white/12 pb-3.5">
                <div>
                  <p className="ms-mono text-xs tracking-[0.14em] text-[#a9c6ff] uppercase">
                    Auditoría por usuario
                  </p>
                  <h3 className="mt-0.5 text-lg font-medium text-white">
                    Trazabilidad de movimientos recientes
                  </h3>
                </div>
                <span className="ms-mono text-xs text-[#a9c6ff]">IP + Dispositivo</span>
              </div>

              <div className="space-y-3">
                {SAMPLE_MOVEMENTS.map((item) => (
                  <div
                    key={item.user + item.time}
                    className="flex items-center justify-between gap-3 rounded-2xl border border-white/14 bg-white/[0.035] p-4 sm:p-5"
                  >
                    <div className="flex min-w-0 items-center gap-3.5">
                      <span className="ms-mono flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-white/20 bg-white/[0.08] text-xs font-semibold text-[#c9dcff]">
                        {item.initials}
                      </span>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold text-white">{item.user}</span>
                          <span className="ms-mono rounded bg-white/15 px-2 py-0.5 text-[11px] text-white/95">
                            {item.module}
                          </span>
                        </div>
                        <p className="mt-1 truncate text-sm text-[#d2d7e2]">{item.detail}</p>
                      </div>
                    </div>
                    <span className="ms-mono shrink-0 text-xs text-[#c4cad8]">{item.time}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === 'planes' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between border-b border-white/12 pb-3.5">
                <div>
                  <p className="ms-mono text-xs tracking-[0.14em] text-[#a9c6ff] uppercase">
                    Suscripción de la empresa
                  </p>
                  <h3 className="mt-0.5 text-lg font-medium text-white">
                    Plan Profesional · $59 USD / mes
                  </h3>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/35 bg-emerald-400/15 px-3.5 py-1 text-xs text-emerald-200">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Vigente
                </span>
              </div>

              <div className="grid gap-3.5 sm:grid-cols-3">
                {[
                  { icon: Users, label: 'Usuarios', used: 6, limit: 10, pct: 60 },
                  { icon: Boxes, label: 'Productos', used: 412, limit: 2000, pct: 21 },
                  { icon: Warehouse, label: 'Almacenes', used: 3, limit: 3, pct: 100 },
                ].map((quota) => {
                  const Icon = quota.icon;
                  return (
                    <div
                      key={quota.label}
                      className="rounded-2xl border border-white/14 bg-white/[0.04] p-5"
                    >
                      <div className="flex items-center justify-between text-white/90">
                        <span className="text-sm font-medium">{quota.label}</span>
                        <Icon className="h-4 w-4 text-[#a9c6ff]" />
                      </div>
                      <p className="mt-2.5 text-2xl font-medium text-white tabular-nums">
                        {quota.used}{' '}
                        <span className="text-sm font-normal text-[#c4cad8]">/ {quota.limit.toLocaleString('en-US')}</span>
                      </p>
                      <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/15">
                        <div className="h-full rounded-full bg-[#a9c6ff]" style={{ width: `${quota.pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center gap-2.5 rounded-2xl border border-white/14 bg-white/[0.03] px-4 py-3.5 text-sm text-[#d2d7e2]">
                <ShieldCheck className="h-4 w-4 shrink-0 text-[#a9c6ff]" />
                <span>
                  Límites validados automáticamente por empresa. Actualiza de plan en cualquier momento sin perder datos.
                </span>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
