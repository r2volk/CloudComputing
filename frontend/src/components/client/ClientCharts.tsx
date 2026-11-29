import { useState } from 'react';

export interface MonthlyMovementPoint {
  month: string;
  movements: number;
  availabilityPct?: number;
}

export interface CategoryBarItem {
  category: string;
  total: number;
  available: number;
}

/** Interactive horizontal bar breakdown showing total vs available items per category. */
export function CategoryBarChart({ items }: { items: CategoryBarItem[] }) {
  const [hovered, setHovered] = useState<string | null>(null);
  const maxTotal = Math.max(1, ...items.map((i) => i.total));

  if (items.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-[#2E333E] px-4 py-8 text-center text-sm text-[#949AA8]">
        Aún no hay categorías con productos registrados.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {items.map((item) => {
        const totalPct = Math.max(4, Math.round((item.total / maxTotal) * 100));
        const availPct =
          item.total > 0 ? Math.round((item.available / item.total) * totalPct) : 0;
        const active = hovered === item.category;

        return (
          <div
            key={item.category}
            onMouseEnter={() => setHovered(item.category)}
            onMouseLeave={() => setHovered(null)}
            className={`cursor-default rounded-lg border px-3.5 py-2.5 transition-colors ${
              active
                ? 'border-[#3D4354] bg-[#242834]'
                : 'border-[#2A2E37] bg-[#1D2028]'
            }`}
          >
            <div className="mb-1.5 flex items-center justify-between gap-3 text-sm">
              <span className="truncate font-medium text-[#F4F5F7]">{item.category}</span>
              <span className="shrink-0 font-mono text-xs text-[#C4C8D4]">
                <strong className="text-emerald-300">{item.available}</strong> disp. /{' '}
                {item.total} total
              </span>
            </div>
            <div className="relative h-2 overflow-hidden rounded-full bg-[#252932]">
              <div
                className="h-full rounded-full bg-blue-500/35 transition-all"
                style={{ width: `${totalPct}%` }}
              />
              <div
                className="absolute inset-y-0 left-0 h-full rounded-full bg-blue-500 transition-all"
                style={{ width: `${availPct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export interface StatusSlice {
  label: string;
  count: number;
  color: string;
}

/** Interactive SVG donut chart of operational inventory statuses. */
export function StatusDonutChart({
  slices,
  total,
}: {
  slices: StatusSlice[];
  total: number;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const radius = 58;
  const circumference = 2 * Math.PI * radius;

  let offsetAcc = 0;
  const segments = slices.map((slice, idx) => {
    const ratio = total > 0 ? slice.count / total : 0;
    const dash = ratio * circumference;
    const offset = -offsetAcc;
    offsetAcc += dash;
    return { ...slice, idx, dash, offset, percent: Math.round(ratio * 100) };
  });

  const active = hoveredIdx !== null ? segments[hoveredIdx] : null;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-center py-2">
        <div className="relative h-44 w-44 shrink-0">
          <svg
            viewBox="0 0 160 160"
            className="h-full w-full -rotate-90"
            role="img"
            aria-label="Distribución por estado"
          >
            <circle
              cx="80"
              cy="80"
              r={radius}
              fill="none"
              stroke="#252932"
              strokeWidth="16"
            />
            {segments.map((seg) => {
              const isActive = hoveredIdx === seg.idx;
              return (
                <circle
                  key={seg.label}
                  cx="80"
                  cy="80"
                  r={radius}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth={isActive ? 19 : 16}
                  strokeDasharray={`${seg.dash} ${circumference}`}
                  strokeDashoffset={seg.offset}
                  opacity={hoveredIdx === null || isActive ? 1 : 0.45}
                  className="cursor-pointer transition-all"
                  onMouseEnter={() => setHoveredIdx(seg.idx)}
                  onMouseLeave={() => setHoveredIdx(null)}
                />
              );
            })}
          </svg>

          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-2xl font-bold text-[#F4F5F7] tabular-nums">
              {active ? active.count : total}
            </span>
            <span className="max-w-[96px] truncate text-xs text-[#949AA8]">
              {active ? active.label : 'Productos'}
            </span>
          </div>
        </div>
      </div>

      <div className="space-y-2">
        {segments.map((seg) => (
          <div
            key={seg.label}
            onMouseEnter={() => setHoveredIdx(seg.idx)}
            onMouseLeave={() => setHoveredIdx(null)}
            className={`flex cursor-pointer items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5 text-sm transition-colors ${
              hoveredIdx === seg.idx
                ? 'border-[#3D4354] bg-[#242834]'
                : 'border-[#2A2E37] bg-[#1D2028]'
            }`}
          >
            <div className="flex min-w-0 items-center gap-2.5">
              <span
                className="h-3 w-3 shrink-0 rounded-full"
                style={{ backgroundColor: seg.color }}
              />
              <span className="truncate font-medium text-[#F4F5F7]">{seg.label}</span>
            </div>
            <span className="shrink-0 font-mono text-xs text-[#C4C8D4]">
              {seg.count} ({seg.percent}%)
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export interface WarehouseChartItem {
  name: string;
  used: number;
  capacity: number;
}

/** Interactive SVG bar comparison of occupancy across active warehouses. */
export function WarehouseOccupancyChart({ items }: { items: WarehouseChartItem[] }) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const ceiling = Math.max(50, ...items.map((i) => Math.max(i.used, i.capacity)));
  const active = hoveredIdx !== null ? items[hoveredIdx] : items[0];

  if (items.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-[#2E333E] px-4 py-8 text-center text-sm text-[#949AA8]">
        No hay almacenes visibles en la configuración actual.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {active && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#2A2E37] bg-[#20232B] px-3.5 py-2 text-xs sm:text-sm">
          <span className="text-[#949AA8]">
            Almacén: <strong className="font-semibold text-[#F4F5F7]">{active.name}</strong>
          </span>
          <span className="font-mono font-semibold text-blue-400">
            {active.used} ocupados / {active.capacity} cap. (
            {Math.round((active.used / Math.max(active.capacity, 1)) * 100)}%)
          </span>
        </div>
      )}

      <div className="h-52 w-full">
        <svg
          viewBox="0 0 460 190"
          className="h-full w-full overflow-visible"
          role="img"
          aria-label="Ocupación por almacén"
        >
          {[0.33, 0.66, 1].map((step) => {
            const y = 152 - step * 124;
            return (
              <line
                key={step}
                x1="20"
                y1={y}
                x2="444"
                y2={y}
                stroke="#2A2E37"
                strokeDasharray="4 4"
              />
            );
          })}

          {items.map((wh, idx) => {
            const slot = 408 / Math.max(items.length, 1);
            const barW = Math.min(38, slot * 0.34);
            const center = 30 + idx * slot + slot / 2;
            const capH = Math.max(8, (wh.capacity / ceiling) * 124);
            const usedH = Math.max(6, (wh.used / ceiling) * 124);
            const isHovered = hoveredIdx === idx;

            return (
              <g
                key={wh.name}
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                className="cursor-pointer"
              >
                <rect
                  x={center - barW - 3}
                  y={152 - capH}
                  width={barW}
                  height={capH}
                  rx="6"
                  fill="#2C313D"
                />
                <rect
                  x={center + 3}
                  y={152 - usedH}
                  width={barW}
                  height={usedH}
                  rx="6"
                  fill={isHovered ? '#60A5FA' : '#3B82F6'}
                />
                <text
                  x={center}
                  y="176"
                  textAnchor="middle"
                  fill={isHovered ? '#F4F5F7' : '#949AA8'}
                  fontSize="12"
                >
                  {wh.name.length > 16 ? `${wh.name.slice(0, 15)}…` : wh.name}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

/** Interactive SVG area chart available in Plan Profesional for real monthly movement tracking. */
export function ActivityTrendChart({ data }: { data: MonthlyMovementPoint[] }) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  if (data.length === 0) {
    return (
      <div className="flex h-52 items-center justify-center rounded-lg border border-dashed border-[#2A2E37] bg-[#14161B] px-4 text-center text-sm text-[#949AA8]">
        Aún no hay movimientos registrados en la empresa para graficar la tendencia mensual.
      </div>
    );
  }

  const maxMov = Math.max(5, ...data.map((d) => d.movements));
  const ceiling = Math.max(5, Math.ceil(maxMov / 5) * 5);
  const active = hoveredIdx !== null ? data[hoveredIdx] : data[data.length - 1];

  const coords = data.map((point, idx) => {
    const x =
      data.length === 1
        ? 230
        : 34 + (idx / Math.max(data.length - 1, 1)) * 392;
    const y = 148 - (point.movements / ceiling) * 116;
    return { x, y, point };
  });

  const linePath =
    coords.length > 1
      ? coords
          .map((c, idx) => `${idx === 0 ? 'M' : 'L'} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
          .join(' ')
      : '';
  const areaPath =
    coords.length > 1
      ? `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} 148 L ${coords[0].x.toFixed(1)} 148 Z`
      : '';

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#2A2E37] bg-[#20232B] px-3.5 py-2 text-xs sm:text-sm">
        <span className="text-[#949AA8]">
          Mes <strong className="font-semibold text-[#F4F5F7]">{active?.month}</strong> · Registro
          histórico real
        </span>
        <span className="font-mono font-semibold text-violet-300">
          {active?.movements ?? 0} mov.
          {typeof active?.availabilityPct === 'number' ? ` · ${active.availabilityPct}% disp.` : ''}
        </span>
      </div>

      <div className="h-52 w-full">
        <svg
          viewBox="0 0 460 180"
          className="h-full w-full overflow-visible"
          role="img"
          aria-label="Tendencia de movimientos"
        >
          <defs>
            <linearGradient id="clientTrendViolet" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#8B5CF6" stopOpacity="0.34" />
              <stop offset="100%" stopColor="#8B5CF6" stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {[0.33, 0.66, 1].map((step) => {
            const y = 148 - step * 116;
            return (
              <line
                key={step}
                x1="20"
                y1={y}
                x2="444"
                y2={y}
                stroke="#2A2E37"
                strokeDasharray="4 4"
              />
            );
          })}

          {areaPath && <path d={areaPath} fill="url(#clientTrendViolet)" />}
          {linePath && (
            <path
              d={linePath}
              fill="none"
              stroke="#A78BFA"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}

          {coords.map(({ x, y, point }, idx) => {
            const isHovered =
              hoveredIdx === idx || (hoveredIdx === null && idx === coords.length - 1);
            return (
              <g
                key={point.month}
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                className="cursor-pointer"
              >
                <circle
                  cx={x}
                  cy={y}
                  r={isHovered ? 6 : 4}
                  fill={isHovered ? '#F4F5F7' : '#8B5CF6'}
                  stroke="#181A20"
                  strokeWidth="2.5"
                />
                <text
                  x={x}
                  y="170"
                  textAnchor="middle"
                  fill={isHovered ? '#F4F5F7' : '#949AA8'}
                  fontSize="12"
                >
                  {point.month}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
