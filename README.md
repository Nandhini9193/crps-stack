# CRPS stack — Postgres + FastAPI + Next.js + XGBoost

Working implementation of the CRPS architecture. Every layer below was run
end to end against a real Postgres instance before shipping: 76,941 order lines
loaded, 28,774 feature snapshots built, a model trained and registered, 387
customers scored, and the dashboard rendering those numbers in the browser.

```
raw.order_lines ──► features.customer_snapshots ──► train.py ──► ml/artifacts/*.joblib
                                                        │
                                                        ▼
                                                    score.py
                                                        │
                                                        ▼
                          serving.customer_scores / score_drivers / supplier_impact
                                                        │
                                                        ▼
                                    FastAPI (read-only)  ──►  Next.js dashboard
```

## The architectural rule this enforces

**The API never loads a model.** XGBoost and SHAP are imported by exactly one
process — `ml/score.py`, the nightly batch job. Every API endpoint is a single
indexed `SELECT` against the `serving` schema and returns in milliseconds. If
you ever find yourself importing xgboost into `api/`, something has gone wrong.

## Quick start

Docker, everything at once:

```bash
cp .env.example .env          # change the password
docker compose up -d db       # schema in api/db/ auto-applies on first boot
docker compose run --rm -v $PWD/ml/data:/data ml python load_orders.py /data/crps_orders.csv
docker compose run --rm ml python build_features.py
docker compose run --rm ml python train.py
docker compose run --rm ml python score.py
docker compose up -d api web  # dashboard on http://localhost:3000
```

Local, without Docker:

```bash
export DATABASE_URL="postgresql+psycopg://crps:crps@localhost:5432/crps"
psql "$DATABASE_URL" -f api/db/01_schema.sql
pip install -r ml/requirements.txt && pip install -r api/requirements.txt
make pipeline      # load -> features -> train -> score
make api           # :8000
make web           # :3000  (npm install first)
```

## Layers

### Database (`api/db/01_schema.sql`)

Three schemas, one job each. `raw` mirrors the ERP export and is append-only.
`features` holds the point-in-time snapshot panel, replaced wholesale each run.
`serving` is the only thing the API touches.

Two details worth keeping:

- `ux_model_runs_active` is a partial unique index on `is_active WHERE is_active`,
  so the database itself enforces that exactly one scoring run is live.
- `ix_scores_rank ON (run_id, churn_prob DESC)` is what makes the "who might
  leave" table instant.

Loading uses `COPY`, not `INSERT` — 77k rows land in about a second. The same
applies to the snapshot write; a 60-column `to_sql(method="multi")` builds a
single enormous statement and fails.

### ML (`ml/`)

| script | does | writes |
|---|---|---|
| `load_orders.py` | CSV → `raw.order_lines` via COPY | raw |
| `build_features.py` | labels + 60 point-in-time features, 67 semi-monthly snapshots | features |
| `train.py` | temporal split, XGBoost, isotonic calibration | artifact + `model_runs` |
| `score.py` | loads artifact, scores, SHAP drivers, supplier join | all of `serving` |

Training and scoring are deliberately separate so they can run on different
schedules — retrain monthly, score nightly.

**`score.py` writes everything in one transaction and flips `is_active` last.**
If any step fails the whole run rolls back and the dashboard keeps serving
yesterday's numbers rather than a half-written run.

Current run: ROC-AUC 0.870 vs 0.787 for the `recency ÷ median gap` rule
baseline, Brier 0.018 after calibration. That calibration is why
`revenue_at_risk = annual_revenue × p` is a defensible number.

### API (`api/`)

```
GET  /api/health            db + active run check
GET  /api/kpis              four headline numbers
GET  /api/customers         ?band= &region= &search= &limit= &offset=
GET  /api/customers/{id}    detail + ranked SHAP drivers
GET  /api/revenue-at-risk   rows + totals
GET  /api/suppliers/impact  on-time %, customers, revenue exposed
GET  /api/actions           recommendations for High/Critical only
GET  /api/risk-trend        history across scoring runs
GET  /api/model             model card for the active run
POST /api/simulate          what-if arithmetic
```

The pool opens connections with `default_transaction_read_only=on`. The API
physically cannot write to the database.

One Postgres gotcha baked into the queries: optional filters are written as
`CAST(:band AS text) IS NULL OR ...`. Without the cast Postgres cannot infer the
type of a bare NULL parameter and raises `AmbiguousParameter`. The `ILIKE`
pattern is also built in Python, so no literal `%` reaches the driver.

### Frontend (`web/`)

Next.js App Router, server components, `cache: "no-store"`. Design tokens are
lifted from the original CRPS mockup into `tailwind.config.ts`, so the built app
and the design stay in sync — same blue `#2751D6`, same Manrope / Inter /
JetBrains Mono pairing, same `14px` card radius.

Routes: `/` overview, `/customers`, `/customers/[id]`, `/suppliers`, `/actions`.

`app/error.tsx` catches an unreachable API and tells the operator which command
to run, rather than showing a blank screen.

## Before this touches production

- No auth. Add SSO in front of the API and put role checks on the routes.
- `.env.example` has a placeholder password; the compose file defaults to `crps`
  if you skip it. Change it.
- `build_features.py` rebuilds all snapshots every run. Fine at this size; make
  it incremental once history is measured in years.
- `ml/artifacts/` is a local folder. Point `MODEL_DIR` at S3 or equivalent so the
  scoring job and any rollback can reach past models.
