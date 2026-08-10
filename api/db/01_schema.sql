-- ============================================================================
-- CRPS database schema
-- Three schemas, one job each:
--   raw      : mirrors the source system, append-only, never edited
--   features : point-in-time snapshots used for training and scoring
--   serving  : what the API reads. The API touches NOTHING else.
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS features;
CREATE SCHEMA IF NOT EXISTS serving;

-- ----------------------------------------------------------------- raw ----
-- One row per order line, exactly the columns the ERP exports.
CREATE TABLE IF NOT EXISTS raw.order_lines (
    line_id        BIGSERIAL PRIMARY KEY,
    customer_id    TEXT        NOT NULL,
    customer_name  TEXT        NOT NULL,
    region         TEXT        NOT NULL,
    company        TEXT        NOT NULL,
    order_date     DATE        NOT NULL,
    amount_euro    NUMERIC(12,2) NOT NULL,
    cost           NUMERIC(12,2) NOT NULL,
    margin         NUMERIC(12,2) NOT NULL,
    product_id     TEXT        NOT NULL,
    supplier_id    TEXT        NOT NULL,
    supplier_name  TEXT        NOT NULL,
    shipment_date  DATE,
    loaded_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_lines_customer_date
    ON raw.order_lines (customer_id, order_date);
CREATE INDEX IF NOT EXISTS ix_lines_date
    ON raw.order_lines (order_date);
CREATE INDEX IF NOT EXISTS ix_lines_supplier_date
    ON raw.order_lines (supplier_id, order_date);

-- Derived view: ship lag and the late flag, so the SLA lives in one place.
CREATE OR REPLACE VIEW raw.v_lines AS
SELECT *,
       (shipment_date - order_date)                       AS ship_lag_days,
       ((shipment_date - order_date) > 5)::int            AS is_late
FROM raw.order_lines;

-- Customer dimension, derived from the line history.
CREATE OR REPLACE VIEW raw.v_customers AS
SELECT DISTINCT ON (customer_id)
       customer_id, customer_name, region, company,
       MIN(order_date) OVER (PARTITION BY customer_id) AS first_order_date,
       MAX(order_date) OVER (PARTITION BY customer_id) AS last_order_date
FROM raw.order_lines
ORDER BY customer_id, order_date DESC;

-- ------------------------------------------------------------ features ----
-- Wide table. Feature columns are added by the pipeline, so it is created
-- with the identity + label columns only and the rest is written by pandas.
CREATE TABLE IF NOT EXISTS features.customer_snapshots (
    customer_id    TEXT NOT NULL,
    snapshot_date  DATE NOT NULL,
    churned        SMALLINT,          -- NULL on the live (unlabelled) snapshot
    PRIMARY KEY (customer_id, snapshot_date)
);

-- ------------------------------------------------------------- serving ----
CREATE TABLE IF NOT EXISTS serving.model_runs (
    run_id          BIGSERIAL PRIMARY KEY,
    model_version   TEXT        NOT NULL,
    algorithm       TEXT        NOT NULL,
    trained_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    scored_at       TIMESTAMPTZ,
    artifact_path   TEXT        NOT NULL,
    train_rows      INT,
    train_positives INT,
    metrics         JSONB       NOT NULL DEFAULT '{}'::jsonb,
    is_active       BOOLEAN     NOT NULL DEFAULT false
);

-- Exactly one active run at a time - the API always reads the active one.
CREATE UNIQUE INDEX IF NOT EXISTS ux_model_runs_active
    ON serving.model_runs (is_active) WHERE is_active;

CREATE TABLE IF NOT EXISTS serving.customer_scores (
    run_id                BIGINT      NOT NULL REFERENCES serving.model_runs(run_id) ON DELETE CASCADE,
    customer_id           TEXT        NOT NULL,
    customer_name         TEXT        NOT NULL,
    region                TEXT,
    company               TEXT,
    scored_at             DATE        NOT NULL,
    churn_prob            REAL        NOT NULL CHECK (churn_prob BETWEEN 0 AND 1),
    risk_band             TEXT        NOT NULL,
    days_since_last_order INT,
    median_order_gap_days REAL,
    annual_revenue_eur    NUMERIC(14,2),
    margin_pct            REAL,
    revenue_at_risk_eur   NUMERIC(14,2),
    margin_at_risk_eur    NUMERIC(14,2),
    late_rate_90d         REAL,
    top_driver            TEXT,
    recommended_action    TEXT,
    PRIMARY KEY (run_id, customer_id)
);

-- The index that powers the whole "who might leave" table.
CREATE INDEX IF NOT EXISTS ix_scores_rank
    ON serving.customer_scores (run_id, churn_prob DESC);
CREATE INDEX IF NOT EXISTS ix_scores_band
    ON serving.customer_scores (run_id, risk_band);

CREATE TABLE IF NOT EXISTS serving.score_drivers (
    run_id           BIGINT   NOT NULL,
    customer_id      TEXT     NOT NULL,
    rank             SMALLINT NOT NULL,
    driver           TEXT     NOT NULL,
    contribution_pct SMALLINT NOT NULL,
    PRIMARY KEY (run_id, customer_id, rank),
    FOREIGN KEY (run_id, customer_id)
        REFERENCES serving.customer_scores(run_id, customer_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS serving.supplier_impact (
    run_id              BIGINT NOT NULL REFERENCES serving.model_runs(run_id) ON DELETE CASCADE,
    supplier_id         TEXT   NOT NULL,
    supplier_name       TEXT   NOT NULL,
    on_time_pct         REAL,
    lines_90d           INT,
    customers_served    INT,
    revenue_at_risk_eur NUMERIC(14,2),
    PRIMARY KEY (run_id, supplier_id)
);

-- Risk history for the 8-week trend chart: one row per run per week.
CREATE OR REPLACE VIEW serving.v_risk_trend AS
SELECT r.run_id,
       r.scored_at::date                       AS scored_at,
       AVG(s.churn_prob)                       AS avg_churn_prob,
       SUM(s.revenue_at_risk_eur)              AS revenue_at_risk_eur,
       COUNT(*) FILTER (WHERE s.risk_band IN ('High','Critical')) AS high_risk_customers
FROM serving.model_runs r
JOIN serving.customer_scores s USING (run_id)
GROUP BY r.run_id, r.scored_at;

-- Headline numbers for the overview screen, always from the active run.
CREATE OR REPLACE VIEW serving.v_kpis AS
SELECT COUNT(*)                                                   AS customers_scored,
       COUNT(*) FILTER (WHERE risk_band IN ('High','Critical'))    AS at_risk_customers,
       COALESCE(SUM(revenue_at_risk_eur) FILTER
                (WHERE risk_band IN ('High','Critical')), 0)       AS revenue_at_risk_eur,
       COALESCE(SUM(margin_at_risk_eur) FILTER
                (WHERE risk_band IN ('High','Critical')), 0)       AS margin_at_risk_eur,
       MAX(scored_at)                                             AS scored_at
FROM serving.customer_scores
WHERE run_id = (SELECT run_id FROM serving.model_runs WHERE is_active);
