import os
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = Path(os.getenv("DATA_FILE", BASE_DIR / "data" / "ecommerce_sales.xlsx"))
REQUIRED = [
    "Order_ID", "Order_Date", "Customer_ID", "Product_Category",
    "Product_Name", "State", "City", "Payment_Mode", "Quantity",
    "Sales_Amount", "Discount", "Profit"
]

app = FastAPI(title="E-Commerce Sales Analytics API", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def load_data() -> pd.DataFrame:
    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Excel dataset not found at {DATA_FILE}. Add the workbook to data/ecommerce_sales.xlsx."
        )
    df = pd.read_excel(DATA_FILE)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError("Dataset is missing required columns: " + ", ".join(missing))
    df = df.copy()
    df["Order_Date"] = pd.to_datetime(df["Order_Date"], errors="coerce")
    for col in ["Quantity", "Sales_Amount", "Discount", "Profit"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    for col in ["Product_Category", "Product_Name", "State", "Payment_Mode"]:
        df[col] = df[col].fillna("Unknown").astype(str)
    return df.dropna(subset=["Order_Date"])


def safe_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return df.where(pd.notnull(df), None).to_dict(orient="records")


@app.get("/", response_class=HTMLResponse)
def home():
    index = BASE_DIR / "static" / "index.html"
    return index.read_text(encoding="utf-8")


@app.get("/api/dashboard")
def dashboard():
    try:
        df = load_data()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    total_sales = float(df["Sales_Amount"].sum())
    total_profit = float(df["Profit"].sum())
    order_count = int(df["Order_ID"].nunique())
    avg_discount = float(df["Discount"].mean()) if len(df) else 0
    quantity = int(df["Quantity"].sum())

    by_state = df.groupby("State", as_index=False)["Sales_Amount"].sum().sort_values("Sales_Amount", ascending=False)
    by_category = df.groupby("Product_Category", as_index=False)["Sales_Amount"].sum().sort_values("Sales_Amount", ascending=False)
    profit_category = df.groupby("Product_Category", as_index=False)["Profit"].sum().sort_values("Profit", ascending=False)
    top_products = df.groupby("Product_Name", as_index=False)["Sales_Amount"].sum().nlargest(10, "Sales_Amount")
    payments = df.groupby("Payment_Mode", as_index=False)["Order_ID"].nunique().rename(columns={"Order_ID":"Orders"}).sort_values("Orders", ascending=False)
    monthly = df.dropna(subset=["Order_Date"]).assign(Month=lambda x: x["Order_Date"].dt.to_period("M").astype(str)).groupby("Month", as_index=False)["Sales_Amount"].sum()

    return {
        "kpis": {"sales": total_sales, "profit": total_profit, "orders": order_count, "avg_discount": avg_discount, "quantity": quantity, "rows": len(df)},
        "sales_by_state": safe_records(by_state),
        "sales_by_category": safe_records(by_category),
        "profit_by_category": safe_records(profit_category),
        "top_products": safe_records(top_products),
        "payment_modes": safe_records(payments),
        "monthly_sales": safe_records(monthly)
    }


class InsightRequest(BaseModel):
    question: str


@app.post("/api/insights")
def insights(body: InsightRequest):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="Gemini API is optional. Set GEMINI_API_KEY in your environment to enable AI insights.")
    try:
        from google import genai
        data = dashboard()
        client = genai.Client(api_key=api_key)
        prompt = (
            "You are an e-commerce business analyst. Use only these dashboard metrics and "
            "answer clearly with practical insights. Do not invent facts.\n"
            f"Dashboard data: {data}\nQuestion: {body.question}"
        )
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=prompt
        )
        return {"answer": response.text or "No response returned."}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI request failed: {exc}")
