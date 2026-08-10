"""
Bridge scoring step: new feature/model pipeline -> old serving schema.

The rewritten build_features.py / train.py produce a plain RandomForest pickle
(ml/artifacts/churn_model.pkl) plus label encoders, but the API still reads the
serving.* tables that the original score.py populated. score.py cannot run
against the new pipeline - it expects the old snapshot columns, the old
artifact dict and a serving.model_runs row that train.py no longer writes.

This script fills that gap so the stack can be run end to end. It is a bridge,
not a replacement for a real scoring job:

  * probabilities come straight from RandomForest.predict_proba - they are NOT
    calibrated, so treat them as a ranking, not as a literal churn likelihood
  * risk bands use even quartile cutoffs suited to this roughly balanced label
    (68% positive), not the rare-event cutoffs the original score.py used
  * top_driver is a transparent rule over the features, not SHAP
  * serving.score_drivers is left empty - per-customer SHAP on a 20k-row forest
    is not worth the runtime here

Supplier impact IS populated, with one column deliberately blank. See
SUPPLIER_SQL below for why on_time_pct cannot be computed from this data.
"""
import json
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text

from db import engine

ARTIFACT = Path("ml/artifacts/churn_model.pkl")
ENCODERS = Path("ml/artifacts/label_encoders.pkl")

# Cutoffs for a roughly balanced classifier. The original score.py used
# rare-event cutoffs (0.04 / 0.10 / 0.25) which would put nearly every customer
# in Critical under this label definition.
BAND_EDGES = [-0.01, 0.25, 0.50, 0.75, 1.0]
BAND_NAMES = ["Low", "Watch", "High", "Critical"]

# Columns train.py drops before fitting. Kept in sync deliberately - if the
# feature builder changes, this list has to change with it.
DROP_COLUMNS = ["customer_id", "customer_name", "first_order_date",
                "last_order_date", "days_since_last_order", "churned"]


# Which suppliers are entangled with the revenue we are about to lose.
#
# The link is sales -> item_cross -> supplier: a customer bought an item, and
# item_cross says which suppliers supply that item. Those flags that would tell
# us WHICH one filled the order (is_priority, is_alternative) are constant 1 on
# all 2.3M rows, so a line is attributed to every supplier of its item. About
# 30% of items have more than one supplier, so lines_90d is an upper bound on
# what any one supplier handled. Revenue exposure is already a distinct-customer
# sum and double-counts across suppliers by design - that is the question it
# answers ("how much at-risk revenue touches this supplier").
#
# on_time_pct stays NULL. sales.shipment_date is earlier than sales.date on 76%
# of lines and ranges back to 2019 while orders start in 2024, so it is not the
# fulfilment date of that order line and no delivery SLA can be derived from it.
# Two lines out of 6.1M come out "late" under the pipeline's 5-day rule, which
# would render as a meaningless 100% on-time for every supplier. A blank column
# is honest; a fabricated 100% is not.
SUPPLIER_SQL = """
INSERT INTO serving.supplier_impact
    (run_id, supplier_id, supplier_name, on_time_pct, lines_90d,
     customers_served, revenue_at_risk_eur)
WITH win AS (
    SELECT customer_id, company_item_id
    FROM sales
    WHERE date::date > (SELECT max(date::date) FROM sales) - INTERVAL '90 days'
),
attributed AS (
    SELECT ic.supplier AS supplier_id, w.customer_id
    FROM win w
    JOIN item_cross ic USING (company_item_id)
),
agg AS (
    SELECT supplier_id,
           COUNT(*)                    AS lines_90d,
           COUNT(DISTINCT customer_id) AS customers_served
    FROM attributed
    GROUP BY supplier_id
),
exposure AS (
    SELECT pair.supplier_id,
           COALESCE(SUM(cs.revenue_at_risk_eur), 0) AS revenue_at_risk_eur
    FROM (SELECT DISTINCT supplier_id, customer_id FROM attributed) pair
    LEFT JOIN serving.customer_scores cs
           ON cs.run_id = :run
          AND cs.customer_id = pair.customer_id::text
    GROUP BY pair.supplier_id
)
SELECT :run,
       agg.supplier_id::text,
       COALESCE(sup.name, 'Supplier ' || agg.supplier_id::text),
       NULL::real,
       agg.lines_90d,
       agg.customers_served,
       exposure.revenue_at_risk_eur
FROM agg
JOIN exposure USING (supplier_id)
LEFT JOIN supplier sup ON sup.supplier_id = agg.supplier_id
"""


def recommend(top_driver: str, band: str, revenue: float) -> str:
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


def top_driver(row: pd.Series, median_gap: float, median_margin: float) -> str:
    """Rule over the features, ranked by how far each signal sits from normal."""
    signals = {
        "Ordering less often": (row.days_since_last_order or 0) / max(median_gap, 1),
        "Late deliveries": ((row.late_shipments or 0) /
                            max(row.total_orders or 1, 1)) * 10,
        "Price / margin friction": (median_margin /
                                    max(row.margin_percent or median_margin, 0.01)),
    }
    best = max(signals, key=signals.get)
    return best if signals[best] > 1.0 else "Account profile"


eng = engine()

model = joblib.load(ARTIFACT)
encoders = joblib.load(ENCODERS)
print(f"loaded {ARTIFACT} ({type(model).__name__})")

snap = pd.read_sql(text("SELECT * FROM features.customer_snapshots"), eng)
if snap.empty:
    raise SystemExit("features.customer_snapshots is empty - run build_features.py")
print(f"scoring {len(snap):,} customers")

# ---- rebuild the feature matrix exactly the way train.py did ---------------
X = snap.drop(columns=DROP_COLUMNS)
for col, encoder in encoders.items():
    known = set(encoder.classes_)
    values = X[col].astype(str).where(lambda s: s.isin(known), encoder.classes_[0])
    X[col] = encoder.transform(values)

X = X.replace([np.inf, -np.inf], np.nan)
numeric = X.select_dtypes(include=["number"]).columns
X[numeric] = X[numeric].fillna(0)

if hasattr(model, "feature_names_in_"):
    X = X.reindex(columns=model.feature_names_in_, fill_value=0)

prob = model.predict_proba(X)[:, 1]
band = pd.cut(prob, BAND_EDGES, labels=BAND_NAMES).astype(str)

# build_features.py divides margin by revenue without guarding a near-zero
# denominator, so a handful of rows carry margins of 1e14. Clip to a plausible
# fraction - otherwise margin_at_risk_eur overflows NUMERIC(14,2).
bad_margin = int((snap.margin_percent.abs() > 1).sum())
if bad_margin:
    print(f"warning: clipping {bad_margin} implausible margin_percent values "
          f"(max {snap.margin_percent.abs().max():.3g}) to [-1, 1]")
snap["margin_percent"] = snap.margin_percent.clip(-1, 1)

median_gap = float(snap.days_since_last_order.median() or 1)
median_margin = float(snap.margin_percent.median() or 0.2)

scores = pd.DataFrame({
    "customer_id": snap.customer_id.astype(str),
    "customer_name": snap.customer_name.fillna("(unnamed)").astype(str),
    "region": snap.region,
    "company": snap.company,
    "scored_at": date.today(),
    "churn_prob": prob.round(4),
    "risk_band": band,
    "days_since_last_order": snap.days_since_last_order.fillna(0).astype(int),
    "median_order_gap_days": (snap.customer_tenure_days /
                              snap.total_orders.replace(0, np.nan)).round(1),
    "annual_revenue_eur": snap.revenue_365.fillna(0).round(2),
    "margin_pct": snap.margin_percent.round(4),
    "late_rate_90d": (snap.late_shipments /
                      snap.total_orders.replace(0, np.nan)).fillna(0).round(4),
})
scores["revenue_at_risk_eur"] = (scores.annual_revenue_eur * prob).round(2)
scores["margin_at_risk_eur"] = (scores.revenue_at_risk_eur *
                                scores.margin_pct.fillna(0)).round(2)
scores["top_driver"] = snap.apply(top_driver, axis=1,
                                  median_gap=median_gap,
                                  median_margin=median_margin)
scores["recommended_action"] = [
    recommend(d, b, r) for d, b, r in
    zip(scores.top_driver, scores.risk_band, scores.annual_revenue_eur)]

# ---- register the run, write the scores, activate last, one transaction ----
metrics = {"note": "bridge run - uncalibrated RandomForest probabilities",
           "positive_rate": round(float(snap.churned.mean()), 4)}

with eng.begin() as cx:
    run_id = cx.execute(text("""
        INSERT INTO serving.model_runs
            (model_version, algorithm, artifact_path, train_rows,
             train_positives, metrics, is_active)
        VALUES (:v, :a, :p, :n, :pos, CAST(:m AS jsonb), false)
        RETURNING run_id"""),
        {"v": f"bridge-{date.today():%Y%m%d}",
         "a": type(model).__name__,
         "p": str(ARTIFACT),
         "n": len(snap),
         "pos": int(snap.churned.sum()),
         "m": json.dumps(metrics)}).scalar_one()

    scores.insert(0, "run_id", run_id)
    scores.to_sql("customer_scores", cx, schema="serving",
                  if_exists="append", index=False, chunksize=1000)

    suppliers = cx.execute(text(SUPPLIER_SQL), {"run": run_id}).rowcount

    cx.execute(text("UPDATE serving.model_runs SET is_active = false WHERE is_active"))
    cx.execute(text("""UPDATE serving.model_runs
                       SET is_active = true, scored_at = now()
                       WHERE run_id = :r"""), {"r": run_id})

hi = scores[scores.risk_band.isin(["High", "Critical"])]
print(f"scored {len(scores):,} customers | {len(hi):,} high/critical | "
      f"EUR {hi.revenue_at_risk_eur.sum():,.0f} revenue at risk")
print(f"{suppliers} suppliers linked to at-risk revenue "
      f"(on_time_pct left NULL - not derivable from this data)")
print(f"run {run_id} is now active - the API will serve it")
print("note: serving.score_drivers is empty")
