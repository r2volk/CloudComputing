import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  BellRing,
  CheckCircle2,
  Info,
  ShieldAlert,
} from 'lucide-react';
import { ClientCard } from '@/components/client/ClientPrimitives';
import type {
  AlertCategory,
  AlertSeverity,
  EnterpriseAlertItem,
} from '@/types/enterpriseDashboard';

interface EnterpriseAlertsSectionProps {
  alerts: EnterpriseAlertItem[];
  loading?: boolean;
  onToggleAlertRead: (alertId: string, nextRead: boolean) => Promise<void>;
  onNavigate: (route: string) => void;
}

export function EnterpriseAlertsSection({
  alerts,
  loading = false,
  onToggleAlertRead,
  onNavigate,
}: EnterpriseAlertsSectionProps) {
  const [severityFilter, setSeverityFilter] = useState<'Todas' | AlertSeverity>('Todas');
  const [categoryFilter, setCategoryFilter] = useState<'Todas' | AlertCategory>('Todas');
  const [updatingId, setUpdatingId] = useState('');

  const visibleAlerts = useMemo(
    () =>
      alerts.filter((a) => {
        if (severityFilter !== 'Todas' && a.severity !== severityFilter) return false;
        if (categoryFilter !== 'Todas' && a.category !== categoryFilter) return false;
        return true;
      }),
    [alerts, severityFilter, categoryFilter],
  );

  const handleToggle = async (alert: EnterpriseAlertItem) => {
    setUpdatingId(alert.id);
    try {
      await onToggleAlertRead(alert.id, !alert.is_read);
    } finally {
      setUpdatingId('');
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Centro de alertas operativas
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Monitoreo en tiempo real de incidencias técnicas, cuotas de plan, capacidad por sede y vencimientos.
        </p>
      </div>

      <ClientCard
        title="Reglas activas sobre datos reales"
        executive
        action={<BellRing className="h-5 w-5 text-[#E5C47A]" />}
      >
        {/* Filter controls */}
        <div className="mb-5 flex flex-wrap items-center gap-3">
          <div className="inline-flex items-center gap-1 rounded-lg border border-[#2A2E37] bg-[#14161B] p-1 text-xs font-medium">
            {(['Todas', 'Crítica', 'Atención', 'Informativa'] as const).map((sev) => (
              <button
                key={sev}
                type="button"
                onClick={() => setSeverityFilter(sev)}
                className={`cursor-pointer rounded-md px-3 py-1.5 transition-colors ${
                  severityFilter === sev
                    ? 'bg-[#262A35] text-white'
                    : 'text-[#949AA8] hover:text-white'
                }`}
              >
                {sev}
              </button>
            ))}
          </div>

          <select
            aria-label="Filtrar por categoría de alerta"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value as 'Todas' | AlertCategory)}
            className="h-9 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-xs text-[#F4F5F7]"
          >
            <option value="Todas">Todas las categorías</option>
            <option value="Incidencias">Incidencias</option>
            <option value="Capacidad">Capacidad</option>
            <option value="Suscripción">Suscripción</option>
            <option value="Operativa">Operativa</option>
          </select>
        </div>

        <div className="space-y-3">
          {loading && alerts.length === 0 ? (
            <p className="py-8 text-center text-sm text-[#949AA8]">Evaluando reglas operativas...</p>
          ) : (
            visibleAlerts.map((alert) => {
              const isReviewed = alert.is_read;
              const toneClass =
                alert.severity === 'Crítica'
                  ? 'border-rose-500/35 bg-rose-500/10'
                  : alert.severity === 'Atención'
                    ? 'border-amber-500/35 bg-amber-500/10'
                    : 'border-emerald-500/30 bg-emerald-500/10';
              const badgeClass =
                alert.severity === 'Crítica'
                  ? 'border-rose-500/40 bg-rose-500/15 text-rose-200'
                  : alert.severity === 'Atención'
                    ? 'border-amber-500/40 bg-amber-500/15 text-amber-200'
                    : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200';
              const Icon =
                alert.severity === 'Crítica'
                  ? ShieldAlert
                  : alert.severity === 'Atención'
                    ? AlertTriangle
                    : Info;

              return (
                <article
                  key={alert.id}
                  className={`rounded-xl border p-4 transition-opacity sm:p-5 ${toneClass} ${
                    isReviewed ? 'opacity-60' : ''
                  }`}
                >
                  <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                    <div className="flex items-start gap-3">
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#2E333E] bg-[#1B1E26] text-[#F4F5F7]">
                        <Icon className="h-4 w-4" />
                      </div>
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded-md border px-2.5 py-0.5 text-xs font-medium ${badgeClass}`}
                          >
                            {alert.severity}
                          </span>
                          <span className="rounded-md border border-[#323744] bg-[#20232B] px-2.5 py-0.5 text-xs text-[#D5DAE4]">
                            {alert.category}
                          </span>
                          {isReviewed && alert.read_by && (
                            <span className="rounded-md border border-emerald-500/35 bg-emerald-500/12 px-2.5 py-0.5 text-xs text-emerald-300">
                              Leída por {alert.read_by}
                            </span>
                          )}
                        </div>
                        <h3 className="mt-2 text-base font-semibold text-[#F4F5F7]">
                          {alert.title}
                        </h3>
                        <p className="mt-1 text-sm leading-relaxed text-[#D5DAE4]">
                          {alert.detail}
                        </p>
                      </div>
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={updatingId === alert.id}
                        onClick={() => void handleToggle(alert)}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#20232B] px-3 py-1.5 text-xs font-medium text-[#E2E5EC] hover:text-white disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {isReviewed ? 'Marcar no leída' : 'Marcar como leída'}
                      </button>
                      {alert.action_route && alert.action_label && (
                        <button
                          type="button"
                          onClick={() => onNavigate(alert.action_route!)}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#F4F5F7] px-3.5 py-1.5 text-xs font-semibold text-[#111216] hover:bg-white"
                        >
                          {alert.action_label}
                          <ArrowRight className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                </article>
              );
            })
          )}
        </div>
      </ClientCard>
    </div>
  );
}
