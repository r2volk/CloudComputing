import { ShieldCheck } from 'lucide-react';
import { ClientCard } from '@/components/client/ClientPrimitives';
import { ClientWorkersSection } from '@/components/client/sections/ClientWorkersSection';
import { ENTERPRISE_PLAN_SPEC } from '@/data/enterpriseDashboardConfig';
import type { ClientPlanSpec } from '@/types/clientDashboard';

interface EnterpriseWorkersSectionProps {
  effectivePlan?: ClientPlanSpec;
  currentUserId: string;
  companyCode?: string;
  isCompanyAdmin: boolean;
  onUsersChanged?: () => void;
  onBackToDashboard: () => void;
  onOpenSubscription: () => void;
}

const ROLE_MATRIX = [
  {
    role: 'Administrador',
    scope: 'Gobierno total de la empresa',
    modules: 'Dashboard, Inventario, Almacenes, Movimientos, Reportes, Trabajadores, Suscripción',
  },
  {
    role: 'Operador',
    scope: 'Operación diaria de stock y sedes',
    modules: 'Dashboard, Inventario, Movimientos, Reportes (sin acceso a equipo ni facturación)',
  },
  {
    role: 'Consulta',
    scope: 'Supervisión y lectura ejecutiva',
    modules: 'Dashboard y Reportes de solo lectura',
  },
];

export function EnterpriseWorkersSection({
  effectivePlan = ENTERPRISE_PLAN_SPEC,
  currentUserId,
  companyCode,
  isCompanyAdmin,
  onUsersChanged,
  onBackToDashboard,
  onOpenSubscription,
}: EnterpriseWorkersSectionProps) {
  return (
    <div className="space-y-6 owner-view-enter">
      {isCompanyAdmin && (
        <ClientCard
          title="Matriz corporativa de roles y permisos"
          subtitle={`Referencia de gobierno empresarial antes de asignar módulos a cada cuenta (hasta ${effectivePlan.maxUsers} usuarios)`}
          executive
          action={<ShieldCheck className="h-5 w-5 text-[#E5C47A]" />}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {ROLE_MATRIX.map((row) => (
              <div
                key={row.role}
                className="space-y-1.5 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-4"
              >
                <p className="text-sm font-semibold text-[#F4F5F7]">{row.role}</p>
                <p className="text-xs font-medium text-[#E5C47A]">{row.scope}</p>
                <p className="text-xs leading-relaxed text-[#949AA8]">{row.modules}</p>
              </div>
            ))}
          </div>
        </ClientCard>
      )}

      {/* Reuses shared workers management wired to /usuarios with server-synced quota */}
      <ClientWorkersSection
        currentUserId={currentUserId}
        companyCode={companyCode}
        isCompanyAdmin={isCompanyAdmin}
        effectivePlan={effectivePlan}
        onUsersChanged={onUsersChanged}
        onBackToDashboard={onBackToDashboard}
        onOpenUpgrade={onOpenSubscription}
      />
    </div>
  );
}
