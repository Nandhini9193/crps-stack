"""Response shapes. Keeping these explicit means the frontend has a contract
it can generate types from, and stops accidental column leakage."""
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel


class KPIs(BaseModel):
    customers_scored: int
    at_risk_customers: int
    revenue_at_risk_eur: float
    margin_at_risk_eur: float
    scored_at: Optional[date] = None
    model_version: Optional[str] = None


class Driver(BaseModel):
    rank: int
    driver: str
    contribution_pct: int


class CustomerRow(BaseModel):
    customer_id: str
    customer_name: str
    region: Optional[str] = None
    company: Optional[str] = None
    churn_prob: float
    risk_band: str
    days_since_last_order: Optional[int] = None
    median_order_gap_days: Optional[float] = None
    annual_revenue_eur: Optional[float] = None
    revenue_at_risk_eur: Optional[float] = None
    margin_at_risk_eur: Optional[float] = None
    margin_pct: Optional[float] = None
    top_driver: Optional[str] = None


class BandCount(BaseModel):
    risk_band: str
    customers: int
    revenue_at_risk_eur: float
    annual_revenue_eur: float


class CustomerSummary(BaseModel):
    """Totals behind the band filter chips, the pagination footer and the
    dashboard's band mix.

    These are aggregated in Postgres over the whole run. Counting a page of
    rows in the browser instead only ever describes that page - at 20k scored
    customers a 500-row sample says every customer is Critical.

    Always carries all four bands, zero-filled, so the filter UI keeps a stable
    shape when a search narrows the book to a single band.
    """
    total: int
    book_revenue_eur: float
    bands: list[BandCount]


class CustomerDetail(CustomerRow):
    late_rate_90d: Optional[float] = None
    recommended_action: Optional[str] = None
    scored_at: Optional[date] = None
    drivers: list[Driver] = []


class Supplier(BaseModel):
    supplier_id: str
    supplier_name: str
    on_time_pct: Optional[float] = None
    lines_90d: Optional[int] = None
    customers_served: Optional[int] = None
    revenue_at_risk_eur: Optional[float] = None


class SimulateRequest(BaseModel):
    top_n: int = 6
    budget_eur: float = 40000
    save_rate: float = 0.60


class SimulateResponse(BaseModel):
    customers_targeted: int
    revenue_in_scope_eur: float
    revenue_saved_eur: float
    margin_saved_eur: float
    cost_eur: float
    net_gain_eur: float
    roi: float


class ModelCard(BaseModel):
    run_id: int
    model_version: str
    algorithm: str
    trained_at: datetime
    scored_at: Optional[datetime] = None
    train_rows: Optional[int] = None
    train_positives: Optional[int] = None
    metrics: dict
