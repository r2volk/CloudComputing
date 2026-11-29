interface ApiErrorDetail {
  msg?: string;
  loc?: Array<string | number>;
}

interface ApiErrorPayload {
  detail?: string | ApiErrorDetail[];
}

function normalizeTextEncoding(text: string): string {
  return text
    .replaceAll('Ã¡', 'á')
    .replaceAll('Ã©', 'é')
    .replaceAll('Ã­', 'í')
    .replaceAll('Ã³', 'ó')
    .replaceAll('Ãº', 'ú')
    .replaceAll('Ã±', 'ñ')
    .replaceAll('Ã', 'Á')
    .replaceAll('Ã‰', 'É')
    .replaceAll('Ã', 'Í')
    .replaceAll('Ã“', 'Ó')
    .replaceAll('Ãš', 'Ú')
    .replaceAll('Ã‘', 'Ñ');
}

const FIELD_LABELS: Record<string, string> = {
  payment_method: 'Método de pago',
  plan_id: 'Plan seleccionado',
  email: 'Correo electrónico',
  password: 'Contraseña',
  name: 'Nombre',
  company: 'Empresa',
  company_name: 'Nombre de empresa',
  company_code: 'Código de empresa',
  admin_full_name: 'Nombre del administrador',
  username: 'Usuario',
  message: 'Mensaje',
  sku: 'SKU',
  qr: 'Código QR',
  ubicacion: 'Ubicación',
  categoriaId: 'Categoría',
  precio: 'Precio',
};

function translateValidationText(text: string): string {
  const clean = normalizeTextEncoding(text.trim());
  if (/^Input should be/i.test(clean)) {
    return 'Valor no permitido. Selecciona una opción válida.';
  }
  if (/^Field required$/i.test(clean)) {
    return 'Este campo es obligatorio.';
  }
  if (/valid email address/i.test(clean)) {
    return 'Ingresa un correo electrónico válido.';
  }
  return clean.replace(/^Value error,\s*/i, '');
}

/** Convierte cualquier `detail` del backend (texto o lista de Pydantic) en un mensaje legible. */
export function extractApiErrorMessage(payload: unknown, fallback: string): string {
  if (typeof payload !== 'object' || payload === null) return fallback;
  const detail = (payload as ApiErrorPayload).detail;
  if (typeof detail === 'string' && detail.trim()) return normalizeTextEncoding(detail.trim());
  if (!Array.isArray(detail)) return fallback;

  const messages = detail
    .map((item) => {
      if (typeof item !== 'object' || item === null) return '';
      const raw = typeof item.msg === 'string' ? item.msg.trim() : '';
      if (!raw) return '';
      const translated = translateValidationText(raw);
      const locParts = Array.isArray(item.loc)
        ? item.loc.filter((part) => part !== 'body').map(String)
        : [];
      const fieldKey = locParts[locParts.length - 1] ?? '';
      const label = FIELD_LABELS[fieldKey] ?? '';
      if (!label || translated.toLowerCase().startsWith(label.toLowerCase())) {
        return translated;
      }
      return `${label}: ${translated}`;
    })
    .filter(Boolean);

  return messages.length > 0 ? messages.join(' ') : fallback;
}

/**
 * Traduce el resultado del endpoint de login a un mensaje accionable.
 *
 * Un 5xx (por ejemplo, el 502 que devuelve el proxy de Vite cuando el backend no
 * está escuchando) no debe presentarse como "credenciales inválidas": el problema
 * está en la conexión con la API, no en los datos del usuario.
 */
export function loginErrorMessage(status: number, payload: unknown): string {
  if (status >= 500) {
    return extractApiErrorMessage(
      payload,
      'No se pudo conectar con el servidor. Verifica que la API esté en línea e inténtalo de nuevo.',
    );
  }

  const fallback =
    status === 401
      ? 'Credenciales inválidas: revisa el correo, el usuario y la contraseña.'
      : status === 403
        ? 'Esta cuenta está desactivada. Contacta al administrador.'
        : status === 429
          ? 'Demasiados intentos fallidos. Espera unos minutos e inténtalo de nuevo.'
          : `No se pudo iniciar sesión (error ${status}).`;

  return extractApiErrorMessage(payload, fallback);
}
