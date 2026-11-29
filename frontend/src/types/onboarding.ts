export type OnboardingStep = 1 | 2 | 3 | 4;

export type SimulatedPaymentMethod = 'card_sim' | 'transfer_sim' | 'order_sim';

export interface OnboardingFormData {
  adminFullName: string;
  companyName: string;
  companyCode: string;
  email: string;
  username: string;
  password: string;
  confirmPassword: string;
  acceptTerms: boolean;
}

export interface PublicPlanApi {
  id: 'basic' | 'professional' | 'enterprise' | string;
  name: string;
  tagline?: string;
  price_monthly_usd: number;
  compare_at_usd?: number;
  users: number;
  products: number;
  warehouses: number;
  popular?: boolean;
  benefits?: string[];
}

export interface PublicRegistrationPayload {
  admin_full_name: string;
  company_name: string;
  company_code: string;
  email: string;
  username: string;
  password: string;
  plan_id: 'basic' | 'professional' | 'enterprise';
  cycle: 'monthly' | 'annual';
  payment_method: SimulatedPaymentMethod;
  simulated_payment_confirmed: true;
  accept_terms: true;
}

export interface PublicRegistrationResponse {
  company: {
    id: string;
    name: string;
    active: boolean;
    plan_id: 'basic' | 'professional' | 'enterprise' | string;
    cycle: 'monthly' | 'annual' | string;
    starts: string;
    expires: string;
    status: string;
  };
  plan: PublicPlanApi;
  admin: {
    full_name: string;
    username: string;
    email: string;
    role: string;
    login_identifier: string;
  };
  payment: {
    mode: 'simulated' | string;
    method: SimulatedPaymentMethod;
    reference: string;
    amount_usd: number;
    real_charge_usd: number;
  };
  dashboard_route: '/app' | '/empresa' | string;
}
