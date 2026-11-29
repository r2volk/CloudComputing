import { useEffect, useState, type FormEvent } from 'react';
import { Bell, Eye, EyeOff, KeyRound, Save, Settings2, UserCog } from 'lucide-react';
import { OwnerCard, ToggleSwitch } from '@/components/owner/OwnerPrimitives';
import { STOCKVIA } from '@/config/site';
import type { AuthSession } from '@/hooks/useAuth';
import type { DemoOwnerSettings } from '@/types/ownerDashboard';

interface SettingsSectionProps {
  session: AuthSession;
  settings: DemoOwnerSettings;
  onSaveProfile: (payload: { nombre: string; email: string }) => Promise<void>;
  onChangePassword: (payload: { currentPassword: string; newPassword: string }) => Promise<void>;
  onSaveSettings: (updated: DemoOwnerSettings) => Promise<void>;
}

export function SettingsSection({
  session,
  settings,
  onSaveProfile,
  onChangePassword,
  onSaveSettings,
}: SettingsSectionProps) {
  const [ownerName, setOwnerName] = useState(session.nombre || 'Administrador del sistema');
  const [ownerEmail, setOwnerEmail] = useState(session.email || 'admin@inventario.com');
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileFeedback, setProfileFeedback] = useState<{
    tone: 'ok' | 'error';
    text: string;
  } | null>(null);

  const [formSettings, setFormSettings] = useState<DemoOwnerSettings>(settings);
  const [settingsSaving, setSettingsSaving] = useState(false);
  // Show the current brand for old defaults while keeping the saved value until the field is edited.
  const platformName = /^(gestión de inventario|inventario saas(?: cloud)?|saas)$/i.test(
    formSettings.platformName.trim(),
  ) ? STOCKVIA.name : formSettings.platformName;

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPasswords, setShowPasswords] = useState(false);
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [passwordFeedback, setPasswordFeedback] = useState<{
    tone: 'ok' | 'error';
    text: string;
  } | null>(null);

  useEffect(() => {
    setFormSettings(settings);
  }, [settings]);

  useEffect(() => {
    if (session.nombre) setOwnerName(session.nombre);
    if (session.email) setOwnerEmail(session.email);
  }, [session.nombre, session.email]);

  const handleProfileSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (profileSaving) return;
    if (ownerName.trim().length < 2) {
      setProfileFeedback({ tone: 'error', text: 'El nombre debe tener al menos 2 caracteres.' });
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(ownerEmail.trim())) {
      setProfileFeedback({ tone: 'error', text: 'Ingresa un correo electrónico válido.' });
      return;
    }
    setProfileSaving(true);
    setProfileFeedback(null);
    try {
      await onSaveProfile({ nombre: ownerName.trim(), email: ownerEmail.trim().toLowerCase() });
      setProfileFeedback({ tone: 'ok', text: 'Perfil actualizado en la base de datos.' });
    } catch (err) {
      setProfileFeedback({
        tone: 'error',
        text: err instanceof Error ? err.message : 'No se pudo actualizar el perfil.',
      });
    } finally {
      setProfileSaving(false);
    }
  };

  const handleSettingsSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (settingsSaving) return;
    setSettingsSaving(true);
    try {
      await onSaveSettings(formSettings);
    } finally {
      setSettingsSaving(false);
    }
  };

  const handlePasswordSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (passwordSaving) return;
    if (!currentPassword || !newPassword || !confirmPassword) {
      setPasswordFeedback({
        tone: 'error',
        text: 'Completa los tres campos de contraseña.',
      });
      return;
    }
    if (newPassword.length < 12) {
      setPasswordFeedback({
        tone: 'error',
        text: 'La nueva contraseña debe tener al menos 12 caracteres.',
      });
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordFeedback({
        tone: 'error',
        text: 'La confirmación no coincide con la nueva contraseña.',
      });
      return;
    }

    setPasswordSaving(true);
    setPasswordFeedback(null);
    try {
      await onChangePassword({ currentPassword, newPassword });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setPasswordFeedback({
        tone: 'ok',
        text: 'Contraseña actualizada de forma segura. Las sesiones previas fueron revocadas.',
      });
    } catch (err) {
      setPasswordFeedback({
        tone: 'error',
        text: err instanceof Error ? err.message : 'No se pudo actualizar la contraseña.',
      });
    } finally {
      setPasswordSaving(false);
    }
  };

  const toggleSetting = (key: keyof DemoOwnerSettings) => {
    setFormSettings((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div className="space-y-6 owner-view-enter">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F4F5F7]">
          Configuración de la plataforma
        </h1>
        <p className="mt-1 text-sm text-[#949AA8]">
          Perfil del administrador de plataforma, credenciales, parámetros globales y preferencias persistentes.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {/* Owner profile */}
        <OwnerCard
          title="Perfil del administrador de plataforma"
          subtitle="Datos de identidad guardados en la cuenta de administración"
          action={<UserCog className="h-4 w-4 text-blue-400" />}
        >
          <form onSubmit={(e) => void handleProfileSubmit(e)} className="space-y-4">
            {profileFeedback && (
              <div
                className={`rounded-lg border px-4 py-2.5 text-sm ${
                  profileFeedback.tone === 'ok'
                    ? 'border-emerald-500/35 bg-emerald-500/12 text-emerald-200'
                    : 'border-rose-500/35 bg-rose-500/12 text-rose-200'
                }`}
              >
                {profileFeedback.text}
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Nombre completo</span>
                <input
                  type="text"
                  value={ownerName}
                  onChange={(e) => setOwnerName(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
                />
              </label>

              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Usuario de acceso</span>
                <input
                  type="text"
                  value={session.usuario}
                  readOnly
                  className="h-10 w-full cursor-not-allowed rounded-lg border border-[#2A2E37] bg-[#1B1E26] px-3.5 font-mono text-sm text-[#949AA8]"
                />
              </label>
            </div>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Correo administrativo</span>
              <input
                type="email"
                value={ownerEmail}
                onChange={(e) => setOwnerEmail(e.target.value)}
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7] focus:border-blue-500 focus:outline-none"
              />
            </label>

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5 text-sm">
              <div className="flex items-center gap-2">
                <span className="text-[#949AA8]">Rol asignado:</span>
                <span className="rounded-md border border-blue-500/35 bg-blue-500/15 px-3 py-1 text-xs font-medium text-blue-300">
                  Administrador de plataforma
                </span>
              </div>
              <button
                type="submit"
                disabled={profileSaving}
                className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#F4F5F7] px-4 py-2 text-xs font-semibold text-[#111216] hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
              >
                <Save className="h-3.5 w-3.5" />
                {profileSaving ? 'Guardando...' : 'Guardar perfil'}
              </button>
            </div>
          </form>
        </OwnerCard>

        {/* Change password */}
        <OwnerCard
          title="Cambiar contraseña"
          subtitle="Actualiza la contraseña de administración (mínimo 12 caracteres)"
          action={
            <button
              type="button"
              onClick={() => setShowPasswords((prev) => !prev)}
              className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-[#949AA8] hover:text-white"
            >
              {showPasswords ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              {showPasswords ? 'Ocultar' : 'Mostrar'}
            </button>
          }
        >
          <form onSubmit={(e) => void handlePasswordSubmit(e)} className="space-y-4">
            {passwordFeedback && (
              <div
                className={`rounded-lg border px-4 py-2.5 text-sm ${
                  passwordFeedback.tone === 'ok'
                    ? 'border-emerald-500/35 bg-emerald-500/12 text-emerald-200'
                    : 'border-rose-500/35 bg-rose-500/12 text-rose-200'
                }`}
              >
                {passwordFeedback.text}
              </div>
            )}

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Contraseña actual</span>
              <input
                type={showPasswords ? 'text' : 'password'}
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="••••••••"
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Nueva contraseña</span>
                <input
                  type={showPasswords ? 'text' : 'password'}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Mínimo 12 caracteres"
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">
                  Confirmar contraseña
                </span>
                <input
                  type={showPasswords ? 'text' : 'password'}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Repite la clave"
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={passwordSaving}
                className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#F4F5F7] px-5 py-2 text-sm font-semibold text-[#111216] hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
              >
                <KeyRound className="h-4 w-4" />
                {passwordSaving ? 'Actualizando...' : 'Actualizar contraseña'}
              </button>
            </div>
          </form>
        </OwnerCard>
      </div>

      {/* Platform settings + Notification preferences */}
      <form
        onSubmit={(e) => void handleSettingsSubmit(e)}
        className="grid grid-cols-1 gap-6 xl:grid-cols-2"
      >
        <OwnerCard
          title="Ajustes generales de la plataforma"
          subtitle="Parámetros globales persistidos en MySQL para altas y operación multiempresa"
          action={<Settings2 className="h-4 w-4 text-blue-400" />}
        >
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Nombre comercial de la plataforma</span>
                <input
                  type="text"
                  value={platformName}
                  onChange={(e) =>
                    setFormSettings({ ...formSettings, platformName: e.target.value })
                  }
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>

              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-[#C4C8D4]">Correo de soporte</span>
                <input
                  type="email"
                  value={formSettings.supportEmail}
                  onChange={(e) =>
                    setFormSettings({ ...formSettings, supportEmail: e.target.value })
                  }
                  className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
                />
              </label>
            </div>

            <label className="block max-w-[220px] space-y-1.5">
              <span className="text-sm font-medium text-[#C4C8D4]">Días de prueba sugeridos</span>
              <input
                type="number"
                min={0}
                max={60}
                value={formSettings.trialDays}
                onChange={(e) =>
                  setFormSettings({
                    ...formSettings,
                    trialDays: Math.max(0, Number(e.target.value)),
                  })
                }
                className="h-10 w-full rounded-lg border border-[#2E333E] bg-[#14161B] px-3.5 text-sm text-[#F4F5F7]"
              />
            </label>

            <div className="space-y-2.5 pt-1">
              {(
                [
                  {
                    key: 'allowSelfSignup',
                    label: 'Permitir registro público de nuevas empresas',
                  },
                  {
                    key: 'enforceMfaForOwners',
                    label: 'Registrar preferencia de verificación adicional en accesos de administración',
                  },
                  {
                    key: 'maintenanceBanner',
                    label: 'Activar indicador administrativo de mantenimiento programado',
                  },
                ] as const
              ).map((item) => (
                <div
                  key={item.key}
                  className="flex items-center justify-between gap-3 rounded-lg border border-[#2A2E37] bg-[#1D2028] px-4 py-3"
                >
                  <span className="text-sm text-[#D5DAE4]">{item.label}</span>
                  <ToggleSwitch
                    checked={Boolean(formSettings[item.key])}
                    onChange={() => toggleSetting(item.key)}
                    ariaLabel={item.label}
                  />
                </div>
              ))}
            </div>
          </div>
        </OwnerCard>

        <OwnerCard
          title="Preferencias de notificaciones"
          subtitle="Alertas operativas y financieras guardadas para el administrador de plataforma"
          action={<Bell className="h-4 w-4 text-blue-400" />}
        >
          <div className="space-y-2.5">
            {(
              [
                {
                  key: 'notifyNewSignup',
                  title: 'Nueva empresa registrada',
                  desc: 'Registrar prioridad alta ante nuevas altas completadas desde la web.',
                },
                {
                  key: 'notifyPaymentFailure',
                  title: 'Incidencia en cobro simulado',
                  desc: 'Alertar cuando una renovación simulada resulte rechazada.',
                },
                {
                  key: 'notifyQuotaThreshold',
                  title: 'Consumo superior al 85% del plan',
                  desc: 'Identificar oportunidades de upgrade antes de alcanzar límites.',
                },
                {
                  key: 'notifySecurityAlerts',
                  title: 'Bloqueos e intentos de acceso anómalos',
                  desc: 'Destacar múltiples fallos de autenticación en la auditoría.',
                },
              ] as const
            ).map((pref) => (
              <div
                key={pref.key}
                className="flex items-center justify-between gap-3 rounded-lg border border-[#2A2E37] bg-[#1D2028] p-3.5"
              >
                <div>
                  <p className="text-sm font-medium text-[#F4F5F7]">{pref.title}</p>
                  <p className="mt-0.5 text-xs text-[#949AA8]">{pref.desc}</p>
                </div>
                <ToggleSwitch
                  checked={Boolean(formSettings[pref.key])}
                  onChange={() => toggleSetting(pref.key)}
                  ariaLabel={pref.title}
                />
              </div>
            ))}

            <div className="flex justify-end pt-4">
              <button
                type="submit"
                disabled={settingsSaving}
                className="cursor-pointer rounded-lg bg-[#F4F5F7] px-5 py-2.5 text-sm font-semibold text-[#111216] transition-colors hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
              >
                {settingsSaving ? 'Guardando ajustes...' : 'Guardar ajustes'}
              </button>
            </div>
          </div>
        </OwnerCard>
      </form>
    </div>
  );
}
