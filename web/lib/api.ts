/**
 * Single place the frontend talks to the API. Server components call these
 * directly, so the browser never sees the API host.
 */
const BASE = process.env.API_URL ?? "http://localhost:8000";

export type RiskBand = "Low" | "Watch" | "High" | "Critical";

export interface KPIs {
  customers_scored: number;
  at_risk_customers: number;
  revenue_at_risk_eur: number;
  margin_at_risk_eur: number;
  scored_at: string | null;
  model_version: string | null;
}

export interface CustomerRow {
  customer_id: string;
  customer_name: string;
  region: string | null;
  company: string | null;
  churn_prob: number;
  risk_band: RiskBand;
  days_since_last_order: number | null;
  median_order_gap_days: number | null;
  annual_revenue_eur: number | null;
  revenue_at_risk_eur: number | null;
  margin_at_risk_eur: number | null;
  margin_pct: number | null;
  top_driver: string | null;
}

/** How the customer list is ordered: by churn risk, or by yearly revenue. */
export type CustomerSort = "risk" | "value";

export interface Driver { rank: number; driver: string; contribution_pct: number }

export interface CustomerDetail extends CustomerRow {
  late_rate_90d: number | null;
  recommended_action: string | null;
  scored_at: string | null;
  drivers: Driver[];
}

export interface Supplier {
  supplier_id: string;
  supplier_name: string;
  on_time_pct: number | null;
  lines_90d: number | null;
  customers_served: number | null;
  revenue_at_risk_eur: number | null;
}

export interface ActionRow {
  customer_id: string;
  customer_name: string;
  risk_band: RiskBand;
  churn_prob: number;
  top_driver: string | null;
  recommended_action: string | null;
  revenue_at_risk_eur: number | null;
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API ${res.status} on ${path}: ${body.slice(0, 200)}`);
  }
  return res.json() as Promise<T>;
}

export interface Health { status: string; database: string; active_run: number | null }

export const getHealth = () => get<Health>("/api/health");
export const getKpis = () => get<KPIs>("/api/kpis");
export interface BandCount {
  risk_band: RiskBand;
  customers: number;
  revenue_at_risk_eur: number;
  annual_revenue_eur: number;
}

export interface CustomerSummary {
  total: number;
  book_revenue_eur: number;
  bands: BandCount[];
}

export interface CustomerQuery {
  band?: RiskBand | null;
  search?: string | null;
  sort?: CustomerSort;
  limit?: number;
  offset?: number;
}

/** Drops empty values so the API sees an absent filter, not an empty string. */
function queryString(params: Record<string, string | number | null | undefined>) {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value != null && value !== "") {
      qs.set(key, String(value));
    }
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

export const getCustomers = (query: CustomerQuery = {}) =>
  get<CustomerRow[]>(`/api/customers${queryString({ ...query })}`);

export const getCustomerSummary = (search?: string | null) =>
  get<CustomerSummary>(`/api/customers/summary${queryString({ search })}`);
export const getCustomer = (id: string) => get<CustomerDetail>(`/api/customers/${id}`);
export const getSuppliers = () => get<Supplier[]>("/api/suppliers/impact");
export const getActions = () => get<ActionRow[]>("/api/actions?limit=25");
/** /api/revenue-at-risk returns a narrower row than /api/customers. */
export interface ExposureRow {
  customer_id: string;
  customer_name: string;
  company: string | null;
  annual_revenue_eur: number | null;
  churn_prob: number;
  risk_band: RiskBand;
  revenue_at_risk_eur: number | null;
  margin_at_risk_eur: number | null;
}

export const getRevenueAtRisk = (limit = 25) =>
  get<{ rows: ExposureRow[]; totals: Record<string, number> }>(
    `/api/revenue-at-risk?limit=${limit}`);

export const eur = (n: number | null | undefined) =>
  n == null ? "—" : new Intl.NumberFormat("de-DE",
    { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(n);

export const pct = (n: number | null | undefined, digits = 0) =>
  n == null ? "—" : `${(n * 100).toFixed(digits)}%`;
