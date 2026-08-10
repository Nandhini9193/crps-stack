from pathlib import Path
import pandas as pd
import logging

# --------------------------------------------------
# Paths
# --------------------------------------------------

BASE = Path("Data pipeline")

RAW = BASE / "raw"
CLEAN = BASE / "cleaned"
REPORT = BASE / "report"

CLEAN.mkdir(exist_ok=True)
REPORT.mkdir(exist_ok=True)

# --------------------------------------------------
# Logging
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("CRPS")

logger.info("=" * 60)
logger.info("Starting CRPS Data Cleaning")
logger.info("=" * 60)

# --------------------------------------------------
# Files
# --------------------------------------------------

FILES = [
    "Customer.csv",
    "Sales.csv",
    "Purchase.csv",
    "Supplier.csv",
    "Stock.csv",
    "Customer_orders.csv",
    "Item cross.csv",
    "Part number.csv",
    "Region_Company.csv",
    "CPB.csv",
    "CPG.csv"
]

# Large files -> process in chunks
LARGE_FILES = {
    "Sales.csv",
    "Purchase.csv",
    "Customer_orders.csv"
}

CHUNK_SIZE = 100000


# --------------------------------------------------
# Cleaning Function
# --------------------------------------------------

def clean_dataframe(df, filename):

    rows_before = len(df)

    # Remove completely empty rows
    df = df.dropna(how="all")

    # Remove duplicate rows
    df = df.drop_duplicates()

    # Clean column names
    df.columns = df.columns.str.strip()

    # Trim text columns
    for col in df.select_dtypes(include=["object", "string"]):
        df[col] = df[col].fillna("").astype(str).str.strip()

    # --------------------------------------------------
    # Business Rules
    # --------------------------------------------------

    if filename == "Customer.csv":

        if {"Id", "Code"}.issubset(df.columns):
            df = df.dropna(subset=["Id", "Code"])
            df = df[(df["Id"] != "") & (df["Code"] != "")]

    elif filename == "Sales.csv":

        required = ["Customer ID", "Company Item ID", "Date"]

        existing = [c for c in required if c in df.columns]

        if existing:
            df = df.dropna(subset=existing)

    elif filename == "Purchase.csv":

        required = ["Supplier", "Company Item ID", "Date"]

        existing = [c for c in required if c in df.columns]

        if existing:
            df = df.dropna(subset=existing)

    elif filename == "Supplier.csv":

        required = ["Supplier ID", "Name"]

        existing = [c for c in required if c in df.columns]

        if existing:
            df = df.dropna(subset=existing)

    rows_after = len(df)

    logger.info(
        f"{filename:<25} Removed {rows_before - rows_after:,} rows"
    )

    return df


# --------------------------------------------------
# Main
# --------------------------------------------------

logger.info("Starting Cleaning...")

for file in FILES:

    path = RAW / file

    if not path.exists():
        logger.warning(f"{file} NOT FOUND")
        continue

    logger.info("-" * 60)
    logger.info(f"Cleaning {file}")

    output = CLEAN / file

    try:

        if file in LARGE_FILES:

            first_chunk = True

            for chunk in pd.read_csv(
                path,
                chunksize=CHUNK_SIZE,
                low_memory=False
            ):

                chunk = clean_dataframe(chunk, file)

                chunk.to_csv(
                    output,
                    mode="w" if first_chunk else "a",
                    index=False,
                    header=first_chunk
                )

                first_chunk = False

        else:

            df = pd.read_csv(path, low_memory=False)

            df = clean_dataframe(df, file)

            df.to_csv(output, index=False)

        logger.info(f"Saved -> {output}")

    except Exception as e:

        logger.error(f"{file} FAILED")
        logger.error(str(e))

logger.info("=" * 60)
logger.info("Cleaning completed successfully.")
logger.info("=" * 60)