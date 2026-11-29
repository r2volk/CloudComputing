import { useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Database,
  DatabaseBackup,
  FileSearch,
  Lock,
  Play,
  Server,
  ShieldCheck,
} from 'lucide-react';
import { OwnerCard } from '@/components/owner/OwnerPrimitives';
import type {
  DemoAccessAttempt,
  DemoAdminAudit,
  OwnerBackupOverview,
  OwnerRuntimeStatus,
} from '@/types/ownerDashboard';

interface SecuritySectionProps {
  accessLogs: DemoAccessAttempt[];
  auditLogs: DemoAdminAudit[];
  runtimeStatus: OwnerRuntimeStatus | null;
  backups: OwnerBackupOverview | null;
  busyBackup?: boolean;
  onRunBackup?: () => Promise<void>;
  onVerifyBackup?: (backupId: string) => Promise<void>;
}

const dateFormatter = new Intl.DateTimeFormat('es-PE', {
  dateStyle: 'medium',
  timeStyle: 'short',
});

function formatBytes(bytes: number | undefined): string {
  const val = Number(bytes || 0);
  if (val < 1024) return `${val} B`;
  if (val < 1024 * 1024) return `${(val / 1024).toFixed(1)} KB`;
  return `${(val / (1024 * 1024)).toFixed(2)} MB`;
}

export function SecuritySection({
  accessLogs,
  auditLogs,
  runtimeStatus,
  backups,
  busyBackup = false,
  onRunBackup,
  onVerifyBackup,
}: SecuritySectionProps) {
  const [resultFilter, setResultFilter] = useState<string>('Todos');

  const filteredAccess = accessLogs.filter((entry) =>
    resultFilter === 'Todos' ? true : entry.result === resultFilter,
  );

  const statusTiles = [
    {
      id: 'api',
      name: 'API Multiempresa FastAPI',
      status: runtimeStatus?.apiStatus || 'Operativo',
      metaLabel: 'Sesión verificada en vivo',
      icon: Server,
    },
    {
      id: 'db',
      name: 'Catálogo central de Stockvia',
      status: runtimeStatus?.databaseConnected ? 'Conectado' : 'Sin conexión',
      metaLabel: runtimeStatus?.databaseBackend || 'Base de datos local',
      icon: Database,
    },
    {
      id: 'tenants',
      name: 'Entornos aislados',
      status: `${runtimeStatus?.tenantsReachable ?? 0} / ${runtimeStatus?.companiesTotal ?? 0}`,
      metaLabel: 'Bases de empresas accesibles',
      icon: Activity,
    },
    {
      id: 'audit',
      name: 'Eventos auditados',
      status: String(runtimeStatus?.eventsCount ?? 0),
      metaLabel: 'Registros reales almacenados',
      icon: ShieldCheck,
    },
  ];

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Seguridad y auditoría
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Eventos reales de autenticación, auditoría administrativa del catálogo y estado verificable del entorno.
        </p>
      </div>

      {/* Verifiable runtime status 4-column Bento */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {statusTiles.map((tile) => {
          const Icon = tile.icon;
          return (
            <div
              key={tile.id}
              className="space-y-3 rounded-xl border border-[#2A2E37] bg-[#181A20] p-5"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#2E333E] bg-[#22252E] text-blue-400">
                    <Icon className="h-4 w-4" />
                  </span>
                  <p className="text-sm font-semibold text-[#F4F5F7]">{tile.name}</p>
                </div>
                <span className="shrink-0 rounded-md border border-emerald-500/30 bg-emerald-500/12 px-2 py-0.5 text-xs font-medium text-emerald-300">
                  {tile.status}
                </span>
              </div>
              <p className="text-xs text-[#949AA8]">{tile.metaLabel}</p>
            </div>
          );
        })}
      </div>

      {/* Access logs + Admin audit */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <OwnerCard
          title="Historial de accesos e intentos de inicio de sesión"
          subtitle="Intentos reales registrados desde el inicio de sesión de administradores de plataforma y empresas"
          className="xl:col-span-8"
          action={
            <div className="inline-flex flex-wrap items-center gap-1 rounded-lg border border-[#2A2E37] bg-[#14161B] p-1 text-xs font-medium">
              {['Todos', 'Exitoso', 'Bloqueado', 'Contraseña inválida'].map((filter) => (
                <button
                  key={filter}
                  type="button"
                  onClick={() => setResultFilter(filter)}
                  className={`cursor-pointer rounded-md px-2.5 py-1 transition-colors ${
                    resultFilter === filter
                      ? 'bg-[#262A35] text-white'
                      : 'text-[#949AA8] hover:text-white'
                  }`}
                >
                  {filter}
                </button>
              ))}
            </div>
          }
        >
          <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
            <table className="w-full min-w-[640px] border-collapse text-left">
              <thead>
                <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                  <th className="px-4 py-3">Usuario</th>
                  <th className="px-4 py-3">Entorno</th>
                  <th className="px-4 py-3">IP / Dispositivo</th>
                  <th className="px-4 py-3">Resultado</th>
                  <th className="px-4 py-3 text-right">Momento</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#252932] text-sm">
                {filteredAccess.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center text-sm text-[#949AA8]">
                      Aún no se registran intentos de inicio de sesión para mostrar.
                    </td>
                  </tr>
                ) : (
                  filteredAccess.map((log) => {
                    const badgeStyle =
                      log.result === 'Exitoso'
                        ? 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300'
                        : log.result === 'Bloqueado'
                          ? 'border-rose-500/30 bg-rose-500/12 text-rose-300'
                          : 'border-amber-500/30 bg-amber-500/12 text-amber-300';
                    return (
                      <tr key={log.id} className="hover:bg-[#1E212A]">
                        <td className="px-4 py-3.5">
                          <p className="font-mono font-medium text-[#F4F5F7]">{log.actor}</p>
                          <p className="text-xs text-blue-400">{log.companyCode}</p>
                        </td>
                        <td className="px-4 py-3.5 text-[#C4C8D4]">{log.scope}</td>
                        <td className="px-4 py-3.5">
                          <p className="font-mono text-xs text-[#E2E5EC]">{log.ip}</p>
                          <p className="max-w-[240px] truncate text-xs text-[#949AA8]">
                            {log.location}
                          </p>
                        </td>
                        <td className="px-4 py-3.5">
                          <span
                            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-0.5 text-xs font-medium ${badgeStyle}`}
                          >
                            <Lock className="h-3 w-3" />
                            {log.result}
                          </span>
                        </td>
                        <td className="px-4 py-3.5 text-right text-xs text-[#949AA8]">
                          {log.timestamp}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </OwnerCard>

        <OwnerCard
          title="Auditoría administrativa"
          subtitle="Bitácora real de cambios ejecutados en el catálogo de Stockvia"
          className="xl:col-span-4"
          action={<FileSearch className="h-4 w-4 text-blue-400" />}
        >
          {auditLogs.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[#2A2E37] bg-[#14161B] px-4 py-10 text-center text-sm text-[#949AA8]">
              Aún no se registran eventos administrativos.
            </div>
          ) : (
            <ul className="space-y-3">
              {auditLogs.map((item) => (
                <li
                  key={item.id}
                  className="space-y-1.5 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1 rounded-md border border-[#323744] bg-[#252932] px-2 py-0.5 text-xs font-medium text-blue-300">
                      <ShieldCheck className="h-3.5 w-3.5" />
                      {item.category}
                    </span>
                    <span className="text-xs text-[#949AA8]">{item.timestamp}</span>
                  </div>
                  <p className="text-sm font-medium text-[#F4F5F7]">{item.action}</p>
                  {item.detail && <p className="text-xs text-[#B4BAC6]">{item.detail}</p>}
                  <p className="font-mono text-xs text-[#949AA8]">
                    Objetivo: {item.target} · Actor: {item.actor}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </OwnerCard>
      </div>

      {/* Real backup and DRP status without destructive actions in UI */}
      <OwnerCard
        title="Respaldos y continuidad operativa"
        subtitle="Copias coherentes MySQL + fotografías con verificación SHA-256 y política de retención"
        action={
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1 text-xs font-medium ${
                backups?.lastSuccessfulBackup?.integrityStatus === 'verified'
                  ? 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300'
                  : 'border-[#323744] bg-[#22252E] text-[#C4C8D4]'
              }`}
            >
              <DatabaseBackup className="h-3.5 w-3.5 text-blue-400" />
              {backups?.lastSuccessfulBackup
                ? backups.lastSuccessfulBackup.integrityStatus === 'verified'
                  ? 'Último respaldo verificado'
                  : 'Respaldo registrado'
                : 'Sin respaldos ejecutados'}
            </span>
            {onRunBackup && (
              <button
                type="button"
                disabled={busyBackup}
                onClick={() => void onRunBackup()}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-blue-500/40 bg-blue-500/15 px-3 py-1 text-xs font-medium text-blue-200 transition-colors hover:bg-blue-500/25 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Play className="h-3 w-3" />
                {busyBackup ? 'Respaldando...' : 'Ejecutar respaldo'}
              </button>
            )}
          </div>
        }
      >
        <div className="space-y-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Último respaldo exitoso</p>
              <p className="mt-1 text-sm font-semibold text-[#F4F5F7]">
                {backups?.lastSuccessfulBackup?.startedAt
                  ? dateFormatter.format(new Date(backups.lastSuccessfulBackup.startedAt))
                  : 'Pendiente de ejecución'}
              </p>
              <p className="mt-1 font-mono text-[11px] text-[#8B92A2]">
                {backups?.lastSuccessfulBackup
                  ? `${backups.lastSuccessfulBackup.id} · ${backups.lastSuccessfulBackup.triggerType}`
                  : 'Ejecuta backup_cli o el botón superior'}
              </p>
            </div>

            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Tamaño y duración</p>
              <p className="mt-1 text-sm font-semibold text-[#F4F5F7]">
                {backups?.lastSuccessfulBackup
                  ? `${formatBytes(backups.lastSuccessfulBackup.totalSizeBytes)} · ${backups.lastSuccessfulBackup.durationSeconds.toFixed(2)} s`
                  : '—'}
              </p>
              <p className="mt-1 text-[11px] text-[#8B92A2]">
                {backups?.lastSuccessfulBackup
                  ? `${backups.lastSuccessfulBackup.databasesCount} bases · ${backups.lastSuccessfulBackup.photosCount} fotos`
                  : 'Incluye catálogo, tenants y fotos'}
              </p>
            </div>

            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Integridad SHA-256 y retención</p>
              <p className="mt-1 text-sm font-semibold text-emerald-300">
                {backups?.lastSuccessfulBackup
                  ? backups.lastSuccessfulBackup.integrityStatus === 'verified'
                    ? 'SHA-256 verificado'
                    : backups.lastSuccessfulBackup.integrityStatus
                  : 'Sin verificar'}
              </p>
              <p className="mt-1 font-mono text-[11px] text-[#8B92A2]">
                {backups?.lastSuccessfulBackup?.manifestSha256
                  ? `${backups.lastSuccessfulBackup.manifestSha256.slice(0, 14)}… · Retiene ${backups.retentionPolicy.keepCount} / ${backups.retentionPolicy.keepDays}d`
                  : `Política: ${backups?.retentionPolicy.keepCount ?? 14} copias / ${backups?.retentionPolicy.keepDays ?? 30} días`}
              </p>
            </div>

            <div className="rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4">
              <p className="text-xs text-[#949AA8]">Última prueba de recuperación (DRP)</p>
              <p className="mt-1 text-sm font-semibold text-[#F4F5F7]">
                {backups?.lastRecoveryDrill
                  ? `${backups.lastRecoveryDrill.status === 'passed' ? 'Aprobada' : backups.lastRecoveryDrill.status} · RTO ${backups.lastRecoveryDrill.rtoObservedSeconds.toFixed(2)} s`
                  : 'Sin prueba registrada'}
              </p>
              <p className="mt-1 text-[11px] text-[#8B92A2]">
                {backups?.lastRecoveryDrill
                  ? `Meta RTO ≤ ${backups.lastRecoveryDrill.rtoTargetMinutes} min · RPO ≤ ${backups.lastRecoveryDrill.rpoTargetMinutes} min (${backups.lastRecoveryDrill.rpoObservedLostRecords} pérdida en prueba)`
                  : `Objetivos: RTO ≤ ${backups?.rtoTargetMinutes ?? 15} min · RPO ≤ ${backups?.rpoTargetMinutes ?? 60} min`}
              </p>
            </div>
          </div>

          <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
            <table className="w-full min-w-[680px] border-collapse text-left">
              <thead>
                <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                  <th className="px-4 py-3">Respaldo</th>
                  <th className="px-4 py-3">Fecha UTC / Local</th>
                  <th className="px-4 py-3">Cobertura</th>
                  <th className="px-4 py-3">Tamaño / Tiempo</th>
                  <th className="px-4 py-3">Integridad</th>
                  <th className="px-4 py-3 text-right">Control</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#252932] text-xs">
                {(backups?.history ?? []).length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-sm text-[#949AA8]">
                      Aún no existen respaldos registrados. Ejecuta un respaldo manual o programado con backup_cli.
                    </td>
                  </tr>
                ) : (
                  (backups?.history ?? []).slice(0, 8).map((run) => (
                    <tr key={run.id} className="hover:bg-[#1E212A]">
                      <td className="px-4 py-3 font-mono text-[#F4F5F7]">
                        <p>{run.id}</p>
                        <p className="text-[11px] text-[#8B92A2]">
                          {run.triggerType} · {run.actor}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-[#C4C8D4]">
                        {run.startedAt ? dateFormatter.format(new Date(run.startedAt)) : '—'}
                      </td>
                      <td className="px-4 py-3 text-[#C4C8D4]">
                        {run.databasesCount} bases · {run.photosCount} fotos
                      </td>
                      <td className="px-4 py-3 text-[#C4C8D4]">
                        {formatBytes(run.totalSizeBytes)} · {run.durationSeconds.toFixed(2)} s
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium ${
                            run.integrityStatus === 'verified'
                              ? 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300'
                              : run.integrityStatus === 'failed' || run.integrityStatus === 'invalid'
                                ? 'border-rose-500/30 bg-rose-500/12 text-rose-300'
                                : 'border-amber-500/30 bg-amber-500/12 text-amber-200'
                          }`}
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          {run.integrityStatus}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right">
                        {run.status === 'completed' && onVerifyBackup ? (
                          <button
                            type="button"
                            disabled={busyBackup}
                            onClick={() => void onVerifyBackup(run.id)}
                            className="cursor-pointer rounded border border-[#323744] bg-[#22252E] px-2.5 py-1 text-[11px] text-[#E2E5EC] hover:bg-[#2B2F3B] disabled:opacity-50"
                          >
                            Verificar SHA-256
                          </button>
                        ) : (
                          <span className="text-[#8B92A2]">{run.status}</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="rounded-lg border border-dashed border-[#2A2E37] bg-[#14161B] px-4 py-3 text-xs leading-relaxed text-[#949AA8]">
            Política de seguridad operativa: {backups?.restorePolicy || 'Las restauraciones no se ejecutan desde la web; requieren CLI administrativa controlada sobre entorno aislado o ventana autorizada.'}
          </div>
        </div>
      </OwnerCard>
    </div>
  );
}
