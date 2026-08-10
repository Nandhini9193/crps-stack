"""
Load the order-line CSV into raw.order_lines.

Uses COPY, not INSERT - a 77k-row file loads in about a second instead of a
minute. Run once, or nightly against an incremental export.
"""
import io
import sys
import pandas as pd
from sqlalchemy import text
from db import engine

CSV = sys.argv[1] if len(sys.argv) > 1 else "data/crps_orders.csv"

COLS = ["customer_id", "customer_name", "region", "company", "order_date",
        "amount_euro", "cost", "margin", "product_id", "supplier_id",
        "supplier_name", "shipment_date"]

df = pd.read_csv(CSV)
df.columns = [c.lower() for c in df.columns]
missing = [c for c in COLS if c not in df.columns]
if missing:
    raise SystemExit(f"CSV is missing required columns: {missing}")
df = df[COLS]

eng = engine()
with eng.begin() as cx:
    cx.execute(text("TRUNCATE raw.order_lines RESTART IDENTITY CASCADE"))
    raw_conn = cx.connection.driver_connection
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False)
    buf.seek(0)
    with raw_conn.cursor() as cur:
        with cur.copy(
            f"COPY raw.order_lines ({','.join(COLS)}) FROM STDIN WITH (FORMAT CSV)"
        ) as cp:
            cp.write(buf.read())

with eng.connect() as cx:
    n = cx.execute(text("SELECT count(*) FROM raw.order_lines")).scalar()
    lo, hi = cx.execute(
        text("SELECT min(order_date), max(order_date) FROM raw.order_lines")).one()
print(f"loaded {n:,} order lines, {lo} -> {hi}")
