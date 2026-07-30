"""
CRPS pipeline step 2 - churn label + point-in-time feature snapshots.

Label (the core decision of the whole project):
  eligible at T  : >= 3 orders in prior 180d AND last order within 60d
  churned at T   : 0 orders in (T, T + 90 days]        (went silent afterwards)

Every feature is computed ONLY from lines with Order_Date <= T. Nothing in this
file may look forward except build_label(). That separation is what keeps the
model honest.
"""
import io

import numpy as np
import pandas as pd
from sqlalchemy import text
from db import engine

SLA_DAYS = 5          # a line is "late" if it shipped more than 5 days after order
HORIZON = 90          # churn observation window, days
ELIG_LOOKBACK = 180
ELIG_MIN_ORDERS = 3
ACTIVE_MAX_GAP = 60   # must still be ordering at T - we want early warning,
                      # not confirmation that an already-silent account is gone

eng = engine()
df = pd.read_sql(text("""
    SELECT customer_id   AS "Customer_ID",
           customer_name AS "customer_name",
           region, company,
           order_date    AS "Order_Date",
           amount_euro   AS "amount_euro",
           margin        AS "Margin",
           product_id    AS "Product_ID",
           supplier_id   AS "Supplier_ID",
           shipment_date AS "shipment_date"
    FROM raw.order_lines
"""), eng, parse_dates=["Order_Date", "shipment_date"])
for c in ("amount_euro", "Margin"):
    df[c] = df[c].astype(float)
df["ship_lag"] = (df.shipment_date - df.Order_Date).dt.days
df["late"] = (df.ship_lag > SLA_DAYS).astype(int)

MAXD = df.Order_Date.max()
static = (df.sort_values("Order_Date")
            .groupby("Customer_ID")
            .agg(customer_name=("customer_name", "first"),
                 region=("region", "first"),
                 company=("company", "first"),
                 first_order=("Order_Date", "min")))

# monthly snapshots; leave 6 months of warm-up and HORIZON days of look-forward
# semi-monthly snapshots: ~2x the training rows. Rows for the same customer are
# correlated, which is fine because the train/val/test split is by time.
snap_dates = pd.date_range("2023-07-15", MAXD - pd.Timedelta(days=HORIZON), freq="SME")
SCORE_DATE = MAXD          # extra, unlabelled snapshot used for live scoring
all_dates = list(snap_dates) + [SCORE_DATE]


def win(d, lo, hi):
    """lines with Order_Date in (T-hi, T-lo]"""
    return d[(d.Order_Date > d.name_T - pd.Timedelta(days=hi)) &
             (d.Order_Date <= d.name_T - pd.Timedelta(days=lo))]


def agg_window(d, days_from, days_to, tag, T):
    sub = d[(d.Order_Date > T - pd.Timedelta(days=days_to)) &
            (d.Order_Date <= T - pd.Timedelta(days=days_from))]
    g = sub.groupby("Customer_ID")
    out = pd.DataFrame({
        f"orders_{tag}": g.Order_Date.nunique(),
        f"rev_{tag}": g.amount_euro.sum(),
        f"margin_{tag}": g.Margin.sum(),
        f"prods_{tag}": g.Product_ID.nunique(),
        f"lines_{tag}": g.size(),
        f"lag_{tag}": g.ship_lag.mean(),
        f"late_rate_{tag}": g.late.mean(),
    })
    return out


frames = []
for T in all_dates:
    past = df[df.Order_Date <= T]
    if past.empty:
        continue

    f = agg_window(past, 0, 90, "90", T)
    for a, b, tag in [(0, 30, "30"), (0, 180, "180"), (0, 365, "365"),
                      (90, 180, "p90"), (365, 730, "p365")]:
        f = f.join(agg_window(past, a, b, tag, T), how="outer")

    # recency + rhythm
    ords = past.drop_duplicates(["Customer_ID", "Order_Date"])[["Customer_ID", "Order_Date"]]
    last = ords.groupby("Customer_ID").Order_Date.max()
    f["days_since_last"] = (T - last).dt.days
    o365 = ords[ords.Order_Date > T - pd.Timedelta(days=365)].sort_values(
        ["Customer_ID", "Order_Date"])
    gaps = o365.groupby("Customer_ID").Order_Date.diff().dt.days
    f["mii_365"] = gaps.groupby(o365.Customer_ID).median()
    f["mii_std"] = gaps.groupby(o365.Customer_ID).std()
    f["recency_ratio"] = f.days_since_last / f.mii_365.clip(lower=1)

    # trends: recent window vs the window before it
    f["orders_ratio"] = f.orders_90 / f.orders_p90.clip(lower=0.5)
    f["rev_ratio"] = f.rev_90 / f.rev_p90.clip(lower=1)
    f["prods_ratio"] = f.prods_90 / f.prods_p90.clip(lower=0.5)
    f["aov_90"] = f.rev_90 / f.orders_90.clip(lower=1)
    f["aov_p90"] = f.rev_p90 / f.orders_p90.clip(lower=1)
    f["aov_ratio"] = f.aov_90 / f.aov_p90.clip(lower=1)
    f["lag_delta"] = f.lag_90 - f.lag_p90
    f["late_rate_delta"] = f.late_rate_90 - f.late_rate_p90

    # commercial
    f["margin_pct_90"] = f.margin_90 / f.rev_90.clip(lower=1)
    f["margin_pct_365"] = f.margin_365 / f.rev_365.clip(lower=1)
    f["margin_pct_delta"] = f.margin_pct_90 - (f.margin_p90 / f.rev_p90.clip(lower=1))

    # exposure to suppliers that were running late as of T (point-in-time!)
    recent = past[past.Order_Date > T - pd.Timedelta(days=90)]
    sup_ot = recent.groupby("Supplier_ID").late.mean()
    bad = set(sup_ot[sup_ot > 0.15].index)
    recent = recent.assign(bad_sup=recent.Supplier_ID.isin(bad).astype(int))
    f["bad_supplier_share"] = recent.groupby("Customer_ID").bad_sup.mean()
    f["n_suppliers_90"] = recent.groupby("Customer_ID").Supplier_ID.nunique()

    f = f.join(static)
    f["tenure_days"] = (T - f.first_order).dt.days
    f["snapshot_date"] = T

    # ---- eligibility and label (the ONLY forward-looking code) -------------
    f["eligible"] = ((f.orders_180.fillna(0) >= ELIG_MIN_ORDERS) &
                     (f.days_since_last <= ACTIVE_MAX_GAP))
    if T != SCORE_DATE:
        fut = df[(df.Order_Date > T) & (df.Order_Date <= T + pd.Timedelta(days=HORIZON))]
        active_next = set(fut.Customer_ID.unique())
        f["churned"] = (~f.index.isin(active_next)).astype(int)
    else:
        f["churned"] = np.nan
    frames.append(f.reset_index())

snap = pd.concat(frames, ignore_index=True)
snap = snap.drop(columns=["first_order"])
snap = snap[snap.eligible].drop(columns=["eligible"]).reset_index(drop=True)
# Wide table: pandas owns the column list, so it is replaced wholesale each run.
snap.columns = [c.lower() for c in snap.columns]
with eng.begin() as cx:
    cx.execute(text("DROP TABLE IF EXISTS features.customer_snapshots CASCADE"))
# 60 columns x thousands of rows: method="multi" builds one enormous INSERT
# and blows up. Create the table empty, then COPY the data in.
snap.head(0).to_sql("customer_snapshots", eng, schema="features",
                    if_exists="replace", index=False)
buf = io.StringIO()
snap.to_csv(buf, index=False, header=False)
buf.seek(0)
cols = ",".join(f'"{c}"' for c in snap.columns)
with eng.begin() as cx:
    with cx.connection.driver_connection.cursor() as cur:
        with cur.copy(f"COPY features.customer_snapshots ({cols}) "
                      f"FROM STDIN WITH (FORMAT CSV)") as cp:
            cp.write(buf.read())
with eng.begin() as cx:
    cx.execute(text("ALTER TABLE features.customer_snapshots "
                    "ADD PRIMARY KEY (customer_id, snapshot_date)"))
    cx.execute(text("CREATE INDEX ix_snap_date "
                    "ON features.customer_snapshots (snapshot_date)"))

lab = snap[snap.snapshot_date != SCORE_DATE]
rate = lab.groupby("snapshot_date").churned.agg(["mean", "size"])
print(f"snapshots      : {len(snap):,} rows  ({snap.snapshot_date.nunique()} dates)")
print(f"features       : {snap.shape[1] - 6} columns")
print(f"labelled rows  : {len(lab):,}   positives: {int(lab.churned.sum()):,}")
print(f"churn rate     : {lab.churned.mean():.2%} overall")
print(f"monthly range  : {rate['mean'].min():.2%} - {rate['mean'].max():.2%}")
print(rate.tail(6).to_string(float_format=lambda x: f"{x:.3f}"))
