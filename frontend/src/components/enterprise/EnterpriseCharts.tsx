import { useState } from 'react';
import type { EnterpriseEvolutionPoint } from '@/types/enterpriseDashboard';

export interface MultiWarehouseChartItem {
  code: string;
  name: string;
  region: string;
  used: number;
  available: number;
  capacity: number;
}

/**
 * Interactive multi-warehouse comparison supporting up to 10 corporate locations cleanly
 * in the Shadcn dark-charcoal aesthetic with selective champagne-gold highlights.
 */
export function MultiWarehouseComparisonChart({
  items,
}: {
  items: MultiWarehouseChartItem[];
}) {
  const [hoveredCode, setHoveredCode] = useState<string | null>(null);
  const maxRef = Math.max(50, ...items.map((w) => Math.max(w.used, w.capacity)));

  if (items.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-[#2E333E] px-4 py-8 text-center text-sm text-[#949AA8]">
        No hay almacenes configurados para comparar.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {items.map((wh) => {
        const capPct = Math.max(4, Math.round((wh.capacity / maxRef) * 100));
        const usedPct = Math.round((wh.used / maxRef) * 100);
        const occupancyPct = Math.min(
          100,
          Math.round((wh.used / Math.max(wh.capacity, 1)) * 100),
        );
        const isHovered = hoveredCode === wh.code;

        return (
          <div
            key={wh.code}
            onMouseEnter={() => setHoveredCode(wh.code)}
            onMouseLeave={() => setHoveredCode(null)}
            className={`rounded-lg border px-3.5 py-2.5 transition-colors ${
              isHovered
                ? 'border-[#E5C47A]/45 bg-[#24262E]'
                : 'border-[#2A2E37] bg-[#1D2028]'
            }`}
          >
            <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-sm">
              <div className="flex min-w-0 items-center gap-2">
                <span className="font-mono text-xs font-semibold text-[#E5C47A]">
                  {wh.code}
                </span>
                <span className="truncate font-medium text-[#F4F5F7]">{wh.name}</span>
                <span className="hidden text-xs text-[#949AA8] sm:inline">
                  · {wh.region}
                </span>
              </div>
              <span className="shrink-0 font-mono text-xs text-[#D5DAE4]">
                <strong className="text-[#F4F5F7]">{wh.used}</strong> / {wh.capacity} uds. (
                {occupancyPct}%)
              </span>
            </div>

            <div className="relative h-2 overflow-hidden rounded-full bg-[#252932]">
              <div
                className="h-full rounded-full bg-[#323846] transition-all"
                style={{ width: `${capPct}%` }}
              />
              <div
                className="absolute inset-y-0 left-0 h-full rounded-full bg-gradient-to-r from-[#3B82F6] to-[#E5C47A] transition-all"
                style={{ width: `${Math.max(usedPct, wh.used > 0 ? 3 : 0)}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export interface CategoryValuationItem {
  category: string;
  count: number;
  totalValuePen: number;
}

const penFormatter = new Intl.NumberFormat('es-PE', {
  style: 'currency',
  currency: 'PEN',
  maximumFractionDigits: 0,
});

/** Interactive horizontal bar chart of asset valuation (PEN) computed from live inventory items. */
export function ValuationByCategoryChart({
  items,
}: {
  items: CategoryValuationItem[];
}) {
  const [hovered, setHovered] = useState<string | null>(null);
  const maxVal = Math.max(1, ...items.map((i) => i.totalValuePen));

  if (items.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-[#2E333E] px-4 py-8 text-center text-sm text-[#949AA8]">
        Sin activos valorizados en los filtros actuales.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {items.map((row) => {
        const widthPct = Math.max(4, Math.round((row.totalValuePen / maxVal) * 100));
        const active = hovered === row.category;

        return (
          <div
            key={row.category}
            onMouseEnter={() => setHovered(row.category)}
            onMouseLeave={() => setHovered(null)}
            className={`rounded-lg border px-3.5 py-2.5 transition-colors ${
              active
                ? 'border-[#E5C47A]/45 bg-[#24262E]'
                : 'border-[#2A2E37] bg-[#1D2028]'
            }`}
          >
            <div className="mb-1.5 flex items-center justify-between gap-2 text-sm">
              <span className="font-medium text-[#F4F5F7]">
                {row.category}{' '}
                <span className="text-xs font-normal text-[#949AA8]">
                  ({row.count} uds.)
                </span>
              </span>
              <span className="font-mono text-xs font-semibold text-[#F3DDA8]">
                {penFormatter.format(row.totalValuePen)}
              </span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-[#252932]">
              <div
                className="h-full rounded-full bg-gradient-to-r from-[#3B82F6] to-[#E5C47A]"
                style={{ width: `${widthPct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

/**
 * Real historical evolution chart driven by backend monthly movements and valuation data.
 */
export function EvolutionLineChart({
  data,
}: {
  data: EnterpriseEvolutionPoint[];
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  if (data.length === 0) {
    return (
      <div className="flex h-52 items-center justify-center rounded-lg border border-dashed border-[#2E333E] bg-[#14161B] px-4 text-center text-sm text-[#949AA8]">
        Aún no existe suficiente actividad histórica registrada para graficar la evolución mensual.
      </div>
    );
  }

  const maxMov = Math.max(5, ...data.map((d) => d.movements));
  const ceiling = Math.max(5, Math.ceil(maxMov / 5) * 5);
  const validValuationVals = data
    .map((d) => d.cumulative_value_pen)
    .filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const maxVal = Math.max(1, ...validValuationVals);
  const hasValuation = validValuationVals.some((v) => v > 0);
  const hasAnyReconciled = data.some((point) => Boolean(point.reconciled_legacy));
  const active = hoveredIdx !== null ? data[hoveredIdx] : data[data.length - 1];
  const getValuationState = (point?: EnterpriseEvolutionPoint) => {
    if (!point || point.cumulative_value_pen === null || point.cumulative_value_pen === undefined || point.valuation_source === null || point.valuation_source === undefined) {
      return 'unavailable' as const;
    }
    return point.reconciled_legacy || point.valuation_source === 'reconciled'
      ? ('reconciled' as const)
      : ('verified' as const);
  };
  const activeState = getValuationState(active);
  const activeIsReconciled = activeState === 'reconciled';

  const coords = data.map((point, idx) => {
    const x = data.length === 1 ? 268 : 40 + (idx / Math.max(data.length - 1, 1)) * 456;
    const yMov = 160 - (point.movements / ceiling) * 130;
    const yVal =
      typeof point.cumulative_value_pen === 'number'
        ? 160 - (point.cumulative_value_pen / maxVal) * 130
        : null;
    return { x, yMov, yVal, point };
  });

  const movPath =
    coords.length > 1
      ? coords
          .map((c, idx) => `${idx === 0 ? 'M' : 'L'} ${c.x.toFixed(1)} ${c.yMov.toFixed(1)}`)
          .join(' ')
      : '';
  const valCoords = coords.filter((c): c is typeof c & { yVal: number } => c.yVal !== null);
  const valPath =
    hasValuation && valCoords.length > 1
      ? valCoords
          .map((c, idx) => `${idx === 0 ? 'M' : 'L'} ${c.x.toFixed(1)} ${c.yVal.toFixed(1)}`)
          .join(' ')
      : '';
  const areaPath =
    coords.length > 1
      ? `${movPath} L ${coords[coords.length - 1].x.toFixed(1)} 160 L ${coords[0].x.toFixed(1)} 160 Z`
      : '';

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#2A2E37] bg-[#20232B] px-3.5 py-2 text-xs sm:text-sm">
        <span className="flex items-center gap-2 text-[#949AA8]">
          <span>{hasAnyReconciled ? 'Serie histórica (comprobada + conciliación legada)' : 'Serie histórica comprobada'}</span>
          {active && (
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                activeState === 'unavailable'
                  ? 'border border-slate-500/35 bg-slate-500/12 text-slate-300'
                  : activeIsReconciled
                    ? 'border border-amber-500/35 bg-amber-500/10 text-amber-300'
                    : 'border border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
              }`}
            >
              {activeState === 'unavailable'
                ? 'Sin valoración disponible'
                : activeIsReconciled
                  ? 'Estimado / conciliado'
                  : 'Comprobado'}
            </span>
          )}
        </span>
        <span className="font-mono font-medium text-[#D5DAE4]">
          {active?.month}: <strong className="text-blue-400">{active?.movements} mov.</strong>
          {typeof active?.availability_pct === 'number' && (
            <>
              {' '}
              · <strong className="text-[#F3DDA8]">{active.availability_pct}% disp.</strong>
            </>
          )}
          {typeof active?.cumulative_value_pen === 'number' ? (
            <>
              {' '}
              · <strong className="text-emerald-300">{penFormatter.format(active.cumulative_value_pen)}</strong>
            </>
          ) : (
            active && <span className="ml-2 text-xs text-slate-400">· Valoración no disponible</span>
          )}
          {activeIsReconciled &&
            typeof active?.verified_value_pen === 'number' &&
            typeof active?.reconciled_value_pen === 'number' && (
              <span className="ml-2 text-xs text-amber-300">
                (comprobado {penFormatter.format(active.verified_value_pen)} · estimado legado{' '}
                {penFormatter.format(active.reconciled_value_pen)})
              </span>
            )}
        </span>
      </div>

      <div className="h-52 w-full">
        <svg
          viewBox="0 0 520 192"
          className="h-full w-full overflow-visible"
          role="img"
          aria-label={hasAnyReconciled ? 'Evolución histórica con conciliación legada' : 'Evolución histórica comprobada'}
        >
          <defs>
            <linearGradient id="entShadcnEvolFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#E5C47A" stopOpacity="0.24" />
              <stop offset="100%" stopColor="#3B82F6" stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {[0.33, 0.66, 1].map((step) => {
            const y = 160 - step * 130;
            return (
              <line
                key={step}
                x1="24"
                y1={y}
                x2="508"
                y2={y}
                stroke="#2A2E37"
                strokeDasharray="4 4"
              />
            );
          })}

          {areaPath && <path d={areaPath} fill="url(#entShadcnEvolFill)" />}
          {movPath && (
            <path
              d={movPath}
              fill="none"
              stroke="#60A5FA"
              strokeWidth="2.5"
              strokeLinecap="round"
            />
          )}
          {valPath && (
            <path
              d={valPath}
              fill="none"
              stroke="#E5C47A"
              strokeWidth="2"
              strokeDasharray="5 4"
              strokeLinecap="round"
            />
          )}

          {coords.map(({ x, yMov, point }, idx) => {
            const isHovered =
              hoveredIdx === idx || (hoveredIdx === null && idx === coords.length - 1);
            const ptState = getValuationState(point);
            const ptColor =
              ptState === 'reconciled' ? '#F59E0B' : ptState === 'unavailable' ? '#64748B' : '#60A5FA';
            const ptLabel =
              ptState === 'reconciled'
                ? 'valoración estimada / conciliada'
                : ptState === 'unavailable'
                  ? 'sin valoración disponible'
                  : 'valoración comprobada';
            return (
              <g
                key={point.month}
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                className="cursor-pointer"
              >
                <circle
                  cx={x}
                  cy={yMov}
                  r={isHovered ? 6 : 4}
                  fill={isHovered ? '#F4F5F7' : ptColor}
                  stroke="#181A20"
                  strokeWidth="2.5"
                >
                  <title>{`${point.month}: ${point.movements} mov. (${ptLabel})`}</title>
                </circle>
                <text
                  x={x}
                  y="184"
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
