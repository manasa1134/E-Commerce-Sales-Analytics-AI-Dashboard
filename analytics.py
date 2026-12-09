"""Data loading, cleaning and aggregation for the dashboard.

Pure pandas: nothing in here imports a web framework, so it can be tested
(and reused in notebooks) without FastAPI installed.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_FILE = "data/ecommerce_sales.xlsx"

REQUIRED = [
    "Order_ID", "Order_Date", "Customer_ID", "Product_Category",
    "Product_Name", "State", "City", "Payment_Mode", "Quantity",
    "Sales_Amount", "Discount", "Profit",
]
TEXT_COLUMNS = ["Product_Category", "Product_Name", "State", "City", "Payment_Mode"]
NUMERIC_COLUMNS = ["Quantity", "Sales_Amount", "Discount", "Profit"]
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# --------------------------------------------------------------------------
# Loading + cleaning
# --------------------------------------------------------------------------
def data_path() -> Path:
    """Dataset location. DATA_FILE may be absolute or relative to the project."""
    path = Path(os.getenv("DATA_FILE", DEFAULT_DATA_FILE))
    return path if path.is_absolute() else BASE_DIR / path


def _read_raw(path: Path) -> pd.DataFrame:
    """Read the sales table from a CSV or from the right sheet of a workbook.

    The workbook in this project also holds pivot-table sheets (Sales_by_State,
    Analysis, ...). Reading "the first sheet" returns one of those instead of the
    15,000 order rows, so we look for the sheet that has every required column.
    """
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path)
        df.columns = [str(c).strip() for c in df.columns]
        return df

    workbook = pd.ExcelFile(path)
    wanted = os.getenv("DATA_SHEET", "").strip()
    candidates = [wanted] if wanted else workbook.sheet_names
    for name in candidates:
        if name not in workbook.sheet_names:
            raise ValueError(f"Sheet '{name}' not found. Available sheets: {', '.join(workbook.sheet_names)}")
        head = workbook.parse(name, nrows=0)
        columns = {str(c).strip() for c in head.columns}
        if all(col in columns for col in REQUIRED):
            df = workbook.parse(name)
            df.columns = [str(c).strip() for c in df.columns]
            return df
    raise ValueError(
        "No sheet contains all required columns: " + ", ".join(REQUIRED)
        + ". Sheets found: " + ", ".join(workbook.sheet_names)
    )


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the cleaning steps from the project brief."""
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError("Dataset is missing required columns: " + ", ".join(missing))

    df = df[REQUIRED].copy()
    df["Order_Date"] = pd.to_datetime(df["Order_Date"], errors="coerce")
    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    for col in TEXT_COLUMNS:
        df[col] = df[col].fillna("Unknown").astype(str).str.strip()
    df["Order_ID"] = df["Order_ID"].astype(str).str.strip()

    df = df.dropna(subset=["Order_Date"]).drop_duplicates().reset_index(drop=True)
    df["Year"] = df["Order_Date"].dt.year.astype(int)
    df["MonthNo"] = df["Order_Date"].dt.month.astype(int)
    df["Month"] = df["Order_Date"].dt.to_period("M").astype(str)
    return df


@lru_cache(maxsize=2)
def _load_cached(path_str: str, mtime: float) -> pd.DataFrame:  # noqa: ARG001 (mtime busts the cache)
    return clean(_read_raw(Path(path_str)))


def load_data() -> pd.DataFrame:
    """Load the cleaned dataset (cached until the file changes). Treat as read-only."""
    path = data_path()
    if not path.exists():
        raise FileNotFoundError(
            f"Dataset not found at {path}. Put the workbook at data/ecommerce_sales.xlsx "
            "or set DATA_FILE."
        )
    return _load_cached(str(path), path.stat().st_mtime)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def discount_to_percent(df: pd.DataFrame) -> float:
    """Average discount as a percentage, whether stored as 0.15 or as 15."""
    if df.empty:
        return 0.0
    mean = float(df["Discount"].mean())
    return mean * 100 if float(df["Discount"].max()) <= 1.0 else mean


def inr(value: float) -> str:
    """Format a number as Indian-grouped rupees: 7230100 -> ₹72,30,100."""
    n = int(round(float(value)))
    sign = "-" if n < 0 else ""
    digits = str(abs(n))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        digits = ",".join(parts) + "," + tail
    return f"{sign}₹{digits}"


def _round(value: Any, places: int = 2) -> float:
    return round(float(value), places)


def _records(frame: pd.DataFrame, number_columns: list[str]) -> list[dict[str, Any]]:
    """DataFrame -> JSON-safe list of dicts (plain Python numbers, no NaN)."""
    out = []
    for row in frame.to_dict(orient="records"):
        out.append({k: (_round(v) if k in number_columns else v) for k, v in row.items()})
    return out


def kpis(df: pd.DataFrame) -> dict[str, Any]:
    sales = float(df["Sales_Amount"].sum())
    profit = float(df["Profit"].sum())
    return {
        "sales": _round(sales),
        "profit": _round(profit),
        "orders": int(df["Order_ID"].nunique()),
        "avg_discount": _round(discount_to_percent(df)),
        "quantity": int(df["Quantity"].sum()),
        "rows": int(len(df)),
        "margin": _round(profit / sales * 100 if sales else 0),
    }


# --------------------------------------------------------------------------
# Dashboard payload
# --------------------------------------------------------------------------
def _grid(df: pd.DataFrame, rows: str, cols: str, row_order: list, col_order: list, value: str) -> list[list[float]]:
    pivot = df.pivot_table(index=rows, columns=cols, values=value, aggfunc="sum", fill_value=0)
    pivot = pivot.reindex(index=row_order, columns=col_order, fill_value=0)
    return [[_round(v) for v in row] for row in pivot.to_numpy()]


def state_category_cube(df: pd.DataFrame) -> dict[str, Any]:
    """State x Category grid for the 3D bar chart (rows/cols sorted by sales)."""
    states = df.groupby("State")["Sales_Amount"].sum().sort_values(ascending=False).index.tolist()
    categories = df.groupby("Product_Category")["Sales_Amount"].sum().sort_values(ascending=False).index.tolist()
    return {
        "states": states,
        "categories": categories,
        "sales": _grid(df, "State", "Product_Category", states, categories, "Sales_Amount"),
        "profit": _grid(df, "State", "Product_Category", states, categories, "Profit"),
    }


def year_month_calendar(df: pd.DataFrame) -> dict[str, Any]:
    """Year x Month grid for the 3D seasonality chart."""
    years = sorted(int(y) for y in df["Year"].unique())
    month_number = df["Order_Date"].dt.month
    frame = df.assign(MonthNo=month_number)
    months = list(range(1, 13))
    return {
        "years": years,
        "months": MONTH_NAMES,
        "sales": _grid(frame, "Year", "MonthNo", years, months, "Sales_Amount"),
        "profit": _grid(frame, "Year", "MonthNo", years, months, "Profit"),
    }


def dashboard_payload(df: pd.DataFrame) -> dict[str, Any]:
    by_state = df.groupby("State", as_index=False)["Sales_Amount"].sum().sort_values("Sales_Amount", ascending=False)
    by_category = df.groupby("Product_Category", as_index=False)["Sales_Amount"].sum().sort_values("Sales_Amount", ascending=False)
    profit_category = df.groupby("Product_Category", as_index=False)["Profit"].sum().sort_values("Profit", ascending=False)
    top_products = df.groupby("Product_Name", as_index=False)["Sales_Amount"].sum().nlargest(10, "Sales_Amount")
    payments = (
        df.groupby("Payment_Mode", as_index=False)["Order_ID"].nunique()
        .rename(columns={"Order_ID": "Orders"})
        .sort_values("Orders", ascending=False)
    )
    monthly = df.groupby("Month", as_index=False)["Sales_Amount"].sum().sort_values("Month")

    return {
        "kpis": kpis(df),
        "sales_by_state": _records(by_state, ["Sales_Amount"]),
        "sales_by_category": _records(by_category, ["Sales_Amount"]),
        "profit_by_category": _records(profit_category, ["Profit"]),
        "top_products": _records(top_products, ["Sales_Amount"]),
        "payment_modes": _records(payments, ["Orders"]),
        "monthly_sales": _records(monthly, ["Sales_Amount"]),
        "cube": state_category_cube(df),
        "calendar": year_month_calendar(df),
        "period": {
            "from": df["Order_Date"].min().strftime("%Y-%m-%d"),
            "to": df["Order_Date"].max().strftime("%Y-%m-%d"),
        },
    }
