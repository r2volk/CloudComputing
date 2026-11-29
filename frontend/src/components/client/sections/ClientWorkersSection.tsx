import { useEffect, useState, type FormEvent } from 'react';
import {
  Lock,
  Pencil,
  Power,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react';
import {
  AdminOnlyNotice,
  ClientCard,
  ClientModal,
  QuotaMeter,
  UpgradeLockCard,
} from '@/components/client/ClientPrimitives';
import { useToast } from '@/context/ToastContext';
import { apiRequest } from '@/lib/api';
import type { AdminSection, UsuarioAdministrador, UsuarioRol } from '@/types';
import type { ClientPlanSpec } from '@/types/clientDashboard';

const ROLES: UsuarioRol[] = ['Administrador', 'Operador', 'Consulta'];

const MODULE_OPTIONS: Array<{ id: AdminSection; label: string }> = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'inventario', label: 'Inventario' },
  { id: 'movimientos', label: 'Movimientos' },
  { id: 'reportes', label: 'Reportes' },
  { id: 'configuracion', label: 'Trabajadores' },
];

const DEFAULT_MODULES_BY_ROLE: Record<UsuarioRol, AdminSection[]> = {
  Administrador: MODULE_OPTIONS.map((m) => m.id),
  Operador: ['dashboard', 'inventario', 'movimientos', 'reportes'],
  Consulta: ['dashboard', 'reportes'],
};

interface ClientWorkersSectionProps {
  currentUserId: string;
  companyCode?: string;
  isCompanyAdmin: boolean;
  effectivePlan: ClientPlanSpec;
  onUsersChanged?: () => void;
  onBackToDashboard: () => void;
  onOpenUpgrade: () => void;
}

export function ClientWorkersSection({
  currentUserId,
  companyCode,
  isCompanyAdmin,
  effectivePlan,
  onUsersChanged,
  onBackToDashboard,
  onOpenUpgrade,
}: ClientWorkersSectionProps) {
  const { notify } = useToast();
  const [users, setUsers] = useState<UsuarioAdministrador[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [modalOpen, setModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<UsuarioAdministrador | null>(null);
  const [nombre, setNombre] = useState('');
  const [email, setEmail] = useState('');
  const [usuario, setUsuario] = useState('');
  const [telefono, setTelefono] = useState('');
  const [password, setPassword] = useState('');
  const [rol, setRol] = useState<UsuarioRol>('Operador');
  const [modulos, setModulos] = useState<AdminSection[]>(DEFAULT_MODULES_BY_ROLE.Operador);
  const [formError, setFormError] = useState('');

  useEffect(() => {
    if (!isCompanyAdmin) {
      setLoading(false);
      return;
    }
    setLoading(true);
    apiRequest<UsuarioAdministrador[]>('/usuarios')
      .then(setUsers)
      .catch((reqErr: unknown) =>
        setError(
          reqErr instanceof Error ? reqErr.message : 'No se pudieron cargar los trabajadores.',
        ),
      )
      .finally(() => setLoading(false));
  }, [isCompanyAdmin]);

  if (!isCompanyAdmin) {
    return (
      <AdminOnlyNotice
        sectionTitle="Gestión de trabajadores"
        reason="Solo el administrador principal de la empresa puede registrar cuentas de trabajadores, asignar roles o modificar permisos de acceso."
        onBackToDashboard={onBackToDashboard}
      />
    );
  }

  const limitReached = users.length >= effectivePlan.maxUsers;

  const openCreate = () => {
    if (limitReached) {
      onOpenUpgrade();
      return;
    }
    setEditingUser(null);
    setNombre('');
    setEmail('');
    setUsuario('');
    setTelefono('');
    setPassword('');
    setRol('Operador');
    setModulos(DEFAULT_MODULES_BY_ROLE.Operador);
    setFormError('');
    setModalOpen(true);
  };

  const openEdit = (user: UsuarioAdministrador) => {
    setEditingUser(user);
    setNombre(user.nombre);
    setEmail(user.email);
    setUsuario(user.usuario);
    setTelefono(user.telefono);
    setPassword('');
    setRol(user.rol);
    setModulos(user.modulos);
    setFormError('');
    setModalOpen(true);
  };

  const handleRoleChange = (nextRole: UsuarioRol) => {
    setRol(nextRole);
    setModulos(DEFAULT_MODULES_BY_ROLE[nextRole]);
  };

  const toggleModuleDraft = (module: AdminSection) => {
    if (rol === 'Consulta' && module === 'configuracion') return;
    setModulos((curr) =>
      curr.includes(module) ? curr.filter((m) => m !== module) : [...curr, module],
    );
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setFormError('');

    if (
      users.some(
        (u) =>
          u.id !== editingUser?.id && u.email.toLowerCase() === email.trim().toLowerCase(),
      )
    ) {
      setFormError('Ya existe una cuenta registrada con ese correo.');
      return;
    }
    if (
      users.some(
        (u) =>
          u.id !== editingUser?.id && u.usuario.toLowerCase() === usuario.trim().toLowerCase(),
      )
    ) {
      setFormError('Ese nombre de usuario ya está en uso.');
      return;
    }
    if (modulos.length === 0) {
      setFormError('Activa al menos un módulo permitido.');
      return;
    }
    if (password && password.length < 8) {
      setFormError('La contraseña debe tener al menos 8 caracteres.');
      return;
    }
    if (!editingUser && !password) {
      setFormError('Ingresa una contraseña inicial.');
      return;
    }

    const payload: Record<string, unknown> = {
      nombre: nombre.trim(),
      email: email.trim(),
      usuario: usuario.trim(),
      rol,
      telefono: telefono.trim(),
      activo: editingUser?.activo ?? true,
      modulos,
    };
    if (password) payload.password = password;

    try {
      if (editingUser) {
        const saved = await apiRequest<UsuarioAdministrador>(`/usuarios/${editingUser.id}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        });
        setUsers((curr) => curr.map((u) => (u.id === saved.id ? saved : u)));
        notify(`Trabajador ${saved.nombre} actualizado.`);
      } else {
        const created = await apiRequest<UsuarioAdministrador>('/usuarios', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        setUsers((curr) => [...curr, created]);
        notify(`Trabajador ${created.nombre} registrado.`);
      }
      onUsersChanged?.();
      setModalOpen(false);
    } catch (reqErr) {
      setFormError(
        reqErr instanceof Error ? reqErr.message : 'No se pudo guardar el trabajador.',
      );
    }
  };

  const patchUser = async (
    user: UsuarioAdministrador,
    nextValues: Partial<Pick<UsuarioAdministrador, 'activo' | 'modulos'>>,
  ) => {
    try {
      const saved = await apiRequest<UsuarioAdministrador>(`/usuarios/${user.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          activo: nextValues.activo ?? user.activo,
          modulos: nextValues.modulos ?? user.modulos,
        }),
      });
      setUsers((curr) => curr.map((u) => (u.id === saved.id ? saved : u)));
    } catch (reqErr) {
      notify(
        reqErr instanceof Error ? reqErr.message : 'No se pudo actualizar el trabajador.',
      );
    }
  };

  const deleteUser = async (user: UsuarioAdministrador) => {
    if (user.id === currentUserId) {
      notify('No puedes eliminar tu propia cuenta activa.');
      return;
    }
    if (!window.confirm(`¿Eliminar al usuario ${user.nombre} (${user.usuario})?`)) return;
    try {
      await apiRequest<void>(`/usuarios/${user.id}`, { method: 'DELETE' });
      setUsers((curr) => curr.filter((u) => u.id !== user.id));
      onUsersChanged?.();
      notify(`Cuenta ${user.usuario} eliminada.`);
    } catch (reqErr) {
      notify(
        reqErr instanceof Error ? reqErr.message : 'No se pudo eliminar el trabajador.',
      );
    }
  };

  return (
    <div className="space-y-6 owner-view-enter">
      {/* Page header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
            Equipo y trabajadores
          </h1>
          <p className="mt-1 text-sm text-[#949AA8]">
            Administra usuarios de la empresa, roles operativos y permisos según el Plan{' '}
            {effectivePlan.name}.
          </p>
        </div>

        <button
          type="button"
          onClick={openCreate}
          className={`inline-flex cursor-pointer items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-colors ${
            limitReached
              ? 'border border-violet-500/35 bg-violet-500/15 text-violet-300 hover:bg-violet-500/25'
              : 'bg-[#F4F5F7] text-[#111216] hover:bg-white'
          }`}
        >
          <UserPlus className="h-4 w-4" />
          {limitReached ? 'Límite alcanzado · Ampliar plan' : 'Nuevo trabajador'}
        </button>
      </div>

      {/* Quota strip */}
      <ClientCard
        title="Cupos disponibles"
        subtitle={`Tu Plan ${effectivePlan.name} incluye hasta ${effectivePlan.maxUsers} usuarios activos`}
      >
        <QuotaMeter
          label={`Cuentas registradas en Plan ${effectivePlan.name}`}
          used={users.length}
          limit={effectivePlan.maxUsers}
          unitLabel="usuarios"
        />
      </ClientCard>

      {error && (
        <div className="rounded-lg border border-rose-500/35 bg-rose-500/12 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {!effectivePlan.capabilities.advancedWorkers && (
        <UpgradeLockCard
          title="Gestión avanzada de permisos granulares y hasta 10 usuarios"
          description="El Plan Básico permite gestionar hasta 3 trabajadores con roles estándar. Actualiza al Plan Profesional ($59 USD/mes) para ampliar hasta 10 usuarios y personalizar permisos individuales por módulo."
          highlights={[
            'Hasta 10 usuarios en equipo',
            'Matriz granular por módulo',
            'Roles personalizados por sede',
          ]}
          canManageSubscription={isCompanyAdmin}
          onUpgradeClick={onOpenUpgrade}
        />
      )}

      {/* Workers list */}
      <ClientCard
        title="Listado de usuarios de la empresa"
        subtitle="Control de cuentas conectadas al backend multiempresa"
      >
        {loading ? (
          <p className="py-10 text-center text-sm text-[#949AA8]">
            Cargando equipo de trabajo...
          </p>
        ) : users.length === 0 ? (
          <div className="space-y-2 rounded-lg border border-dashed border-[#2E333E] py-10 text-center">
            <Users className="mx-auto h-8 w-8 text-[#7A8191]" />
            <p className="text-sm font-medium text-[#F4F5F7]">Sin trabajadores adicionales</p>
            <p className="text-xs text-[#949AA8]">
              Crea una cuenta para habilitar accesos a operadores o supervisores.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {users.map((user) => (
              <article
                key={user.id}
                className="space-y-4 rounded-xl border border-[#2A2E37] bg-[#1D2028] p-5"
              >
                <div className="flex flex-col justify-between gap-4 border-b border-[#2A2E37] pb-4 sm:flex-row sm:items-center">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-[#F4F5F7]">{user.nombre}</h3>
                      <span className="rounded-md border border-blue-500/35 bg-blue-500/15 px-2.5 py-0.5 text-xs font-medium text-blue-300">
                        {user.rol}
                      </span>
                      {user.superAdmin && (
                        <span className="rounded-md border border-[#323744] bg-[#252932] px-2.5 py-0.5 text-xs text-[#D5DAE4]">
                          Admin principal
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-[#949AA8]">
                      {user.email} · <span className="font-mono text-[#E2E5EC]">{user.usuario}</span> ·{' '}
                      {user.telefono || 'Sin teléfono'}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openEdit(user)}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#2E333E] bg-[#252932] px-3 py-1.5 text-xs font-medium text-[#F4F5F7] hover:border-[#3D4354]"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      Editar
                    </button>

                    <button
                      type="button"
                      onClick={() => void patchUser(user, { activo: !user.activo })}
                      className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                        user.activo
                          ? 'border-emerald-500/30 bg-emerald-500/12 text-emerald-300'
                          : 'border-[#323744] bg-[#252932] text-[#949AA8]'
                      }`}
                    >
                      <Power className="h-3.5 w-3.5" />
                      {user.activo ? 'Activo' : 'Inactivo'}
                    </button>

                    <button
                      type="button"
                      disabled={user.id === currentUserId}
                      onClick={() => void deleteUser(user)}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/12 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-35"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Eliminar
                    </button>
                  </div>
                </div>

                {/* Per-module permissions */}
                <div>
                  <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#949AA8]">
                      Permisos por módulo
                    </span>
                    {!effectivePlan.capabilities.advancedWorkers && (
                      <span className="inline-flex items-center gap-1 text-xs text-violet-300">
                        <Lock className="h-3.5 w-3.5" />
                        Edición rápida en Plan Profesional
                      </span>
                    )}
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {MODULE_OPTIONS.map((mod) => {
                      const enabled = user.modulos.includes(mod.id);
                      const disabled =
                        !effectivePlan.capabilities.advancedWorkers ||
                        (user.rol === 'Consulta' && mod.id === 'configuracion');
                      return (
                        <button
                          key={mod.id}
                          type="button"
                          disabled={disabled}
                          onClick={() =>
                            void patchUser(user, {
                              modulos: enabled
                                ? user.modulos.filter((m) => m !== mod.id)
                                : [...user.modulos, mod.id],
                            })
                          }
                          className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                            disabled ? 'cursor-not-allowed opacity-75' : 'cursor-pointer'
                          } ${
                            enabled
                              ? 'border-blue-500/35 bg-blue-500/15 text-blue-300'
                              : 'border-[#2E333E] bg-[#16181D] text-[#949AA8]'
                          }`}
                        >
                          {mod.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </ClientCard>

      {/* Worker create/edit modal */}
      <ClientModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingUser ? `Editar a ${editingUser.nombre}` : 'Registrar nuevo trabajador'}
        subtitle="Configura credenciales, rol operativo y módulos habilitados."
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {formError && (
            <div className="rounded-lg border border-rose-500/35 bg-rose-500/12 px-3.5 py-2.5 text-sm text-rose-200">
              {formError}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Nombre completo</span>
              <input
                type="text"
                required
                value={nombre}
                onChange={(e) => setNombre(e.target.value)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Correo</span>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Usuario</span>
              <input
                type="text"
                required
                value={usuario}
                onChange={(e) => setUsuario(e.target.value)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 font-mono text-sm text-[#F4F5F7]"
              />
              {companyCode && (
                <span className="block text-[11px] text-[#8B92A2]">
                  Ingreso: <span className="font-mono text-[#CBD0DC]">{companyCode}/{usuario || 'usuario'}</span>
                </span>
              )}
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Teléfono (opcional)</span>
              <input
                type="tel"
                value={telefono}
                onChange={(e) => setTelefono(e.target.value)}
                placeholder="+51 900 000 000"
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Rol operativo</span>
              <select
                value={rol}
                onChange={(e) => handleRoleChange(e.target.value as UsuarioRol)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </label>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">
                {editingUser ? 'Nueva contraseña (opcional)' : 'Contraseña inicial'}
              </span>
              <input
                type="password"
                required={!editingUser}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Mínimo 8 caracteres"
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>
          </div>

          <div className="space-y-2">
            <span className="text-sm font-medium text-[#C4C8D4]">Módulos permitidos</span>
            <div className="flex flex-wrap gap-2">
              {MODULE_OPTIONS.map((mod) => {
                const enabled = modulos.includes(mod.id);
                const forbidden = rol === 'Consulta' && mod.id === 'configuracion';
                return (
                  <button
                    key={mod.id}
                    type="button"
                    disabled={forbidden}
                    onClick={() => toggleModuleDraft(mod.id)}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                      forbidden
                        ? 'cursor-not-allowed border-[#262A34] bg-[#14161B] text-[#5E6473] opacity-60'
                        : enabled
                          ? 'cursor-pointer border-blue-500/40 bg-blue-500/15 text-blue-300'
                          : 'cursor-pointer border-[#2E333E] bg-[#14161B] text-[#949AA8]'
                    }`}
                  >
                    {mod.label}
                  </button>
                );
              })}
            </div>
          </div>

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
              className="cursor-pointer rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white"
            >
              {editingUser ? 'Guardar cambios' : 'Crear trabajador'}
            </button>
          </div>
        </form>
      </ClientModal>
    </div>
  );
}
