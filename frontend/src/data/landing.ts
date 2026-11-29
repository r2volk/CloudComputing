export type FeatureIconKey =
  | 'boxes'
  | 'warehouse'
  | 'history'
  | 'fileChart'
  | 'users'
  | 'layers'
  | 'building'
  | 'shield'
  | 'cloud';

export interface LandingNavLink {
  label: string;
  to: string;
}

export interface LandingFeature {
  id: string;
  icon: FeatureIconKey;
  title: string;
  description: string;
}

export interface HowItWorksStep {
  step: string;
  title: string;
  description: string;
}

export type PlanId = 'basic' | 'professional' | 'enterprise';

export interface PricingPlan {
  id: PlanId;
  name: string;
  originalPriceUsd: number;
  priceUsd: number;
  period: string;
  audience: string;
  description: string;
  badge?: string;
  tier: 'standard' | 'popular' | 'premium';
  limits: {
    users: string;
    products: string;
    warehouses: string;
  };
  features: string[];
  ctaLabel: string;
  ctaHref: string;
}

export interface TrustPillar {
  title: string;
  description: string;
}

export interface FaqItem {
  question: string;
  answer: string;
}

export interface ProductUseCase {
  id: string;
  tag: string;
  title: string;
  summary: string;
  highlights: string[];
  metricValue: string;
  metricLabel: string;
}

export const HERO_WAVE_VIDEO_URL =
  'https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260702_135039_b04d00db-6ee2-4e2a-a7f5-b2dfd3d24fd2.mp4';

export const TRUST_CIRCUIT_VIDEO_URL =
  'https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260423_084718_72a17915-4964-4059-afcd-22d59399b72e.mp4';

export const LANDING_NAV_LINKS: LandingNavLink[] = [
  { label: 'Inicio', to: '/' },
  { label: 'Producto', to: '/producto' },
  { label: 'Planes', to: '/planes' },
  { label: 'Soporte', to: '/soporte' },
];

export const MARQUEE_ITEMS: string[] = [
  'Inventario SKU y QR',
  'Múltiples almacenes',
  'Auditoría de movimientos',
  'Reportes PDF y CSV',
  'Roles por trabajador',
  'Arquitectura multiempresa',
  'Control de suscripción',
  'Acceso 100 % en la nube',
];

export const MANIFESTO_WORDS: Array<{ text: string; emphasis?: 'white' | 'serif' }> = [
  { text: 'Tu' },
  { text: 'inventario,', emphasis: 'white' },
  { text: 'tus' },
  { text: 'almacenes', emphasis: 'white' },
  { text: 'y' },
  { text: 'tu' },
  { text: 'equipo' },
  { text: 'centralizados', emphasis: 'serif' },
  { text: 'en' },
  { text: 'la' },
  { text: 'nube.', emphasis: 'white' },
  { text: 'Control' },
  { text: 'total', emphasis: 'serif' },
  { text: 'sin' },
  { text: 'instalaciones.' },
];

export const LANDING_FEATURES: LandingFeature[] = [
  {
    id: 'inventory',
    icon: 'boxes',
    title: 'Gestión de inventario',
    description: 'Productos con SKU, código QR, fotos y estados operativos.',
  },
  {
    id: 'warehouses',
    icon: 'warehouse',
    title: 'Control de almacenes',
    description: 'Distribución clara por almacén, sede, taller o alquiler.',
  },
  {
    id: 'movements',
    icon: 'history',
    title: 'Historial de movimientos',
    description: 'Registro automático de cada cambio con fecha y usuario.',
  },
  {
    id: 'reports',
    icon: 'fileChart',
    title: 'Reportes y exportación',
    description: 'Descarga reportes de inventario y auditoría en PDF o CSV.',
  },
  {
    id: 'workers',
    icon: 'users',
    title: 'Gestión de trabajadores',
    description: 'Cuentas por rol con acceso exacto a los módulos autorizados.',
  },
  {
    id: 'plans',
    icon: 'layers',
    title: 'Control por planes',
    description: 'Monitorea el consumo de usuarios, productos y almacenes.',
  },
  {
    id: 'multitenant',
    icon: 'building',
    title: 'Multiempresa',
    description: 'Cada empresa opera en su propio entorno independiente.',
  },
  {
    id: 'security',
    icon: 'shield',
    title: 'Seguridad y acceso por roles',
    description: 'Autenticación protegida y permisos por nivel de usuario.',
  },
  {
    id: 'cloud',
    icon: 'cloud',
    title: 'Información en la nube',
    description: 'Disponible desde cualquier navegador sin servidores propios.',
  },
];

export const HOW_IT_WORKS_STEPS: HowItWorksStep[] = [
  {
    step: '01',
    title: 'La empresa crea su cuenta',
    description: 'Registra tu organización y define el código de acceso.',
  },
  {
    step: '02',
    title: 'Elige un plan',
    description: 'Selecciona la capacidad mensual acorde a tu operación.',
  },
  {
    step: '03',
    title: 'Configura su espacio',
    description: 'Organiza categorías, estados e invita a tu equipo.',
  },
  {
    step: '04',
    title: 'Administra desde la nube',
    description: 'Controla inventario, movimientos y reportes en línea.',
  },
];

export const PRICING_PLANS: PricingPlan[] = [
  {
    id: 'basic',
    name: 'Básico',
    originalPriceUsd: 39,
    priceUsd: 29,
    period: 'USD / mes',
    audience: 'Pensado para pequeños negocios',
    description: 'El favorito para ordenar el inventario desde el primer día.',
    badge: 'Más popular',
    tier: 'popular',
    limits: {
      users: '3 usuarios',
      products: '500 productos',
      warehouses: '1 almacén',
    },
    features: [
      'Hasta 3 usuarios',
      'Hasta 500 productos',
      '1 almacén',
      'Dashboard básico',
      'Historial de movimientos',
      'Reportes de inventario',
      'Soporte estándar',
    ],
    ctaLabel: 'Comenzar',
    ctaHref: '/crear-cuenta?plan=basic',
  },
  {
    id: 'professional',
    name: 'Profesional',
    originalPriceUsd: 79,
    priceUsd: 59,
    period: 'USD / mes',
    audience: 'Pensado para empresas en crecimiento',
    description: 'Mayor capacidad operativa, equipo conectado y control por área.',
    tier: 'standard',
    limits: {
      users: '10 usuarios',
      products: '2,000 productos',
      warehouses: '3 almacenes',
    },
    features: [
      'Hasta 10 usuarios',
      'Hasta 2,000 productos',
      'Hasta 3 almacenes',
      'Dashboard operativo',
      'Reportes avanzados en PDF y CSV',
      'Gestión de trabajadores',
      'Mejor control operativo',
      'Soporte prioritario',
    ],
    ctaLabel: 'Elegir plan',
    ctaHref: '/crear-cuenta?plan=professional',
  },
  {
    id: 'enterprise',
    name: 'Empresarial',
    originalPriceUsd: 300,
    priceUsd: 200,
    period: 'USD / mes',
    audience: 'Para operaciones consolidadas y multiárea',
    description: 'Máxima capacidad, dashboard más completo y soporte dedicado.',
    badge: 'Premium',
    tier: 'premium',
    limits: {
      users: '50 usuarios',
      products: '15,000 productos',
      warehouses: '10 almacenes',
    },
    features: [
      'Hasta 50 usuarios',
      'Hasta 15,000 productos',
      'Hasta 10 almacenes',
      'Dashboard más completo y avanzado',
      'Estadísticas ampliadas',
      'Mayor capacidad operativa',
      'Mejor control multiárea',
      'Prioridad alta',
      'Soporte premium',
      'Funciones empresariales escalables',
    ],
    ctaLabel: 'Elegir plan',
    ctaHref: '/crear-cuenta?plan=enterprise',
  },
];

export const TRUST_PILLARS: TrustPillar[] = [
  {
    title: 'Plataforma en la nube',
    description: 'Sin instalaciones locales ni mantenimiento técnico.',
  },
  {
    title: 'Acceso seguro',
    description: 'Sesiones protegidas con cifrado y control de credenciales.',
  },
  {
    title: 'Gestión por roles',
    description: 'Permisos separados para administrador, operador y consulta.',
  },
  {
    title: 'Información centralizada',
    description: 'Productos, almacenes y movimientos en una sola fuente.',
  },
  {
    title: 'Escalabilidad',
    description: 'Sube de plan cuando tu negocio necesite mayor capacidad.',
  },
  {
    title: 'Disponible en cualquier lugar',
    description: 'Ingresa desde oficina, almacén o teléfono móvil.',
  },
];

export const FAQ_ITEMS: FaqItem[] = [
  {
    question: '¿Qué incluye cada plan?',
    answer:
      'Todos incluyen espacio en la nube, inventario con SKU/QR, movimientos y reportes. Básico cubre 3 usuarios, 500 productos y 1 almacén; Profesional 10 usuarios, 2,000 productos y 3 almacenes; Empresarial 50 usuarios, 15,000 productos y 10 almacenes.',
  },
  {
    question: '¿Puedo cambiar de plan después?',
    answer:
      'Sí. Puedes actualizar a un plan superior en cualquier momento conservando todo tu historial, productos y usuarios.',
  },
  {
    question: '¿Cada empresa tiene sus propios datos?',
    answer:
      'Sí. Cada organización cuenta con su propio entorno aislado: base de datos, usuarios, fotos y reportes independientes.',
  },
  {
    question: '¿El sistema funciona en la nube?',
    answer:
      'Sí. Opera 100 % en la nube sin programas ni servidores propios.',
  },
  {
    question: '¿Puedo acceder desde cualquier lugar?',
    answer:
      'Sí. Tu equipo puede ingresar desde cualquier navegador en computadora, tablet o celular.',
  },
  {
    question: '¿Qué pasa si mi empresa crece?',
    answer:
      'Escalas al siguiente plan con más usuarios, productos y almacenes sin interrumpir tu operación.',
  },
];

export const PRODUCT_USE_CASES: ProductUseCase[] = [
  {
    id: 'retail',
    tag: 'Comercio y stock',
    title: 'Retail y distribuidoras',
    summary: 'Controla existencias diarias, altas con fotografía y búsquedas rápidas por SKU o QR.',
    highlights: ['Categorías con campos propios', 'Búsqueda instantánea por QR', 'Reportes PDF en un clic'],
    metricValue: '100%',
    metricLabel: 'Trazabilidad de ingresos y salidas',
  },
  {
    id: 'rental',
    tag: 'Equipos y alquiler',
    title: 'Alquiler y soporte técnico',
    summary: 'Separa equipos disponibles, en alquiler o en taller de mantenimiento sin confusiones.',
    highlights: ['Estados operativos configurables', 'Historial por número de serie', 'Control de taller'],
    metricValue: '24/7',
    metricLabel: 'Visibilidad de disponibilidad real',
  },
  {
    id: 'multi',
    tag: 'Múltiples sedes',
    title: 'Operaciones multi-almacén',
    summary: 'Visualiza el reparto de inventario entre hasta 10 almacenes desde un solo tablero.',
    highlights: ['Conteo exacto por ubicación', 'Traslados auditados por usuario', 'Cuotas por plan claras'],
    metricValue: '10',
    metricLabel: 'Almacenes simultáneos en plan Empresarial',
  },
  {
    id: 'teams',
    tag: 'Control interno',
    title: 'Equipos por roles',
    summary: 'Asigna módulos específicos a administradores, operadores de almacén y perfiles de consulta.',
    highlights: ['Permisos por módulo', 'Auditoría con IP y dispositivo', 'Sesiones seguras'],
    metricValue: '3 roles',
    metricLabel: 'Administrador, Operador y Consulta',
  },
];
