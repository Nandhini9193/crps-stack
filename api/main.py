"""
CRPS API.

Reads the serving schema and nothing else. No pandas, no xgboost, no shap -
the heavy work already happened in the nightly job, so every endpoint here is a
single indexed SELECT and returns in milliseconds.

    uvicorn main:app --reload --port 8000
"""
import os
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from db import q, q1, active_run_id, engine
from schemas import (BandCount, CustomerDetail, CustomerRow, CustomerSummary,
                     KPIs, ModelCard, Supplier, SimulateRequest,
                     SimulateResponse)

BANDS = ["Critical", "High", "Watch", "Low"]

# The only ORDER BY clauses the customer list will accept. The request carries a
# key, never the clause, so nothing a caller sends reaches the SQL text.
# NULLS LAST matters on the value sort: Postgres orders NULLs first on DESC,
# which would put revenue-less accounts at the top of "best customers".
SORTS = {
    "risk": "churn_prob DESC, revenue_at_risk_eur DESC",
    "value": "annual_revenue_eur DESC NULLS LAST, churn_prob DESC",
}

app = FastAPI(title="CRPS API", version="1.0",
              description="Customer Revenue Protection System")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def require_run() -> int:
    run_id = active_run_id()
    if run_id is None:
        raise HTTPException(503, "No active model run. Run ml/score.py first.")
    return run_id


@app.get("/api/health")
def health():
    try:
        with engine.connect() as cx:
            cx.exec_driver_sql("SELECT 1")
        return {"status": "ok", "database": "up", "active_run": active_run_id()}
    except Exception as exc:
        raise HTTPException(503, f"database unreachable: {exc}")


@app.get("/api/kpis", response_model=KPIs)
def kpis():
    run_id = require_run()
    row = q1("SELECT * FROM serving.v_kpis") or {}
    ver = q1("SELECT model_version FROM serving.model_runs WHERE run_id = :r",
             r=run_id)
    return KPIs(**{**row, "model_version": ver["model_version"] if ver else None})


@app.get("/api/customers", response_model=list[CustomerRow])
def customers(
    band: str | None = Query(None, description="Low | Watch | High | Critical"),
    region: str | None = None,
    search: str | None = None,
    sort: str = Query("risk", description="risk (highest churn first) | value "
                                          "(highest yearly revenue first)"),
    limit: int = Query(100, le=500),
    offset: int = 0,
):
    run_id = require_run()
    if sort not in SORTS:
        raise HTTPException(422, f"sort must be one of {', '.join(SORTS)}")
    # Optional filters are cast explicitly: Postgres cannot infer the type of a
    # bare NULL parameter and raises AmbiguousParameter. The LIKE pattern is
    # built in Python so no literal % ever reaches the driver.
    return q(f"""
        SELECT customer_id, customer_name, region, company, churn_prob, risk_band,
               days_since_last_order, median_order_gap_days, annual_revenue_eur,
               revenue_at_risk_eur, margin_at_risk_eur, margin_pct, top_driver
        FROM serving.customer_scores
        WHERE run_id = :run
          AND (CAST(:band   AS text) IS NULL OR risk_band = :band)
          AND (CAST(:region AS text) IS NULL OR region    = :region)
          AND (CAST(:pat    AS text) IS NULL OR customer_name ILIKE :pat)
        ORDER BY {SORTS[sort]}
        LIMIT :limit OFFSET :offset
    """, run=run_id, band=band, region=region,
        pat=f"%{search}%" if search else None, limit=limit, offset=offset)


@app.get("/api/customers/summary", response_model=CustomerSummary)
def customers_summary(region: str | None = None, search: str | None = None):
    """How the book splits across bands under the current search.

    Deliberately ignores `band` - the chips have to show what you would get by
    switching to a band, not what the band you are already on contains. Must
    stay declared above /api/customers/{customer_id} or FastAPI matches
    "summary" as a customer id.
    """
    run_id = require_run()
    rows = q("""
        SELECT risk_band,
               COUNT(*)                                AS customers,
               COALESCE(SUM(revenue_at_risk_eur), 0)   AS revenue_at_risk_eur,
               COALESCE(SUM(annual_revenue_eur), 0)    AS annual_revenue_eur
        FROM serving.customer_scores
        WHERE run_id = :run
          AND (CAST(:region AS text) IS NULL OR region = :region)
          AND (CAST(:pat    AS text) IS NULL OR customer_name ILIKE :pat)
        GROUP BY risk_band
    """, run=run_id, region=region,
        pat=f"%{search}%" if search else None)

    found = {r["risk_band"]: r for r in rows}
    bands = [BandCount(risk_band=b,
                       customers=found.get(b, {}).get("customers", 0),
                       revenue_at_risk_eur=found.get(b, {}).get("revenue_at_risk_eur", 0),
                       annual_revenue_eur=found.get(b, {}).get("annual_revenue_eur", 0))
             for b in BANDS]
    return CustomerSummary(
        total=sum(b.customers for b in bands),
        book_revenue_eur=sum(b.annual_revenue_eur for b in bands),
        bands=bands)


@app.get("/api/customers/{customer_id}", response_model=CustomerDetail)
def customer_detail(customer_id: str):
    run_id = require_run()
    row = q1("""SELECT * FROM serving.customer_scores
                WHERE run_id = :run AND customer_id = :cid""",
             run=run_id, cid=customer_id)
    if not row:
        raise HTTPException(404, f"No score for customer {customer_id}")
    row["drivers"] = q("""SELECT rank, driver, contribution_pct
                          FROM serving.score_drivers
                          WHERE run_id = :run AND customer_id = :cid
                          ORDER BY rank""", run=run_id, cid=customer_id)
    return row


@app.get("/api/revenue-at-risk")
def revenue_at_risk(limit: int = Query(25, le=200)):
    run_id = require_run()
    rows = q("""SELECT customer_id, customer_name, company, annual_revenue_eur,
                       churn_prob, risk_band, revenue_at_risk_eur, margin_at_risk_eur
                FROM serving.customer_scores WHERE run_id = :run
                ORDER BY revenue_at_risk_eur DESC LIMIT :limit""",
             run=run_id, limit=limit)
    totals = q1("""SELECT COALESCE(SUM(revenue_at_risk_eur),0) AS revenue_at_risk_eur,
                          COALESCE(SUM(margin_at_risk_eur),0)  AS margin_at_risk_eur
                   FROM serving.customer_scores WHERE run_id = :run""", run=run_id)
    return {"rows": rows, "totals": totals}


@app.get("/api/suppliers/impact", response_model=list[Supplier])
def supplier_impact():
    run_id = require_run()
    return q("""SELECT supplier_id, supplier_name, on_time_pct, lines_90d,
                       customers_served, revenue_at_risk_eur
                FROM serving.supplier_impact WHERE run_id = :run
                ORDER BY revenue_at_risk_eur DESC, lines_90d DESC""", run=run_id)


@app.get("/api/actions")
def actions(limit: int = Query(25, le=200)):
    run_id = require_run()
    return q("""SELECT customer_id, customer_name, risk_band, churn_prob,
                       top_driver, recommended_action, revenue_at_risk_eur
                FROM serving.customer_scores
                WHERE run_id = :run AND risk_band IN ('High','Critical')
                ORDER BY revenue_at_risk_eur DESC LIMIT :limit""",
             run=run_id, limit=limit)


@app.get("/api/risk-trend")
def risk_trend(weeks: int = Query(8, le=52)):
    """History across scoring runs. Sparse until the nightly job has run a few
    times - that is expected, not a bug."""
    return q("""SELECT scored_at, avg_churn_prob, revenue_at_risk_eur,
                       high_risk_customers
                FROM serving.v_risk_trend
                WHERE scored_at IS NOT NULL
                ORDER BY scored_at DESC LIMIT :n""", n=weeks)


@app.post("/api/simulate", response_model=SimulateResponse)
def simulate(req: SimulateRequest):
    """Arithmetic on an assumed save rate. Deliberately not a model - the
    honesty of this screen depends on the assumption being visible."""
    run_id = require_run()
    rows = q("""SELECT revenue_at_risk_eur, margin_at_risk_eur
                FROM serving.customer_scores WHERE run_id = :run
                ORDER BY revenue_at_risk_eur DESC LIMIT :n""",
             run=run_id, n=max(1, req.top_n))
    rev = sum(float(r["revenue_at_risk_eur"] or 0) for r in rows)
    mar = sum(float(r["margin_at_risk_eur"] or 0) for r in rows)
    saved, msaved = rev * req.save_rate, mar * req.save_rate
    return SimulateResponse(
        customers_targeted=len(rows),
        revenue_in_scope_eur=round(rev, 2),
        revenue_saved_eur=round(saved, 2),
        margin_saved_eur=round(msaved, 2),
        cost_eur=req.budget_eur,
        net_gain_eur=round(msaved - req.budget_eur, 2),
        roi=round(saved / req.budget_eur, 2) if req.budget_eur else 0.0,
    )


@app.get("/api/model", response_model=ModelCard)
def model_card():
    run_id = require_run()
    return q1("SELECT * FROM serving.model_runs WHERE run_id = :r", r=run_id)
