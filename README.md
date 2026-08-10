# CRPS — Customer Revenue Protection System

Postgres + FastAPI + Next.js + scikit-learn. A batch pipeline turns an ERP
export into a per-customer churn score, and a read-only dashboard shows who is
about to stop buying, what they are worth, and which suppliers are entangled
with that revenue.

Last full run: 11 cleaned CSV extracts (~19.4M rows) loaded, **20,766 customer
snapshots** built from 32 features, a RandomForest trained and registered, every
customer scored, and 205 suppliers linked to at-risk revenue.

```
data_pipeline/cleaned/*.csv
        │  load_to_postgres.py
        ▼
public.sales / customer / purchase / supplier / item_cross / ...
        │  build_features.py          (32 features, 90-day forward label)
        ▼
features.customer_snapshots
        │  train.py                   (RandomForest → ml/artifacts/*.pkl)
        ▼
    churn_model.pkl + label_encoders.pkl
        │  score_bridge.py            (one transaction, is_active flipped last)
        ▼
serving.model_runs / customer_scores / supplier_impact
        │
        ▼
FastAPI (read-only)  ──►  Next.js dashboard
```

## The architectural rule this enforces

**The API never loads a model.** scikit-learn is imported by exactly one
process — `ml/score_bridge.py`, the batch scoring job. Every API endpoint is a
single indexed `SELECT` against the `serving` schema and returns in
milliseconds. If you find yourself importing a model into `api/`, something has
gone wrong.

## Before you start: you need the data

The pipeline reads 11 cleaned CSVs from `data_pipeline/cleaned/`. **They are not
in this repository** — they are ~4.8 GB and `.gitignore`d. A fresh clone cannot
run the quick start until those files are in place:

```
Customer.csv  Sales.csv  Purchase.csv  Supplier.csv  Stock.csv
Customer_orders.csv  Item cross.csv  Part number.csv
Region_Company.csv  CPB.csv  CPG.csv
```

If you have the raw extracts instead, `data_pipeline/clean_data.py` produces the
cleaned set — but see *Known gaps* first, its input path is wrong.

## Quick start (Docker)

```bash
cp .env.example .env          # change the password before anything leaves your laptop
docker compose up -d db       # schema in api/db/ auto-applies on first boot
```

The ML scripts use repo-root-relative paths (`data_pipeline/cleaned`,
`ml/artifacts`), so they are run with the repo mounted at `/repo` rather than
from inside `ml/`:

```bash
# A function, not a variable: zsh does not word-split variables, so the usual
# ML="docker compose run ..." shorthand silently fails on a default macOS shell.
ml() { docker compose run --rm -v "$PWD:/repo" -w /repo -e PYTHONPATH=/repo/ml ml python "$@"; }

ml ml/load_to_postgres.py      # cleaned CSVs → public tables
ml ml/build_features.py        # → features.customer_snapshots
ml ml/train.py                 # → ml/artifacts/churn_model.pkl
ml ml/score_bridge.py          # → serving.*, activates the run

docker compose up -d api web   # API on :8000, dashboard on :3000
```

`make load features train score` wraps the same four steps.

If port 3000 is already taken, add a `docker-compose.override.yml`:

```yaml
services:
  web:
    ports: !override ["3001:3000"]
```

Retraining and scoring are separate on purpose — retrain monthly, score nightly.
Re-running `score_bridge.py` alone creates a new run and flips it live.

## Layers

### Database (`api/db/01_schema.sql`)

Four groups of tables, one job each:

- `public` — the loaded CSV extracts, replaced wholesale by `load_to_postgres.py`
- `features` — the snapshot panel the model trains and scores on
- `serving` — the only thing the API touches

Two details worth keeping:

- `ux_model_runs_active` is a partial unique index on `is_active WHERE is_active`,
  so the database itself enforces that exactly one scoring run is live.
- `ix_scores_rank ON (run_id, churn_prob DESC)` is what makes the "who might
  leave" table instant across 20k rows.

### ML (`ml/`)

| script | does | writes |
|---|---|---|
| `load_to_postgres.py` | 11 cleaned CSVs → `public.*` | public |
| `build_features.py` | 32 features + 90-day forward label | `features.customer_snapshots` |
| `train.py` | train/test split, RandomForest, label encoders | `ml/artifacts/*.pkl` |
| `score_bridge.py` | scores everyone, attributes drivers, links suppliers | all of `serving` |

**`score_bridge.py` writes everything in one transaction and flips `is_active`
last.** If any step fails the whole run rolls back and the dashboard keeps
serving the previous run rather than a half-written one.

#### How the score is calculated

1. **Freeze the clock.** Features are measured at a snapshot date 90 days before
   the last order in the data, so the model cannot see the window it predicts.
2. **Describe the customer.** 32 features: orders, revenue, margin and quantity
   over rolling 30 / 90 / 180 / 365-day windows, plus tenure, days since last
   order, shipping lag, late shipments, product breadth and region.
3. **Label.** `churned = 1` if the customer placed no order at all in the 90 days
   *after* the snapshot.
4. **Score.** The share of trees in the forest voting "will not order again".

Held-out performance: **accuracy 0.87, F1 0.91** on 4,154 test rows.

#### Why a score is what it is

`score_bridge.py` decomposes the forest's own output per customer. Walking a
sample down a tree, each step from a parent to a child changes the class-1
proportion, and that change belongs to the feature the parent split on. Summing
the steps gives `prediction = root_value + Σ contributions`, exactly, then
averaged over the trees — the script asserts that identity against
`predict_proba` and refuses to write drivers if it drifts.

The 32 feature contributions are folded into four groups — *Ordering less often*,
*Late deliveries*, *Price / margin friction*, *Account profile* — and only the
positive ones count, so the percentages are shares of what pushed risk **up**.
A customer with no drivers is not missing data: nothing about them reads worse
than the book average.

This is not SHAP. TreeSHAP is O(trees × leaves × depth²) per row, and this forest
is 200 unpruned trees averaging 1,580 leaves at depth 36 — roughly 1e13
operations over 20k customers. The path decomposition is O(depth) per tree and
finishes in about 8 seconds.

**The score is a ranking, not a probability.** 68% of training rows are labelled
churned and the forest output is not calibrated against observed frequencies, so
scores bunch near the top. Bands cut at 25 / 50 / 75%, which puts the current run
at:

| Band | Customers | Revenue at risk |
|---|---:|---:|
| Critical | 13,533 | €4,395,460 |
| High | 787 | €1,077,148 |
| Watch | 1,242 | €315,486 |
| Low | 5,204 | €972,233 |

€5.47M of a €121.3M book. Reading "89%" as "89 of 100 will leave" is not
supported — that needs a calibration step the scoring job does not yet have.

### API (`api/`)

```
GET  /api/health             db + active run check
GET  /api/kpis               four headline numbers
GET  /api/customers          ?band= &region= &search= &sort= &limit= &offset=
                             sort: risk (default) | value
GET  /api/customers/summary  per-band counts + revenue, honours ?search=
GET  /api/customers/{id}     detail + ranked drivers
GET  /api/revenue-at-risk    rows + totals
GET  /api/suppliers/impact   lines, customers, revenue exposed
GET  /api/actions            recommendations for High/Critical only
GET  /api/risk-trend         history across scoring runs
GET  /api/model              model card for the active run
POST /api/simulate           what-if arithmetic
```

The pool opens connections with `default_transaction_read_only=on`. The API
physically cannot write to the database.

Two things baked into the queries:

- Optional filters are written as `CAST(:band AS text) IS NULL OR ...`. Without
  the cast Postgres cannot infer the type of a bare NULL parameter and raises
  `AmbiguousParameter`. The `ILIKE` pattern is built in Python, so no literal `%`
  reaches the driver.
- `sort` is a key into a whitelist dict of `ORDER BY` clauses. The request
  carries the key, never the clause.

`/api/customers/summary` exists because counting a page of rows in the browser
only ever describes that page — at 20k customers a 500-row sample reported every
customer as Critical and revenue at risk as 4428% of book.

### Frontend (`web/`)

Next.js App Router, server components, `cache: "no-store"`. Design tokens live in
`tailwind.config.ts` — blue `#2751D6`, Manrope / Inter / JetBrains Mono, `14px`
card radius.

| Route | Screen |
|---|---|
| `/` | Dashboard — KPIs, attention list, band mix, supplier exposure |
| `/customers` | Who might leave — band filter, name search, 50/page |
| `/customers/[id]` | One customer: score, drivers, recommended action |
| `/best-customers` | Ranked by yearly revenue, 50/page |
| `/revenue` | Money at risk |
| `/suppliers` | Supplier exposure, 25/page |
| `/actions` | What to do, High and Critical only |

Filter and page state lives in the URL, so every view is shareable and survives a
refresh. No client-side JavaScript was added for it — the filters are links and a
plain GET form.

`app/error.tsx` catches an unreachable API and tells the operator which command to
run, rather than showing a blank screen.

## Current vs legacy files

The tree still contains the original pipeline, which the current one replaced.
These files are **orphaned** — nothing reads them:

- `ml/load_orders.py`, `ml/data/crps_orders.csv`, and the `raw.order_lines` table
- `ml/score.py` — expects the old XGBoost artifact dict, the old snapshot columns
  and a `serving.model_runs` row that the current `train.py` never writes

The original `build_features.py` / `train.py` / `score.py` are preserved in git
history at commit `dae4402` — `git show dae4402:ml/score.py`.

## Known gaps

**Model**
- Probabilities are uncalibrated. Add isotonic or Platt calibration before anyone
  reads a score as a likelihood.
- `recommended_action` is a lookup on the top driver and the band, not a learned
  policy.

**Data**
- `build_features.py` divides margin by revenue without guarding a near-zero
  denominator, producing values up to 1.1e15. `score_bridge.py` clips 52 rows to
  `[-1, 1]` and warns; the fix belongs upstream.
- **On-time delivery is not derivable from this data**, and the column has been
  removed from the dashboard. `sales.shipment_date` precedes `sales.date` on 76%
  of lines and reaches back to 2019 while orders start in 2024 — it is not the
  fulfilment date of that order. Two lines out of 6.1M come out late under the
  5-day SLA. The `serving.supplier_impact.on_time_pct` column is kept as NULL: it
  is the slot a purchase-order feed with promised and actual dates would fill.
  Full reasoning in `ml/score_bridge.py`'s `SUPPLIER_SQL` comment.
- 109 of 205 suppliers render as `Supplier 4149` because `item_cross` references
  supplier ids that are not in the `supplier` table.
- `item_cross.is_priority` / `is_alternative` / `ignore_flag` / `vmi_flag` are
  constant `1` on all 2.3M rows, so where an item has several possible suppliers
  there is no way to tell which one filled the order. Lines are counted against
  each of them — "Lines, 90d" is an upper bound.
- `data_pipeline/clean_data.py` reads from `Path("Data pipeline")`, a folder that
  does not exist in this layout. Point it at `data_pipeline/` before running it.

## Before this touches production

- No auth. Put SSO in front of the API and role checks on the routes.
- `.env.example` ships a placeholder password and the compose file falls back to
  `crps` if you skip it. Change it.
- `build_features.py` rebuilds every snapshot each run. Fine at this size; make it
  incremental once history is measured in years.
- `ml/artifacts/` is a local folder. Point `MODEL_DIR` at S3 or equivalent so the
  scoring job and any rollback can reach past models.
- `score_bridge.py` is a bridge, not a finished scoring job. It exists because the
  feature/training rewrite landed without a matching scoring step; treat replacing
  it with a calibrated, attributed scorer as the next piece of work.
