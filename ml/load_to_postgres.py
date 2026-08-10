from pathlib import Path
import pandas as pd
from db import engine

# --------------------------------------------------
# Folder containing cleaned CSV files
# --------------------------------------------------

BASE = Path("data_pipeline/cleaned")   # Change to "Data pipeline/cleaned" if that's your folder name

FILES = {
    "Customer.csv": "customer",
    "Sales.csv": "sales",
    "Purchase.csv": "purchase",
    "Supplier.csv": "supplier",
    "Stock.csv": "stock",
    "Customer_orders.csv": "customer_orders",
    "Item cross.csv": "item_cross",
    "Part number.csv": "part_number",
    "Region_Company.csv": "region_company",
    "CPB.csv": "cpb",
    "CPG.csv": "cpg",
}

eng = engine()

print("=" * 60)
print("Loading cleaned CSV files into PostgreSQL")
print("=" * 60)

for csv_name, table_name in FILES.items():

    file_path = BASE / csv_name

    if not file_path.exists():
        print(f"❌ {csv_name} not found")
        continue

    print(f"\nLoading {csv_name}...")

    try:

        df = pd.read_csv(file_path, low_memory=False)

        # Standardize column names
        df.columns = (
            df.columns
            .str.strip()
            .str.lower()
            .str.replace(" ", "_", regex=False)
            .str.replace("-", "_", regex=False)
        )

        # Load into PostgreSQL
        df.to_sql(
            name=table_name,
            con=eng,
            if_exists="replace",
            index=False,
            chunksize=5000
        )

        # Verify row count
        with eng.connect() as conn:
            rows = conn.exec_driver_sql(
                f"SELECT COUNT(*) FROM {table_name}"
            ).scalar()

        print(f"✅ {table_name:<20} {rows:,} rows loaded")

    except Exception as e:
        print(f"❌ Error loading {table_name}")
        print(e)

print("\n" + "=" * 60)
print("All CSV files loaded successfully.")
print("=" * 60)