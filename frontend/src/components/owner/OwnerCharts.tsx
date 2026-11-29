import { useState } from 'react';
import type { DemoMonthlyMetric } from '@/types/ownerDashboard';

interface SparklineMiniProps {
  values: number[];
  color?: string;
}

/** Compact Recharts-style SVG sparkline embedded inside KPI cards. */
export function SparklineMini({ values, color = '#3B82F6' }: SparklineMiniProps) {
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = Math.max(1, max - min);

  const points = values
    .map((v, idx) => {
      const x = (idx / (values.length - 1)) * 120;
      const y = 26 - ((v - min) / span) * 20;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');

  return (
    <svg viewBox="0 0 120 30" className="h-7 w-full overflow-visible" aria-hidden="true">
      <polyline
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points}
      />
    </svg>
  );
}

interface RevenueBarChartProps {
  data: DemoMonthlyMetric[];
}

/** Interactive Shadcn-style bar chart showing simulated monthly MRR progression. */
export function RevenueBarChart({ data }: RevenueBarChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (data.length === 0) {
    return (
      <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-[#2A2E37] bg-[#14161B] px-4 text-center text-sm text-[#949AA8]">
        Aún no hay datos históricos suficientes para mostrar ingresos mensuales.
      </div>
    );
  }

  const numericMrr = data
    .map((d) => d.mrrUsd)
    .filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const maxVal = Math.max(...numericMrr, 100);
  const ceiling = Math.ceil(maxVal / 100) * 100;
  const activePoint = hoveredIdx !== null ? data[hoveredIdx] : data[data.length - 1];
  const hasIncompleteMonths = data.some((d) => d.mrrComplete === false || d.mrrUsd === null);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#2A2E37] bg-[#20232B] px-3.5 py-2 text-xs sm:text-sm">
        <span className="text-[#949AA8]">
          Mes seleccionado:{' '}
          <strong className="font-semibold text-[#F4F5F7]">{activePoint?.month}</strong>
        </span>
        {activePoint?.mrrUsd === null ? (
          <span className="font-medium text-amber-300">
            Dato histórico no disponible (registro legado sin importe
            {activePoint.mrrKnownUsd && activePoint.mrrKnownUsd > 0
              ? ` · parcial $${activePoint.mrrKnownUsd.toLocaleString('en-US')} USD`
              : ''}
            )
          </span>
        ) : (
          <span className="font-mono font-semibold text-blue-400">
            ${(activePoint?.mrrUsd ?? 0).toLocaleString('en-US')} USD / mes
          </span>
        )}
      </div>

      {hasIncompleteMonths && (
        <p className="rounded-lg border border-amber-500/25 bg-amber-500/8 px-3 py-2 text-xs text-amber-200/90">
          Los meses cerrados con suscripciones legadas sin importe histórico se marcan como no disponibles para no recalcular ingresos pasados con tarifas actuales.
        </p>
      )}

      {data.length === 1 && (
        <p className="text-xs text-[#949AA8]">
          Solo existe 1 periodo mensual registrado. La evolución comparativa aparecerá al acumular más meses reales.
        </p>
      )}

      <div className="relative h-60 w-full">
        <svg
          viewBox="0 0 540 215"
          className="h-full w-full overflow-visible"
          role="img"
          aria-label="Ingresos mensuales simulados"
        >
          <defs>
            <linearGradient id="shadcnBarBlue" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#60A5FA" />
              <stop offset="100%" stopColor="#2563EB" stopOpacity="0.82" />
            </linearGradient>
            <linearGradient id="shadcnBarActive" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#93C5FD" />
              <stop offset="100%" stopColor="#3B82F6" />
            </linearGradient>
          </defs>

          {[0.25, 0.5, 0.75, 1].map((step) => {
            const y = 176 - step * 148;
            const label = Math.round(ceiling * step);
            return (
              <g key={step}>
                <line
                  x1="48"
                  y1={y}
                  x2="528"
                  y2={y}
                  stroke="#2A2E37"
                  strokeDasharray="4 4"
                />
                <text
                  x="0"
                  y={y + 4}
                  fill="#949AA8"
                  fontSize="12"
                  fontFamily="ui-monospace, monospace"
                >
                  ${label}
                </text>
              </g>
            );
          })}

          {data.map((point, idx) => {
            const slotWidth = 468 / Math.max(data.length, 1);
            const barWidth = Math.min(44, slotWidth * 0.54);
            const x = 56 + idx * slotWidth + (slotWidth - barWidth) / 2;
            const isMissing = point.mrrUsd === null;
            const barValue = isMissing ? 0 : (point.mrrUsd ?? 0);
            const height = isMissing ? 22 : Math.max(10, (barValue / ceiling) * 148);
            const y = 176 - height;
            const isHovered =
              hoveredIdx === idx || (hoveredIdx === null && idx === data.length - 1);

            return (
              <g
                key={point.month}
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                className="cursor-pointer"
              >
                {isHovered && (
                  <rect
                    x={x - 6}
                    y="24"
                    width={barWidth + 12}
                    height="156"
                    rx="8"
                    fill="rgba(255,255,255,0.03)"
                  />
                )}
                <rect
                  x={x}
                  y={y}
                  width={barWidth}
                  height={height}
                  rx="6"
                  fill={
                    isMissing
                      ? '#252932'
                      : isHovered
                        ? 'url(#shadcnBarActive)'
                        : 'url(#shadcnBarBlue)'
                  }
                  stroke={isMissing ? '#F59E0B' : undefined}
                  strokeDasharray={isMissing ? '3 3' : undefined}
                  strokeOpacity={isMissing ? 0.65 : undefined}
                  opacity={hoveredIdx === null || isHovered ? 1 : 0.55}
                />
                <text
                  x={x + barWidth / 2}
                  y="200"
                  textAnchor="middle"
                  fill={isHovered ? '#F4F5F7' : '#949AA8'}
                  fontSize="12"
                  fontWeight={isHovered ? '600' : '400'}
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

interface GrowthAreaChartProps {
  data: DemoMonthlyMetric[];
}

/** Interactive Shadcn-style SVG area chart showing total client company growth. */
export function GrowthAreaChart({ data }: GrowthAreaChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (data.length === 0) {
    return (
      <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-[#2A2E37] bg-[#14161B] px-4 text-center text-sm text-[#949AA8]">
        Aún no hay empresas registradas para graficar crecimiento histórico.
      </div>
    );
  }

  const maxCompanies = Math.max(...data.map((d) => d.companiesTotal), 4);
  const ceiling = Math.ceil(maxCompanies * 1.2);
  const activePoint = hoveredIdx !== null ? data[hoveredIdx] : data[data.length - 1];

  const coords = data.map((point, idx) => {
    const x = data.length === 1 ? 282 : 44 + (idx / Math.max(data.length - 1, 1)) * 476;
    const y = 174 - (point.companiesTotal / ceiling) * 142;
    return { x, y, point };
  });

  const linePath = coords
    .map((c, idx) => `${idx === 0 ? 'M' : 'L'} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
    .join(' ');
  const areaPath =
    coords.length > 1
      ? `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} 174 L ${coords[0].x.toFixed(1)} 174 Z`
      : '';

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#2A2E37] bg-[#20232B] px-3.5 py-2 text-xs sm:text-sm">
        <span className="text-[#949AA8]">
          Corte <strong className="font-semibold text-[#F4F5F7]">{activePoint?.month}</strong>
        </span>
        <span className="font-mono font-semibold text-violet-300">
          {activePoint?.companiesTotal} empresas (+{activePoint?.newCompanies} nuevas)
        </span>
      </div>

      {data.length === 1 && (
        <p className="text-xs text-[#949AA8]">
          Histórico inicial: se muestra el primer periodo registrado sin extrapolar meses pasados.
        </p>
      )}

      <div className="relative h-60 w-full">
        <svg
          viewBox="0 0 540 215"
          className="h-full w-full overflow-visible"
          role="img"
          aria-label="Crecimiento de empresas clientes"
        >
          <defs>
            <linearGradient id="shadcnAreaViolet" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#8B5CF6" stopOpacity="0.34" />
              <stop offset="100%" stopColor="#8B5CF6" stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {[0.33, 0.66, 1].map((step) => {
            const y = 174 - step * 142;
            const val = Math.round(ceiling * step);
            return (
              <g key={step}>
                <line
                  x1="36"
                  y1={y}
                  x2="528"
                  y2={y}
                  stroke="#2A2E37"
                  strokeDasharray="4 4"
                />
                <text
                  x="0"
                  y={y + 4}
                  fill="#949AA8"
                  fontSize="12"
                  fontFamily="ui-monospace, monospace"
                >
                  {val}
                </text>
              </g>
            );
          })}

          {areaPath && <path d={areaPath} fill="url(#shadcnAreaViolet)" />}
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
            const active =
              hoveredIdx === idx || (hoveredIdx === null && idx === coords.length - 1);
            return (
              <g
                key={point.month}
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                className="cursor-pointer"
              >
                {active && (
                  <line
                    x1={x}
                    y1="26"
                    x2={x}
                    y2="174"
                    stroke="#4C5366"
                    strokeDasharray="3 3"
                  />
                )}
                <circle
                  cx={x}
                  cy={y}
                  r={active ? 6 : 4}
                  fill={active ? '#F4F5F7' : '#8B5CF6'}
                  stroke="#181A20"
                  strokeWidth="2.5"
                />
                <text
                  x={x}
                  y="200"
                  textAnchor="middle"
                  fill={active ? '#F4F5F7' : '#949AA8'}
                  fontSize="12"
                  fontWeight={active ? '600' : '400'}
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

interface DualAnalyticsChartProps {
  data: DemoMonthlyMetric[];
  mrrUsd: number;
  arrUsd: number;
}

/**
 * Interactive Shadcn Website-Analytics/CRM-inspired tabbed chart card allowing
 * instant toggle between simulated MRR revenue and client acquisition growth.
 */
export function DualAnalyticsChart({ data, mrrUsd, arrUsd }: DualAnalyticsChartProps) {
  const [tab, setTab] = useState<'revenue' | 'growth'>('revenue');
  const newLast6m = data.reduce((sum, item) => sum + item.newCompanies, 0);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold tracking-tight text-[#F4F5F7]">
            Rendimiento comercial de Stockvia
          </h2>
          <p className="mt-0.5 text-sm text-[#949AA8]">
            Evolución de ingresos recurrentes simulados y cartera de clientes
          </p>
        </div>

        <div className="inline-flex items-center rounded-lg border border-[#2A2E37] bg-[#14161B] p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => setTab('revenue')}
            className={`cursor-pointer rounded-md px-3 py-1.5 transition-colors ${
              tab === 'revenue'
                ? 'bg-[#262A35] text-white shadow-xs'
                : 'text-[#949AA8] hover:text-white'
            }`}
          >
            Ingresos MRR
          </button>
          <button
            type="button"
            onClick={() => setTab('growth')}
            className={`cursor-pointer rounded-md px-3 py-1.5 transition-colors ${
              tab === 'growth'
                ? 'bg-[#262A35] text-white shadow-xs'
                : 'text-[#949AA8] hover:text-white'
            }`}
          >
            Crecimiento empresas
          </button>
        </div>
      </div>

      {tab === 'revenue' ? <RevenueBarChart data={data} /> : <GrowthAreaChart data={data} />}

      <div className="grid grid-cols-1 gap-3 border-t border-[#272A32] pt-4 sm:grid-cols-3">
        <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] px-4 py-3">
          <p className="text-xs text-[#949AA8]">MRR actual simulado</p>
          <p className="mt-1 text-lg font-semibold text-[#F4F5F7] tabular-nums">
            ${mrrUsd.toLocaleString('en-US')} USD
          </p>
        </div>
        <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] px-4 py-3">
          <p className="text-xs text-[#949AA8]">ARR proyectado (12m)</p>
          <p className="mt-1 text-lg font-semibold text-blue-300 tabular-nums">
            ${arrUsd.toLocaleString('en-US')} USD
          </p>
        </div>
        <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] px-4 py-3">
          <p className="text-xs text-[#949AA8]">Altas registradas</p>
          <p className="mt-1 text-lg font-semibold text-emerald-300 tabular-nums">
            +{newLast6m} empresas
          </p>
        </div>
      </div>
    </div>
  );
}

export interface PlanSliceItem {
  label: string;
  count: number;
  revenueUsd: number;
  color: string;
}

interface PlanDonutChartProps {
  items: PlanSliceItem[];
}

/** Interactive SVG donut chart showing client distribution & active MRR per SaaS plan. */
export function PlanDonutChart({ items }: PlanDonutChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const total = items.reduce((acc, item) => acc + item.count, 0);
  const radius = 58;
  const circumference = 2 * Math.PI * radius;

  let offsetAccumulator = 0;
  const segments = items.map((item, idx) => {
    const ratio = total > 0 ? item.count / total : 0;
    const dash = ratio * circumference;
    const offset = -offsetAccumulator;
    offsetAccumulator += dash;
    return { ...item, idx, dash, offset, percent: Math.round(ratio * 100) };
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
            aria-label="Distribución de clientes por plan"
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
            <span className="text-xs text-[#949AA8]">
              {active ? active.label : 'Empresas'}
            </span>
          </div>
        </div>
      </div>

      <div className="space-y-2.5">
        {segments.map((seg) => (
          <div
            key={seg.label}
            onMouseEnter={() => setHoveredIdx(seg.idx)}
            onMouseLeave={() => setHoveredIdx(null)}
            className={`flex cursor-pointer items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5 transition-colors ${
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
              <span className="truncate text-sm font-medium text-[#F4F5F7]">
                {seg.label}
              </span>
            </div>
            <div className="shrink-0 text-right">
              <span className="text-sm font-semibold text-[#F4F5F7] tabular-nums">
                {seg.count}
              </span>
              <span className="ml-1.5 text-xs text-[#949AA8] tabular-nums">
                ({seg.percent}%) · ${seg.revenueUsd}/m
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
