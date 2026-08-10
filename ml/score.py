"""
CRPS pipeline step 4 - the nightly scoring job.

This is the ONLY process that writes to the serving schema, and the only one
that loads XGBoost. The API never imports a model.

Everything happens in one transaction: write scores, drivers and supplier
impact, then flip is_active. If any step fails the whole thing rolls back and
the dashboard keeps serving yesterday's numbers instead of a half-written run.
"""
import os
import numpy as np
import pandas as pd
import joblib
import shap
from sqlalchemy import text

from db import engine

PCLIP = (0.002, 0.92)
BANDS = ([-0.01, 0.04, 0.10, 0.25, 1.0], ["Low", "Watch", "High", "Critical"])

DRIVER_GROUPS = {
    "Ordering less often": ["days_since_last", "recency_ratio", "mii_365", "mii_std",
                            "orders_30", "orders_90", "orders_180", "orders_365",
                            "orders_p90", "orders_p365", "orders_ratio",
                            "lines_30", "lines_90", "lines_180", "lines_365",
                            "lines_p90", "lines_p365", "rev_30", "rev_90", "rev_180",
                            "rev_365", "rev_p90", "rev_p365", "rev_ratio",
                            "aov_90", "aov_p90", "aov_ratio", "prods_30", "prods_90",
                            "prods_180", "prods_365", "prods_p90", "prods_p365",
                            "prods_ratio"],
    "Late deliveries": ["lag_30", "lag_90", "lag_180", "lag_365", "lag_p90", "lag_p365",
                        "late_rate_30", "late_rate_90", "late_rate_180",
                        "late_rate_365", "late_rate_p90", "late_rate_p365",
                        "lag_delta", "late_rate_delta", "bad_supplier_share",
                        "n_suppliers_90"],
    "Price / margin friction": ["margin_30", "margin_90", "margin_180", "margin_365",
                                "margin_p90", "margin_p365", "margin_pct_90",
                                "margin_pct_365", "margin_pct_delta"],
    "Account profile": ["tenure_days", "region", "company"],
}


def recommend(top_driver, band, revenue):
    if band in ("Low", "Watch"):
        return "Monitor - no action needed this cycle."
    if top_driver == "Late deliveries":
        return ("Expedite open lines and offer a guaranteed-slot commitment; "
                "escalate the supplier if lateness persists.")
    if top_driver == "Ordering less often":
        return ("Account manager call this week; check for a competitor trial "
                "and propose a reorder schedule." if revenue > 40000 else
                "Send a reactivation offer and confirm their current parts mix.")
    if top_driver == "Price / margin friction":
        return "Review pricing tier; offer a volume rebate, not a blanket discount."
    return "Account review - assign an owner and diagnose before discounting."


eng = engine()

# ---- pick the run to score with: explicit RUN_ID, else the newest trained ---
with eng.connect() as cx:
    run_id = os.getenv("RUN_ID")
    row = cx.execute(text("""
        SELECT run_id, model_version, artifact_path FROM serving.model_runs
        WHERE (CAST(:rid AS bigint) IS NULL OR run_id = CAST(:rid AS bigint))
        ORDER BY trained_at DESC LIMIT 1"""), {"rid": run_id}).first()
if row is None:
    raise SystemExit("no model runs found - run train.py first")
run_id, version, artifact_path = row
art = joblib.load(artifact_path)
print(f"scoring with run_id={run_id} version={version}")

# ---- the live snapshot is the one the feature builder left unlabelled -------
snap = pd.read_sql(text("""
    SELECT * FROM features.customer_snapshots
    WHERE snapshot_date = (SELECT max(snapshot_date) FROM features.customer_snapshots)
"""), eng, parse_dates=["snapshot_date"])
if snap.empty:
    raise SystemExit("no live snapshot found - run build_features.py first")

X = snap[art["columns"]].copy()
for c in art["categorical"]:
    X[c] = X[c].astype("category")
X = X.replace([np.inf, -np.inf], np.nan)

prob = np.clip(art["calibrated"].predict_proba(X)[:, 1], *PCLIP)
band = pd.cut(prob, BANDS[0], labels=BANDS[1]).astype(str)

scores = pd.DataFrame({
    "run_id": run_id,
    "customer_id": snap.customer_id,
    "customer_name": snap.customer_name,
    "region": snap.region,
    "company": snap.company,
    "scored_at": snap.snapshot_date.dt.date,
    "churn_prob": prob.round(4),
    "risk_band": band,
    "days_since_last_order": snap.days_since_last.fillna(0).astype(int),
    "median_order_gap_days": snap.mii_365.round(1),
    "annual_revenue_eur": snap.rev_365.fillna(0).round(2),
    "margin_pct": snap.margin_pct_365.round(3),
    "late_rate_90d": snap.late_rate_90.round(3),
})
scores["revenue_at_risk_eur"] = (scores.annual_revenue_eur * prob).round(2)
scores["margin_at_risk_eur"] = (scores.revenue_at_risk_eur *
                                scores.margin_pct.fillna(0)).round(2)

# ---- SHAP on the raw booster, grouped into four human-readable drivers -----
sv = pd.DataFrame(shap.TreeExplainer(art["raw"]).shap_values(X), columns=X.columns)
grp = pd.DataFrame({g: sv[[c for c in cols if c in sv.columns]].sum(axis=1)
                    for g, cols in DRIVER_GROUPS.items()})
pos = grp.clip(lower=0)                      # only contributions that raise risk
pct = (pos.div(pos.sum(axis=1).replace(0, np.nan), axis=0) * 100).fillna(0).round(0)

rows = []
for i, cid in enumerate(scores.customer_id):
    ranked = pct.iloc[i].sort_values(ascending=False)
    for rank, (driver, val) in enumerate(ranked.items(), 1):
        if val > 0:
            rows.append({"run_id": run_id, "customer_id": cid, "rank": rank,
                         "driver": driver, "contribution_pct": int(val)})
drivers = pd.DataFrame(rows)
top = drivers[drivers["rank"] == 1].set_index("customer_id").driver
scores["top_driver"] = scores.customer_id.map(top)
scores["recommended_action"] = [
    recommend(d, b, r) for d, b, r in
    zip(scores.top_driver, scores.risk_band, scores.annual_revenue_eur)]

# ---- supplier impact: a join, no model involved ----------------------------
sup = pd.read_sql(text("""
    WITH win AS (
        SELECT * FROM raw.v_lines
        WHERE order_date > (SELECT max(order_date) - INTERVAL '90 days'
                            FROM raw.order_lines)
    )
    SELECT supplier_id, supplier_name,
           ROUND(100 * (1 - AVG(is_late)::numeric), 1) AS on_time_pct,
           COUNT(*)                                    AS lines_90d,
           COUNT(DISTINCT customer_id)                 AS customers_served,
           ARRAY_AGG(DISTINCT customer_id)             AS customer_ids
    FROM win GROUP BY supplier_id, supplier_name
"""), eng)
rar = scores.set_index("customer_id").revenue_at_risk_eur
sup["revenue_at_risk_eur"] = sup.customer_ids.apply(
    lambda ids: float(rar.reindex(ids).fillna(0).sum())).round(2)
sup["run_id"] = run_id
sup = sup.drop(columns=["customer_ids"]).sort_values("on_time_pct")

# ---- write everything, then activate, in one transaction -------------------
with eng.begin() as cx:
    cx.execute(text("DELETE FROM serving.customer_scores WHERE run_id = :r"),
               {"r": run_id})
    cx.execute(text("DELETE FROM serving.supplier_impact WHERE run_id = :r"),
               {"r": run_id})
    scores.to_sql("customer_scores", cx, schema="serving",
                  if_exists="append", index=False, chunksize=1000, method="multi")
    drivers.to_sql("score_drivers", cx, schema="serving",
                   if_exists="append", index=False, chunksize=2000, method="multi")
    sup.to_sql("supplier_impact", cx, schema="serving",
               if_exists="append", index=False)
    cx.execute(text("UPDATE serving.model_runs SET is_active = false WHERE is_active"))
    cx.execute(text("""UPDATE serving.model_runs
                       SET is_active = true, scored_at = now()
                       WHERE run_id = :r"""), {"r": run_id})

hi = scores[scores.risk_band.isin(["High", "Critical"])]
print(f"scored {len(scores)} customers | {len(hi)} high/critical | "
      f"EUR {hi.revenue_at_risk_eur.sum():,.0f} revenue at risk")
print(f"worst supplier: {sup.iloc[0].supplier_name} "
      f"({sup.iloc[0].on_time_pct}% on time)")
print(f"run {run_id} is now active - the API will serve it")
