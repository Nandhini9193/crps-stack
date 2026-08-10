from sqlalchemy import text
import pandas as pd
import numpy as np
from db import engine

# ==========================================================
# Database Connection
# ==========================================================

eng = engine()

# ==========================================================
# Load Sales Table
# ==========================================================

sales = pd.read_sql(
    text("""
    SELECT
        customer_id,
        company_item_id,
        date,
        shipment_date,
        quantity,
        amount_eur,
        margin_eur,
        country
    FROM sales
    """),
    eng
)

# ==========================================================
# Load Customer Table
# ==========================================================

customer = pd.read_sql(
    text("""
    SELECT
        id,
        name,
        country,
        company_name
    FROM customer
    """),
    eng
)

# ==========================================================
# Clean Customer Columns
# ==========================================================

customer = customer.rename(columns={
    "id": "customer_id",
    "name": "customer_name",
    "country": "region",
    "company_name": "company"
})

# ==========================================================
# Convert Dates
# ==========================================================

sales["date"] = pd.to_datetime(
    sales["date"],
    format="%m/%d/%y",
    errors="coerce"
)

sales["shipment_date"] = pd.to_datetime(
    sales["shipment_date"],
    format="%m/%d/%y",
    errors="coerce"
)

# ==========================================================
# Merge Sales + Customer
# ==========================================================

df = sales.merge(
    customer,
    on="customer_id",
    how="left"
)

df = df.rename(columns={
    "date": "Order_Date",
    "margin_eur": "Margin",
    "company_item_id": "Product_ID"
})

# ==========================================================
# Shipping Features
# ==========================================================

SLA_DAYS = 5

df["ship_lag"] = (
    df["shipment_date"] - df["Order_Date"]
).dt.days

df["late"] = (
    df["ship_lag"] > SLA_DAYS
).astype(int)

# ==========================================================
# Basic Information
# ==========================================================

print("=" * 60)
print("Data Loaded Successfully")
print("=" * 60)

#print(df.head())

print("\nShape")
print(df.shape)

print("\nColumns")
print(df.columns.tolist())

print("\nUnique Customers")
print(df["customer_id"].nunique())

# ==========================================================
# Snapshot Date
# ==========================================================

today = df["Order_Date"].max()

snapshot_date = today - pd.Timedelta(days=90)

print("\nToday's Date :", today)
print("Snapshot Date:", snapshot_date)

# ==========================================================
# Historical Data Only
# ==========================================================

historical_df = df[
    df["Order_Date"] <= snapshot_date
].copy()

print("\nHistorical Rows")
print(len(historical_df))
# ==========================================================

# ==========================================================
# Customer Level Features
# ==========================================================

print("\nBuilding Customer Features...")

customer_features = (
    historical_df
    .groupby("customer_id")
    .agg(
        customer_name=("customer_name", "first"),
        region=("region", "first"),
        company=("company", "first"),

        total_orders=("Order_Date", "count"),
        total_revenue=("amount_eur", "sum"),
        total_margin=("Margin", "sum"),
        total_quantity=("quantity", "sum"),

        avg_order_value=("amount_eur", "mean"),
        avg_margin=("Margin", "mean"),

        first_order_date=("Order_Date", "min"),
        last_order_date=("Order_Date", "max"),

        avg_ship_lag=("ship_lag", "mean"),
        late_shipments=("late", "sum"),

        total_products=("Product_ID", "nunique")
    )
    .reset_index()
)

# ==========================================================
# Derived Features
# ==========================================================

customer_features["days_since_last_order"] = (
    snapshot_date -
    customer_features["last_order_date"]
).dt.days

customer_features["customer_tenure_days"] = (
    snapshot_date -
    customer_features["first_order_date"]
).dt.days

customer_features["margin_percent"] = (
    customer_features["total_margin"] /
    customer_features["total_revenue"].replace(0, np.nan)
).fillna(0)

customer_features["orders_per_month"] = (
    customer_features["total_orders"] /
    (customer_features["customer_tenure_days"] / 30).clip(lower=1)
)

customer_features["revenue_per_order"] = (
    customer_features["total_revenue"] /
    customer_features["total_orders"]
)

customer_features["quantity_per_order"] = (
    customer_features["total_quantity"] /
    customer_features["total_orders"]
)

# ==========================================================
# Recent Activity Features
# ==========================================================

print("\nBuilding Recent Activity Features...")

for days in [30, 90, 180, 365]:

    temp = historical_df[
        historical_df["Order_Date"] >=
        snapshot_date - pd.Timedelta(days=days)
    ]

    recent = (
        temp.groupby("customer_id")
        .agg(
            **{
                f"orders_{days}": ("Order_Date", "count"),
                f"revenue_{days}": ("amount_eur", "sum"),
                f"margin_{days}": ("Margin", "sum"),
                f"quantity_{days}": ("quantity", "sum"),
            }
        )
        .reset_index()
    )

    customer_features = customer_features.merge(
        recent,
        on="customer_id",
        how="left"
    )

customer_features["customer_name"] = customer_features["customer_name"].fillna("")
customer_features["region"] = customer_features["region"].fillna("")
customer_features["company"] = customer_features["company"].fillna("")

numeric_cols = customer_features.select_dtypes(include=["number"]).columns

customer_features[numeric_cols] = (
    customer_features[numeric_cols]
    .fillna(0)
)
customer_features.replace(
    [np.inf, -np.inf],
    0,
    inplace=True
)

customer_features.fillna(
    0,
    inplace=True
)
# ==========================================================
# Future Churn Label
# ==========================================================

print("\nCreating Future Churn Label...")

future_orders = (
    df[
        (df["Order_Date"] > snapshot_date) &
        (df["Order_Date"] <= today)
    ]
    .groupby("customer_id")
    .size()
    .reset_index(name="future_orders")
)

customer_features = customer_features.merge(
    future_orders,
    on="customer_id",
    how="left"
)

customer_features["future_orders"] = (
    customer_features["future_orders"]
    .fillna(0)
)

customer_features["churned"] = (
    customer_features["future_orders"] == 0
).astype(int)

customer_features.drop(
    columns=["future_orders"],
    inplace=True
)

print("\nChurn Distribution")
print(customer_features["churned"].value_counts())

# ==========================================================
# Save Features to PostgreSQL
# ==========================================================

# ==========================================================
# Final Data Check
# ==========================================================

customer_features.replace(
    [np.inf, -np.inf],
    0,
    inplace=True
)

customer_features.fillna(0, inplace=True)

print("\nMissing Values")
print(customer_features.isna().sum().sum())

print("\nInfinite Values")
print(
    np.isinf(
        customer_features.select_dtypes(include=["number"])
    ).sum().sum()
)

# ==========================================================
# Save Features to PostgreSQL
# ==========================================================

print("\nSaving features.customer_snapshots...")

try:
    customer_features.to_sql(
        name="customer_snapshots",
        con=eng,
        schema="features",
        if_exists="replace",
        index=False,
        chunksize=100
    )

    print("Saved Successfully!")

except Exception as e:
    print("\n================ ERROR ================")
    print(type(e))
    print(e)
    print("=======================================")

print("\n==========================================")
print("Feature Engineering Completed")
print("==========================================")

print("Rows      :", len(customer_features))
print("Columns   :", len(customer_features.columns))
print("Customers :", customer_features["customer_id"].nunique())

print("\nSaved Table")
print("features.customer_snapshots")

# ==========================================================
# Final Preview
# ==========================================================

print("\nPreview")

print(customer_features.head())

print("\nShape")
print(customer_features.shape)

print("\nColumns")

for col in customer_features.columns:
    print(col)