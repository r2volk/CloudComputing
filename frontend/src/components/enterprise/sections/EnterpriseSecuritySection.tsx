import { useEffect, useState } from 'react';
import {
  DatabaseBackup,
  FileSearch,
  History,
  Info,
  ShieldCheck,
} from 'lucide-react';
import {
  AdminOnlyNotice,
  ClientCard,
} from '@/components/client/ClientPrimitives';
import { apiRequest } from '@/lib/api';
import type { EnterpriseSecurityPayload } from '@/types/enterpriseDashboard';

const dateFormatter = new Intl.DateTimeFormat('es-PE', {
  dateStyle: 'medium',
  timeStyle: 'short',
});

interface EnterpriseSecuritySectionProps {
  isCompanyAdmin: boolean;
  onBackToDashboard: () => void;
}

export function EnterpriseSecuritySection({
  isCompanyAdmin,
  onBackToDashboard,
}: EnterpriseSecuritySectionProps) {
  const [payload, setPayload] = useState<EnterpriseSecurityPayload | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isCompanyAdmin) {
      setLoading(false);
      return;
    }
    setLoading(true);
    void apiRequest<EnterpriseSecurityPayload>('/saas/enterprise/security')
      .then(setPayload)
      .catch(() => setPayload(null))
      .finally(() => setLoading(false));
  }, [isCompanyAdmin]);

  if (!isCompanyAdmin) {
    return (
      <AdminOnlyNotice
        sectionTitle="Seguridad y continuidad"
        reason="La auditoría corporativa y el historial de accesos de la organización están reservados exclusivamente al administrador de la empresa."
        onBackToDashboard={onBackToDashboard}
      />
    );
  }

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Seguridad y continuidad
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Auditoría real de operaciones, historial de accesos propios y estado honesto de respaldos.
        </p>
      </div>

      {/* Isolation + Phase 6 honest backup readiness */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ClientCard
          title="Arquitectura de aislamiento multiempresa"
          subtitle="Entorno aislado independiente por empresa"
          executive
          action={<ShieldCheck className="h-5 w-5 text-[#E5C47A]" />}
        >
          <div className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Modo de aislamiento</p>
              <p className="mt-1 text-base font-semibold text-emerald-300">
                Base de datos dedicada
              </p>
              <p className="mt-0.5 text-xs text-[#7A8191]">
                Empresa: {payload?.company_id || 'Verificada por token'}
              </p>
            </div>
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Eventos de acceso propios</p>
              <p className="mt-1 text-base font-semibold text-[#F4F5F7]">
                {payload ? payload.access_events.length : '—'} registros
              </p>
              <p className="mt-0.5 text-xs text-[#7A8191]">
                Filtrados exclusivamente por empresa
              </p>
            </div>
          </div>
        </ClientCard>

        <ClientCard
          title="Respaldos y recuperación por empresa"
          subtitle="Continuidad verificada exclusivamente para tu organización"
          action={<DatabaseBackup className="h-5 w-5 text-[#E5C47A]" />}
        >
          {payload?.backups.status === 'active' && payload.backups.last_backup ? (
            <div className="space-y-3">
              <div className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
                <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5">
                  <p className="text-xs text-[#949AA8]">Último respaldo de la empresa</p>
                  <p className="mt-1 text-sm font-semibold text-emerald-300">
                    {payload.backups.last_backup.created_at
                      ? dateFormatter.format(new Date(payload.backups.last_backup.created_at))
                      : 'Completado'}
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-[#8B92A2]">
                    {payload.backups.last_backup.backup_id} · Integridad{' '}
                    {payload.backups.last_backup.integrity_status}
                  </p>
                </div>
                <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5">
                  <p className="text-xs text-[#949AA8]">Cobertura propia</p>
                  <p className="mt-1 text-sm font-semibold text-[#F4F5F7]">
                    {(payload.backups.last_backup.size_bytes / 1024).toFixed(1)} KB ·{' '}
                    {payload.backups.last_backup.photos_count} fotos
                  </p>
                  <p className="mt-1 text-[11px] text-[#8B92A2]">
                    {payload.backups.last_recovery_drill
                      ? `DRP ${payload.backups.last_recovery_drill.status === 'passed' ? 'aprobada' : payload.backups.last_recovery_drill.status} (RTO ${payload.backups.last_recovery_drill.rto_observed_seconds.toFixed(2)} s · meta ≤ ${payload.backups.rto_target_minutes ?? 15} min)`
                      : `Objetivos: RTO ≤ ${payload.backups.rto_target_minutes ?? 15} min · RPO ≤ ${payload.backups.rpo_target_minutes ?? 60} min`}
                  </p>
                </div>
              </div>
              <p className="text-xs leading-relaxed text-[#949AA8]">
                {payload.backups.message} Puntos disponibles propios: {payload.backups.snapshots.length}.
              </p>
            </div>
          ) : (
            <div className="flex items-start gap-3 rounded-lg border border-amber-500/35 bg-amber-500/12 p-4 text-sm text-amber-100">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
              <div>
                <p className="font-semibold text-[#F4F5F7]">
                  Respaldos configurados · Sin instantánea registrada aún
                </p>
                <p className="mt-1 text-xs leading-relaxed text-amber-200/90">
                  {payload?.backups.message ||
                    'El estado mostrado corresponde a los respaldos de tu base de datos y fotografías.'}
                </p>
              </div>
            </div>
          )}
        </ClientCard>
      </div>

      {/* Live audit + Own tenant access history */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <ClientCard
          title="Auditoría de operaciones de la empresa"
          subtitle="Movimientos registrados exclusivamente en la base de datos de tu organización"
          className="xl:col-span-7"
          action={<FileSearch className="h-5 w-5 text-[#E5C47A]" />}
        >
          <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
            <table className="w-full min-w-[600px] border-collapse text-left">
              <thead>
                <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                  <th className="px-4 py-3">Fecha</th>
                  <th className="px-4 py-3">Usuario</th>
                  <th className="px-4 py-3">Acción</th>
                  <th className="px-4 py-3">Elemento</th>
                  <th className="px-4 py-3">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#252932] text-sm">
                {loading ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-[#949AA8]">
                      Cargando auditoría real...
                    </td>
                  </tr>
                ) : (payload?.audit_events ?? []).length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-[#949AA8]">
                      Sin eventos operativos registrados todavía.
                    </td>
                  </tr>
                ) : (
                  (payload?.audit_events ?? []).map((ev) => (
                    <tr key={ev.id} className="transition-colors hover:bg-[#1E212A]">
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-[#C4C8D4]">
                        {dateFormatter.format(new Date(ev.fecha))}
                      </td>
                      <td className="px-4 py-3 font-medium text-[#F4F5F7]">{ev.usuario}</td>
                      <td className="px-4 py-3 font-medium text-[#F3DDA8]">{ev.accion}</td>
                      <td className="px-4 py-3 font-mono text-xs text-blue-300">
                        {ev.elemento}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-[#949AA8]">
                        {ev.ip || '—'}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </ClientCard>

        <ClientCard
          title="Historial de accesos propios"
          subtitle="Inicios de sesión y eventos de acceso de esta empresa"
          className="xl:col-span-5"
          action={<History className="h-5 w-5 text-blue-400" />}
        >
          <div className="max-h-[420px] space-y-2.5 overflow-y-auto pr-1">
            {loading ? (
              <p className="py-8 text-center text-sm text-[#949AA8]">Cargando accesos...</p>
            ) : (payload?.access_events ?? []).length === 0 ? (
              <p className="py-8 text-center text-sm text-[#949AA8]">
                Aún no hay eventos de acceso registrados para esta empresa.
              </p>
            ) : (
              (payload?.access_events ?? []).map((ev) => (
                <div
                  key={ev.id}
                  className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#F4F5F7]">{ev.actor || 'Sistema'}</span>
                    <span
                      className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                        ev.result === 'Exitoso'
                          ? 'border-emerald-500/35 bg-emerald-500/12 text-emerald-300'
                          : 'border-amber-500/35 bg-amber-500/12 text-amber-200'
                      }`}
                    >
                      {ev.result}
                    </span>
                  </div>
                  <p className="mt-1 text-[#D5DAE4]">{ev.action}</p>
                  <p className="mt-1 flex justify-between text-[11px] text-[#8B92A2]">
                    <span>{dateFormatter.format(new Date(ev.occurred_at))}</span>
                    <span className="font-mono">{ev.ip || 'IP local'}</span>
                  </p>
                </div>
              ))
            )}
          </div>
        </ClientCard>
      </div>
    </div>
  );
}
