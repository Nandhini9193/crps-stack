"""
CRPS pipeline step 3 - train, validate, calibrate, register.

Reads features.customer_snapshots, writes a joblib artifact to MODEL_DIR and a
row in serving.model_runs. Does NOT write scores - that is score.py's job, so
training and nightly scoring can run on different schedules.

The run is registered with is_active = false. score.py activates it only after
it has successfully written a complete set of scores, so the API never sees a
half-populated run.
"""
import json
import os
import pathlib
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from sqlalchemy import text
from sklearn.calibration import CalibratedClassifierCV
from sklearn.frozen import FrozenEstimator
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from db import engine

MODEL_DIR = pathlib.Path(os.getenv("MODEL_DIR", "./artifacts"))
MODEL_DIR.mkdir(parents=True, exist_ok=True)
TRAIN_END = os.getenv("TRAIN_END", "2025-03-31")
VAL_END = os.getenv("VAL_END", "2025-09-30")
PCLIP = (0.002, 0.92)

eng = engine()
snap = pd.read_sql(text("SELECT * FROM features.customer_snapshots"),
                   eng, parse_dates=["snapshot_date"])
if snap.empty:
    raise SystemExit("features.customer_snapshots is empty - run build_features.py first")

SCORE_DATE = snap.snapshot_date.max()
ID_COLS = ["customer_id", "customer_name", "snapshot_date", "churned"]
CAT = ["region", "company"]
NUM = [c for c in snap.columns if c not in ID_COLS + CAT]

X = snap[NUM + CAT].copy()
for c in CAT:
    X[c] = X[c].astype("category")
X = X.replace([np.inf, -np.inf], np.nan)

lab = snap[snap.snapshot_date < SCORE_DATE]
tr = lab.snapshot_date <= TRAIN_END
va = (lab.snapshot_date > TRAIN_END) & (lab.snapshot_date <= VAL_END)
te = lab.snapshot_date > VAL_END
Xtr, ytr = X.loc[lab.index[tr]], lab.churned[tr].astype(int)
Xva, yva = X.loc[lab.index[va]], lab.churned[va].astype(int)
Xte, yte = X.loc[lab.index[te]], lab.churned[te].astype(int)
print(f"train {len(ytr):,} ({ytr.mean():.2%})  val {len(yva):,} ({yva.mean():.2%})"
      f"  test {len(yte):,} ({yte.mean():.2%})")


def prec_at_k(y, p, k=50):
    return float(np.asarray(y)[np.argsort(-np.asarray(p))[:k]].mean())


clf = xgb.XGBClassifier(
    n_estimators=1200, learning_rate=0.03, max_depth=3, min_child_weight=12,
    subsample=0.8, colsample_bytree=0.6, reg_lambda=6.0, reg_alpha=0.5, gamma=0.5,
    scale_pos_weight=float((ytr == 0).sum() / max(1, (ytr == 1).sum())),
    eval_metric="aucpr", enable_categorical=True, tree_method="hist",
    early_stopping_rounds=60, random_state=7)
clf.fit(Xtr, ytr, eval_set=[(Xva, yva)], verbose=False)

cal = CalibratedClassifierCV(FrozenEstimator(clf), method="isotonic")
cal.fit(Xva, yva)
p_te = np.clip(cal.predict_proba(Xte)[:, 1], *PCLIP)

base = float(yte.mean())
metrics = {
    "pr_auc": round(float(average_precision_score(yte, p_te)), 4),
    "roc_auc": round(float(roc_auc_score(yte, p_te)), 4),
    "precision_at_50": round(prec_at_k(yte, p_te), 4),
    "lift_at_50": round(prec_at_k(yte, p_te) / base, 2),
    "brier": round(float(brier_score_loss(yte, p_te)), 5),
    "test_base_rate": round(base, 4),
    # the baseline every reviewer asks about: "is this better than a rule?"
    "rule_baseline_roc_auc": round(
        float(roc_auc_score(yte, Xte.recency_ratio.fillna(0).clip(0, 10))), 4),
    "train_window_end": TRAIN_END,
    "val_window_end": VAL_END,
}
print(json.dumps(metrics, indent=2))

version = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
path = MODEL_DIR / f"crps-{version}.joblib"
joblib.dump({"calibrated": cal, "raw": clf, "columns": list(X.columns),
             "categorical": CAT, "prob_clip": PCLIP, "version": version}, path)

with eng.begin() as cx:
    run_id = cx.execute(text("""
        INSERT INTO serving.model_runs
            (model_version, algorithm, artifact_path, train_rows,
             train_positives, metrics, is_active)
        VALUES (:v, 'xgboost+isotonic', :p, :n, :k, CAST(:m AS jsonb), false)
        RETURNING run_id"""),
        {"v": version, "p": str(path), "n": int(len(ytr)),
         "k": int(ytr.sum()), "m": json.dumps(metrics)}).scalar()

print(f"\nregistered run_id={run_id} version={version}")
print(f"artifact: {path}")
print("run score.py to score customers and activate this run")
