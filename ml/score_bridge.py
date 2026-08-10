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
  * top_driver and the ranked drivers come from an exact path decomposition of
    the forest (see driver_contributions), not from SHAP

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


# The four human-readable groups the dashboard shows under "Why the risk is
# high". Every model feature belongs to exactly one group - the assertion below
# fails the run rather than silently dropping a feature's contribution if
# build_features.py adds one.
DRIVER_GROUPS = {
    "Ordering less often": [
        "total_orders", "total_revenue", "total_quantity", "avg_order_value",
        "orders_per_month", "revenue_per_order", "quantity_per_order",
        "orders_30", "revenue_30", "quantity_30",
        "orders_90", "revenue_90", "quantity_90",
        "orders_180", "revenue_180", "quantity_180",
        "orders_365", "revenue_365", "quantity_365",
    ],
    "Late deliveries": ["avg_ship_lag", "late_shipments"],
    "Price / margin friction": [
        "total_margin", "avg_margin", "margin_percent",
        "margin_30", "margin_90", "margin_180", "margin_365",
    ],
    "Account profile": ["region", "company", "total_products", "customer_tenure_days"],
}


def driver_contributions(model, X):
    """Per-customer, per-feature contribution to the predicted churn probability.

    This is the exact path decomposition of a tree ensemble (Saabas): walking a
    sample down one tree, every step from a parent node to a child changes the
    class-1 proportion, and that change is attributed to the feature the parent
    split on. Summing the steps gives

        prediction = root_value + sum(feature contributions)

    exactly, per tree, then averaged over the forest. The assertion at the end
    checks that identity against predict_proba rather than trusting it.

    Why not SHAP: TreeSHAP is O(trees x leaves x depth^2) per row. This forest is
    200 unpruned trees averaging 1,580 leaves at depth 36, so a full SHAP pass
    over 20k customers is ~1e13 operations. The path decomposition is O(depth)
    per tree - it runs in seconds - and is a genuine attribution of the model's
    own output, not a heuristic over the inputs.

    Returns a (samples x features) array in model.feature_names_in_ order.
    """
    total = np.zeros((X.shape[0], X.shape[1]), dtype=np.float64)
    values = X.to_numpy(dtype=np.float32)

    for estimator in model.estimators_:
        tree = estimator.tree_
        # Class-1 proportion at every node.
        counts = tree.value[:, 0, :]
        node_prob = counts[:, 1] / counts.sum(axis=1)

        # parent[child] and the feature the parent split on.
        parent = np.full(tree.node_count, -1, dtype=np.int64)
        parent[tree.children_left[tree.children_left != -1]] = \
            np.nonzero(tree.children_left != -1)[0]
        parent[tree.children_right[tree.children_right != -1]] = \
            np.nonzero(tree.children_right != -1)[0]

        internal = parent >= 0
        delta = np.zeros(tree.node_count)
        delta[internal] = node_prob[internal] - node_prob[parent[internal]]

        # (nodes x features): the step taken at each node, on the feature that
        # caused it. A sparse path matrix times this sums each sample's steps.
        step = np.zeros((tree.node_count, X.shape[1]))
        step[np.nonzero(internal)[0], tree.feature[parent[internal]]] = delta[internal]

        total += estimator.decision_path(values) @ step

    return total / len(model.estimators_)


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
# ---- why each score is what it is -----------------------------------------
missing = set(model.feature_names_in_) - {f for g in DRIVER_GROUPS.values() for f in g}
if missing:
    raise SystemExit(f"features not assigned to a driver group: {sorted(missing)}")

print("decomposing forest paths for driver attribution...")
contrib = pd.DataFrame(driver_contributions(model, X), columns=model.feature_names_in_)

# The decomposition is exact, so this must hold. If it does not, the tree walk
# is wrong and the drivers would be quietly meaningless.
root = np.mean([e.tree_.value[0, 0, 1] / e.tree_.value[0, 0].sum()
                for e in model.estimators_])
drift = float(np.abs(root + contrib.sum(axis=1) - prob).max())
if drift > 1e-6:
    raise SystemExit(f"path decomposition does not reconstruct predict_proba "
                     f"(max drift {drift:.3g}) - refusing to write drivers")
print(f"attribution reconstructs predict_proba exactly (max drift {drift:.2g})")

grouped = pd.DataFrame({g: contrib[cols].sum(axis=1)
                        for g, cols in DRIVER_GROUPS.items()})
# Only what pushed risk UP is a "driver". Shares are of that upward push.
up = grouped.clip(lower=0)
share = (up.div(up.sum(axis=1).replace(0, np.nan), axis=0) * 100).fillna(0).round()

ranked = share.to_numpy().argsort(axis=1)[:, ::-1]
group_names = np.array(share.columns)
scores["top_driver"] = np.where(share.to_numpy().max(axis=1) > 0,
                                group_names[ranked[:, 0]], None)
scores["recommended_action"] = [
    recommend(d, b, r) for d, b, r in
    zip(scores.top_driver, scores.risk_band, scores.annual_revenue_eur)]

driver_rows = []
for i, cid in enumerate(scores.customer_id):
    for rank, col in enumerate(ranked[i], 1):
        pct_val = share.iat[i, col]
        if pct_val > 0:
            driver_rows.append({"run_id": None, "customer_id": cid, "rank": rank,
                                "driver": group_names[col],
                                "contribution_pct": int(pct_val)})
drivers = pd.DataFrame(driver_rows)
print(f"{len(drivers):,} driver rows for "
      f"{drivers.customer_id.nunique():,} customers")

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

    # After customer_scores: score_drivers has a composite FK onto it.
    drivers["run_id"] = run_id
    drivers.to_sql("score_drivers", cx, schema="serving",
                   if_exists="append", index=False, chunksize=5000)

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
