import { useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  Building2,
  CheckCircle2,
  Clock,
  Edit3,
  PauseCircle,
  PlayCircle,
  Plus,
  Search,
} from 'lucide-react';
import { OwnerModal } from '@/components/owner/OwnerModal';
import {
  AvatarInitials,
  CompanyStatusBadge,
  KpiTile,
  OwnerCard,
  PlanBadge,
} from '@/components/owner/OwnerPrimitives';
import type {
  ContactInquiryStatus,
  DemoCompany,
  DemoPlanConfig,
  OwnerContactInquiry,
  PlanId,
} from '@/types/ownerDashboard';

interface CompaniesSectionProps {
  companies: DemoCompany[];
  plans: DemoPlanConfig[];
  contactInquiries?: OwnerContactInquiry[];
  externalSearchQuery?: string;
  createSignal?: number;
  busyCompanyId?: string | null;
  onCreateCompany: (payload: {
    name: string;
    code: string;
    adminName: string;
    adminUsername: string;
    adminEmail: string;
    adminPassword: string;
    planId: PlanId;
    status: 'Activa' | 'Suspendida';
  }) => Promise<void>;
  onUpdateCompany: (
    companyId: string,
    payload: {
      name: string;
      adminName: string;
      adminEmail: string;
      planId: PlanId;
      status: 'Activa' | 'Suspendida';
    },
  ) => Promise<void>;
  onToggleCompanyStatus: (company: DemoCompany) => Promise<void>;
  onUpdateContactInquiryStatus?: (inquiryId: number, status: ContactInquiryStatus) => Promise<void>;
}

interface CompanyFormState {
  name: string;
  code: string;
  adminName: string;
  adminUsername: string;
  adminEmail: string;
  adminPassword: string;
  planId: PlanId;
  status: 'Activa' | 'Suspendida';
}

const EMPTY_FORM: CompanyFormState = {
  name: '',
  code: '',
  adminName: '',
  adminUsername: '',
  adminEmail: '',
  adminPassword: '',
  planId: 'basic',
  status: 'Activa',
};

function QuotaBar({ used, limit, label }: { used: number; limit: number; label: string }) {
  const ratio = Math.min(100, Math.round((used / Math.max(limit, 1)) * 100));
  const barTone =
    ratio >= 90 ? 'bg-amber-400' : ratio >= 70 ? 'bg-blue-400' : 'bg-emerald-500';

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-[#949AA8]">{label}</span>
        <span className="font-mono text-[#E2E5EC]">
          {used.toLocaleString('en-US')}/{limit.toLocaleString('en-US')}
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-[#252932]">
        <div className={`h-full rounded-full ${barTone}`} style={{ width: `${ratio}%` }} />
      </div>
    </div>
  );
}

export function CompaniesSection({
  companies,
  plans,
  contactInquiries = [],
  externalSearchQuery = '',
  createSignal = 0,
  busyCompanyId = null,
  onCreateCompany,
  onUpdateCompany,
  onToggleCompanyStatus,
  onUpdateContactInquiryStatus,
}: CompaniesSectionProps) {
  const [query, setQuery] = useState(externalSearchQuery);
  const [statusFilter, setStatusFilter] = useState<string>('Todas');
  const [planFilter, setPlanFilter] = useState<string>('Todos');

  const [modalOpen, setModalOpen] = useState(false);
  const [editingCompany, setEditingCompany] = useState<DemoCompany | null>(null);
  const [form, setForm] = useState<CompanyFormState>(EMPTY_FORM);
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setQuery(externalSearchQuery);
  }, [externalSearchQuery]);

  useEffect(() => {
    if (createSignal > 0) {
      setEditingCompany(null);
      setForm(EMPTY_FORM);
      setFormError('');
      setModalOpen(true);
    }
  }, [createSignal]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return companies.filter((company) => {
      if (statusFilter !== 'Todas' && company.status !== statusFilter) return false;
      if (planFilter !== 'Todos' && company.planId !== planFilter) return false;
      if (!q) return true;
      return (
        company.name.toLowerCase().includes(q) ||
        company.code.toLowerCase().includes(q) ||
        company.adminName.toLowerCase().includes(q) ||
        company.adminEmail.toLowerCase().includes(q)
      );
    });
  }, [companies, query, statusFilter, planFilter]);

  const openCreateModal = () => {
    setEditingCompany(null);
    setForm(EMPTY_FORM);
    setFormError('');
    setModalOpen(true);
  };

  const openEditModal = (company: DemoCompany) => {
    setEditingCompany(company);
    setForm({
      name: company.name,
      code: company.code,
      adminName: company.adminName,
      adminUsername: company.adminUsername || '',
      adminEmail: company.adminEmail,
      adminPassword: '',
      planId: company.planId,
      status: company.status === 'Suspendida' ? 'Suspendida' : 'Activa',
    });
    setFormError('');
    setModalOpen(true);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (saving) return;
    const cleanCode = form.code.trim().toLowerCase().replace(/[^a-z0-9-]/g, '');
    if (!form.name.trim() || !cleanCode || !form.adminName.trim() || !form.adminEmail.trim()) {
      setFormError('Completa todos los campos obligatorios de la empresa.');
      return;
    }

    if (!editingCompany) {
      if (!/^[a-z][a-z0-9-]{1,39}$/.test(cleanCode)) {
        setFormError(
          'El código identificador debe iniciar con una letra y usar solo minúsculas, números o guiones (mínimo 2 caracteres).',
        );
        return;
      }
      const cleanUser = form.adminUsername.trim().toLowerCase();
      if (!/^[a-z0-9._-]{3,80}$/.test(cleanUser)) {
        setFormError(
          'El usuario administrador debe tener entre 3 y 80 caracteres válidos en minúsculas (sin espacios ni "/").',
        );
        return;
      }
      if (form.adminPassword.trim().length < 12) {
        setFormError('La contraseña inicial del administrador debe tener al menos 12 caracteres.');
        return;
      }
    }

    setFormError('');
    setSaving(true);
    try {
      if (editingCompany) {
        await onUpdateCompany(editingCompany.id, {
          name: form.name.trim(),
          adminName: form.adminName.trim(),
          adminEmail: form.adminEmail.trim().toLowerCase(),
          planId: form.planId,
          status: form.status,
        });
      } else {
        await onCreateCompany({
          name: form.name.trim(),
          code: cleanCode,
          adminName: form.adminName.trim(),
          adminUsername: form.adminUsername.trim().toLowerCase(),
          adminEmail: form.adminEmail.trim().toLowerCase(),
          adminPassword: form.adminPassword,
          planId: form.planId,
          status: form.status,
        });
      }
      setModalOpen(false);
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : 'No se pudo guardar la información de la empresa.',
      );
    } finally {
      setSaving(false);
    }
  };

  const getPlan = (planId: PlanId) => plans.find((p) => p.id === planId) ?? plans[0];

  const activeCount = companies.filter((c) => c.status === 'Activa').length;
  const trialCount = companies.filter((c) => c.status === 'En prueba').length;
  const suspendedCount = companies.filter((c) => c.status === 'Suspendida').length;

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Empresas clientes
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            Directorio completo de cuentas registradas, límites consumidos y ciclo operativo.
          </p>
        </div>

        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#F4F5F7] px-4 py-2 text-sm font-semibold text-[#111216] transition-colors hover:bg-white"
        >
          <Plus className="h-4 w-4" />
          Registrar empresa
        </button>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiTile
          label="Total empresas"
          value={String(companies.length)}
          hint="Registradas en plataforma"
          icon={<Building2 className="h-4 w-4" />}
        />
        <KpiTile
          label="Empresas activas"
          value={String(activeCount)}
          hint="Operando con acceso normal"
          icon={<CheckCircle2 className="h-4 w-4" />}
          accent
        />
        <KpiTile
          label="En periodo de prueba"
          value={String(trialCount)}
          hint="Evaluando planes mensuales"
          icon={<Clock className="h-4 w-4" />}
        />
        <KpiTile
          label="Suspendidas"
          value={String(suspendedCount)}
          hint="Acceso restringido temporalmente"
          icon={<PauseCircle className="h-4 w-4" />}
        />
      </div>

      {/* DataTable Card */}
      <OwnerCard
        title="Listado de empresas"
        subtitle={`Mostrando ${filtered.length} de ${companies.length} organizaciones`}
        action={
          <div className="inline-flex flex-wrap items-center gap-1 rounded-lg border border-[#2A2E37] bg-[#14161B] p-1 text-xs font-medium">
            {['Todas', 'Activa', 'En prueba', 'Suspendida'].map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                className={`cursor-pointer rounded-md px-3 py-1.5 transition-colors ${
                  statusFilter === status
                    ? 'bg-[#262A35] text-white'
                    : 'text-[#949AA8] hover:text-white'
                }`}
              >
                {status}
              </button>
            ))}
          </div>
        }
      >
        {/* Filter bar */}
        <div className="mb-5 flex flex-col gap-3 md:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8B92A2]" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Buscar por empresa, código, administrador o correo..."
              className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] pl-10 pr-4 text-sm text-[#F4F5F7] placeholder-[#7A8191] focus:border-blue-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filtrar por plan"
            value={planFilter}
            onChange={(e) => setPlanFilter(e.target.value)}
            className="h-10 rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
          >
            <option value="Todos">Todos los planes</option>
            {plans.map((p) => (
              <option key={p.id} value={p.id}>
                Plan {p.name}
              </option>
            ))}
          </select>
        </div>

        {/* Table */}
        <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
          <table className="w-full min-w-[980px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                <th className="px-4 py-3.5">Empresa</th>
                <th className="px-4 py-3.5">Administrador</th>
                <th className="px-4 py-3.5">Plan</th>
                <th className="px-4 py-3.5">Estado</th>
                <th className="px-4 py-3.5">Registro</th>
                <th className="w-64 px-4 py-3.5">Consumo (Usu / Prod / Alm)</th>
                <th className="px-4 py-3.5 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252932] text-sm">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-sm text-[#949AA8]">
                    No se encontraron empresas con los filtros seleccionados.
                  </td>
                </tr>
              ) : (
                filtered.map((company) => {
                  const plan = getPlan(company.planId);
                  const isSuspended = company.status === 'Suspendida';

                  return (
                    <tr
                      key={company.id}
                      className="align-top transition-colors hover:bg-[#1E212A]"
                    >
                      <td className="px-4 py-4">
                        <div className="flex items-center gap-3">
                          <AvatarInitials
                            name={company.name}
                            tone={
                              company.planId === 'enterprise'
                                ? 'blue'
                                : company.planId === 'professional'
                                  ? 'violet'
                                  : 'emerald'
                            }
                          />
                          <div>
                            <p className="font-medium text-[#F4F5F7]">{company.name}</p>
                            <p className="mt-0.5 font-mono text-xs text-blue-400">
                              {company.code}
                            </p>
                          </div>
                        </div>
                      </td>

                      <td className="px-4 py-4">
                        <p className="text-[#F4F5F7]">{company.adminName}</p>
                        <p className="mt-0.5 text-xs text-[#949AA8]">{company.adminEmail}</p>
                      </td>

                      <td className="px-4 py-4">
                        <PlanBadge planId={company.planId} plans={plans} />
                        <p className="mt-1 text-xs text-[#949AA8]">
                          ${plan.priceMonthlyUsd} USD/mes
                        </p>
                      </td>

                      <td className="px-4 py-4">
                        <CompanyStatusBadge status={company.status} />
                      </td>

                      <td className="px-4 py-4 font-mono text-xs text-[#C4C8D4]">
                        {company.registeredAt}
                      </td>

                      <td className="space-y-2 px-4 py-4">
                        <QuotaBar
                          label="Usuarios"
                          used={company.usersUsed}
                          limit={plan.maxUsers}
                        />
                        <QuotaBar
                          label="Productos"
                          used={company.productsUsed}
                          limit={plan.maxProducts}
                        />
                        <QuotaBar
                          label="Almacenes"
                          used={company.warehousesUsed}
                          limit={plan.maxWarehouses}
                        />
                      </td>

                      <td className="px-4 py-4 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => openEditModal(company)}
                            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#20232B] px-3 py-1.5 text-xs font-medium text-[#E2E5EC] transition-colors hover:border-[#3D4354] hover:text-white"
                          >
                            <Edit3 className="h-3.5 w-3.5" />
                            Editar
                          </button>

                          <button
                            type="button"
                            disabled={busyCompanyId === company.id}
                            onClick={() => void onToggleCompanyStatus(company)}
                            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
                              isSuspended
                                ? 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300 hover:bg-emerald-500/20'
                                : 'border-rose-500/30 bg-rose-500/12 text-rose-300 hover:bg-rose-500/20'
                            }`}
                          >
                            {isSuspended ? (
                              <>
                                <PlayCircle className="h-3.5 w-3.5" />
                                Reactivar
                              </>
                            ) : (
                              <>
                                <PauseCircle className="h-3.5 w-3.5" />
                                Suspender
                              </>
                            )}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </OwnerCard>

      {/* Contact inquiries stored from public /soporte form */}
      <OwnerCard
        title="Solicitudes de contacto recibidas"
        subtitle={`${contactInquiries.length} ${contactInquiries.length === 1 ? 'consulta comercial registrada' : 'consultas comerciales registradas'} desde la página de soporte`}
      >
        <div className="overflow-x-auto rounded-lg border border-[#2A2E37]">
          <table className="w-full min-w-[780px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#2A2E37] bg-[#20232B] text-xs font-medium text-[#949AA8]">
                <th className="px-4 py-3.5">Referencia</th>
                <th className="px-4 py-3.5">Contacto / Empresa</th>
                <th className="px-4 py-3.5">Plan</th>
                <th className="px-4 py-3.5">Mensaje</th>
                <th className="px-4 py-3.5">Estado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252932] text-sm">
              {contactInquiries.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-sm text-[#949AA8]">
                    Aún no se han recibido consultas comerciales desde el portal público.
                  </td>
                </tr>
              ) : (
                contactInquiries.map((inq) => (
                  <tr key={inq.id} className="hover:bg-[#1E212A]">
                    <td className="px-4 py-3.5 font-mono text-xs text-blue-300">
                      {inq.reference}
                    </td>
                    <td className="px-4 py-3.5">
                      <p className="font-medium text-[#F4F5F7]">{inq.company}</p>
                      <p className="text-xs text-[#949AA8]">
                        {inq.name} · {inq.email}
                      </p>
                    </td>
                    <td className="px-4 py-3.5 text-xs font-medium text-[#D5DAE4]">
                      {inq.planName}
                    </td>
                    <td className="max-w-xs px-4 py-3.5 text-xs text-[#C4C8D4]">
                      <p className="line-clamp-2">{inq.message}</p>
                    </td>
                    <td className="px-4 py-3.5">
                      <select
                        value={inq.status}
                        disabled={!onUpdateContactInquiryStatus}
                        onChange={(e) =>
                          void onUpdateContactInquiryStatus?.(
                            inq.id,
                            e.target.value as ContactInquiryStatus,
                          )
                        }
                        className="h-8 rounded-md border border-[#2E333E] bg-[#14161B] px-2.5 text-xs text-[#F4F5F7]"
                      >
                        <option value="new">Nueva</option>
                        <option value="reviewed">Revisada</option>
                        <option value="contacted">Contactada</option>
                        <option value="archived">Archivada</option>
                      </select>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </OwnerCard>

      {/* Register / Edit modal */}
      <OwnerModal
        open={modalOpen}
        onClose={() => !saving && setModalOpen(false)}
        title={editingCompany ? 'Editar empresa cliente' : 'Registrar nueva empresa'}
        subtitle="Aprovisiona el espacio aislado y actualiza el catálogo multiempresa en MySQL."
      >
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          {formError && (
            <div className="rounded-lg border border-rose-500/35 bg-rose-500/12 px-4 py-2.5 text-sm text-rose-200">
              {formError}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Nombre de la empresa</span>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm((prev) => ({ ...prev, name: e.target.value }))}
                placeholder="Ej. Corporación Pacífico S.A."
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Código identificador</span>
              <input
                type="text"
                value={form.code}
                readOnly={Boolean(editingCompany)}
                onChange={(e) =>
                  setForm((prev) => ({
                    ...prev,
                    code: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ''),
                  }))
                }
                placeholder="pacifico-corp"
                className={`h-10 w-full rounded-lg border border-[#2E333E] px-3.5 font-mono text-sm focus:outline-none ${
                  editingCompany
                    ? 'cursor-not-allowed bg-[#1B1E26] text-[#949AA8]'
                    : 'bg-[#14161B] text-[#F4F5F7] focus:border-blue-500'
                }`}
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Administrador principal</span>
              <input
                type="text"
                value={form.adminName}
                onChange={(e) => setForm((prev) => ({ ...prev, adminName: e.target.value }))}
                placeholder="Nombre y apellidos"
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Correo corporativo</span>
              <input
                type="email"
                value={form.adminEmail}
                onChange={(e) => setForm((prev) => ({ ...prev, adminEmail: e.target.value }))}
                placeholder="admin@empresa.com"
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
              />
            </label>
          </div>

          {!editingCompany && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Usuario administrador</span>
                <input
                  type="text"
                  value={form.adminUsername}
                  onChange={(e) =>
                    setForm((prev) => ({
                      ...prev,
                      adminUsername: e.target.value.toLowerCase().replace(/\s+/g, ''),
                    }))
                  }
                  placeholder="cparedes"
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 font-mono text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
                />
              </label>

              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Contraseña inicial</span>
                <input
                  type="password"
                  value={form.adminPassword}
                  onChange={(e) => setForm((prev) => ({ ...prev, adminPassword: e.target.value }))}
                  placeholder="Mínimo 12 caracteres"
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
                />
              </label>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Plan asignado</span>
              <select
                value={form.planId}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, planId: e.target.value as PlanId }))
                }
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
              >
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} (${p.priceMonthlyUsd} USD/mes)
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Estado operativo</span>
              <select
                value={form.status}
                onChange={(e) =>
                  setForm((prev) => ({
                    ...prev,
                    status: e.target.value as 'Activa' | 'Suspendida',
                  }))
                }
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
              >
                <option value="Activa">Activa</option>
                <option value="Suspendida">Suspendida</option>
              </select>
            </label>
          </div>

          <div className="flex items-center justify-end gap-3 pt-3">
            <button
              type="button"
              disabled={saving}
              onClick={() => setModalOpen(false)}
              className="cursor-pointer rounded-lg border border-[#2E333E] bg-[#20232B] px-4 py-2 text-sm font-medium text-[#C4C8D4] hover:text-white disabled:opacity-60"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={saving}
              className="cursor-pointer rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
            >
              {saving ? 'Guardando...' : editingCompany ? 'Guardar cambios' : 'Registrar empresa'}
            </button>
          </div>
        </form>
      </OwnerModal>
    </div>
  );
}
