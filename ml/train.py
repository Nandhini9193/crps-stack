from sqlalchemy import text
from db import engine

import pandas as pd
import numpy as np

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from sklearn.ensemble import RandomForestClassifier

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    classification_report,
)

import joblib
import os

eng = engine()

# ==========================================================
# Load Features
# ==========================================================

print("=" * 60)
print("Loading Features...")
print("=" * 60)

df = pd.read_sql(
    text("""
        SELECT *
        FROM features.customer_snapshots
    """),
    eng
)

print(df.head())

print("\nShape")
print(df.shape)

print("\nColumns")
print(df.columns.tolist())

# ==========================================================
# Prepare Features
# ==========================================================

print("\nPreparing Training Data...")

drop_columns = [
    "customer_id",
    "customer_name",
    "first_order_date",
    "last_order_date",
    "days_since_last_order",
    "churned"
]

X = df.drop(columns=drop_columns)

y = df["churned"]

# ==========================================================
# Encode Categorical Columns
# ==========================================================

categorical_cols = X.select_dtypes(
    include=["object", "string"]
).columns

print("\nCategorical Columns")
print(categorical_cols.tolist())

encoders = {}

for col in categorical_cols:

    le = LabelEncoder()

    X[col] = le.fit_transform(
        X[col].astype(str)
    )

    encoders[col] = le

# ==========================================================
# Remove Infinity / Missing Values
# ==========================================================

print("\nChecking Data Quality...")

X.replace([np.inf, -np.inf], np.nan, inplace=True)

missing = X.isna().sum()
missing = missing[missing > 0]

if len(missing):

    print("\nColumns containing NaN values")
    print(missing)

else:

    print("No missing values found.")

numeric_cols = X.select_dtypes(include=["number"]).columns

X[numeric_cols] = X[numeric_cols].fillna(0)

print("\nInfinity Remaining")
print(np.isinf(X[numeric_cols]).sum().sum())

print("\nMissing Remaining")
print(X.isna().sum().sum())

print("\nFeature Matrix Shape")
print(X.shape)

print("\nTarget Shape")
print(y.shape)

# ==========================================================
# Train Test Split
# ==========================================================

print("\nSplitting Data...")

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42,
    stratify=y
)

print("Training Samples :", len(X_train))
print("Testing Samples  :", len(X_test))

# ==========================================================
# Train Model
# ==========================================================

print("\nTraining Random Forest Model...")

model = RandomForestClassifier(
    n_estimators=200,
    random_state=42,
    n_jobs=-1
)

model.fit(X_train, y_train)

print("Training Completed")

# ==========================================================
# Prediction
# ==========================================================

print("\nPredicting...")

y_pred = model.predict(X_test)

# ==========================================================
# Evaluation
# ==========================================================

print("\n==============================")
print("Model Performance")
print("==============================")

print("Accuracy :", round(accuracy_score(y_test, y_pred), 4))
print("Precision:", round(precision_score(y_test, y_pred), 4))
print("Recall   :", round(recall_score(y_test, y_pred), 4))
print("F1 Score :", round(f1_score(y_test, y_pred), 4))

print("\nClassification Report\n")

print(classification_report(y_test, y_pred))

# ==========================================================
# Feature Importance
# ==========================================================

importance = pd.DataFrame({
    "Feature": X.columns,
    "Importance": model.feature_importances_
})

importance = importance.sort_values(
    by="Importance",
    ascending=False
)

print("\nTop 20 Important Features")

print(importance.head(20))

# ==========================================================
# Save Model
# ==========================================================

os.makedirs("ml/artifacts", exist_ok=True)

joblib.dump(
    model,
    "ml/artifacts/churn_model.pkl"
)

joblib.dump(
    encoders,
    "ml/artifacts/label_encoders.pkl"
)

print("\nModel Saved")

print("ml/artifacts/churn_model.pkl")

print("Label Encoders Saved")

print("ml/artifacts/label_encoders.pkl")

print("\n====================================")
print("Training Completed Successfully")
print("====================================")