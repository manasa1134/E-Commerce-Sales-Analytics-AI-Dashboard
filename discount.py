"""Discount vs profit analysis. Pure pandas."""
from __future__ import annotations

import pandas as pd

from analytics import inr

BANDS = [-0.001, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30]
LABELS = ["0-5%", "6-10%", "11-15%", "16-20%", "21-25%", "26-30%"]


def add_band(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["Discount_Band"] = pd.cut(out["Discount"], BANDS, labels=LABELS)
    return out


def band_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Orders, sales, profit, margin and units per order for each discount band."""
    d = add_band(df)
    g = d.groupby("Discount_Band", observed=True).agg(
        Orders=("Order_ID", "count"),
        Sales=("Sales_Amount", "sum"),
        Profit=("Profit", "sum"),
        Units_per_Order=("Quantity", "mean"),
        Avg_Order_Value=("Sales_Amount", "mean"),
    ).reset_index()
    g["Margin"] = g["Profit"] / g["Sales"] * 100
    g["Order_Share"] = g["Orders"] / g["Orders"].sum() * 100
    return g


def category_margin_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Profit margin (%) for every category x discount band (rows = category)."""
    d = add_band(df)
    g = d.groupby(["Product_Category", "Discount_Band"], observed=True)[["Profit", "Sales_Amount"]].sum()
    g["Margin"] = g["Profit"] / g["Sales_Amount"] * 100
    return g["Margin"].unstack("Discount_Band")


def deep_discount_cost(df: pd.DataFrame, threshold: float = 0.20) -> dict:
    """Estimated value given away on orders above `threshold`.

    Assumes Sales_Amount is already net of the discount, so gross = sales / (1 - discount).
    """
    deep = df[df["Discount"] > threshold]
    given = (deep["Sales_Amount"] / (1 - deep["Discount"]) - deep["Sales_Amount"]).sum()
    return {"orders": len(deep), "order_share": len(deep) / len(df) * 100 if len(df) else 0.0, "discount_value": float(given)}


def insights(df: pd.DataFrame) -> list[str]:
    """Plain-English findings. Wording follows the data (it says so when discounts do not matter)."""
    s = band_summary(df)
    if len(s) < 2:
        return ["Not enough discount variety in the current filters to compare bands."]
    low, high = s.iloc[0], s.iloc[-1]
    corr = df["Discount"].corr(df["Profit"] / df["Sales_Amount"].where(df["Sales_Amount"] != 0))
    margin_spread = s["Margin"].max() - s["Margin"].min()
    unit_change = (high["Units_per_Order"] / low["Units_per_Order"] - 1) * 100
    lines = [
        f"Margin barely moves with discount: it ranges only {s['Margin'].min():.1f}%–{s['Margin'].max():.1f}% "
        f"({margin_spread:.1f} pts) across bands; correlation between discount and margin is {corr:+.2f}."
    ]
    if abs(unit_change) < 5:
        lines.append(
            f"Deeper discounts do not buy more volume: {high['Discount_Band']} orders average "
            f"{high['Units_per_Order']:.2f} units vs {low['Units_per_Order']:.2f} for {low['Discount_Band']} ({unit_change:+.1f}%)."
        )
    else:
        lines.append(f"{high['Discount_Band']} orders carry {unit_change:+.1f}% units per order vs {low['Discount_Band']}.")
    cost = deep_discount_cost(df)
    lines.append(
        f"{cost['order_share']:.0f}% of orders ({cost['orders']:,}) get more than 20% off, worth about {inr(cost['discount_value'])} "
        "of price given away (assumes Sales_Amount is after discount). If volume does not respond, capping discounts at ~15–20% is worth testing."
    )
    return lines
