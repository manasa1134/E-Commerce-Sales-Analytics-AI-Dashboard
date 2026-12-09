"""Discount vs profit analysis. Pure pandas."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analytics import inr

# Workbooks may store discounts as fractions (0.15) or percentages (15).
BANDS = [-0.001, 0.05, 0.10, 0.15, 0.20, 0.25, float("inf")]
LABELS = ["0-5%", "6-10%", "11-15%", "16-20%", "21-25%", "26%+"]


def _discount_rate(df: pd.DataFrame) -> pd.Series:
    values = pd.to_numeric(df["Discount"], errors="coerce").fillna(0)
    if not values.empty and values.max() > 1:
        values = values / 100.0
    return values.clip(lower=0)


def add_band(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["Discount_Rate"] = _discount_rate(out)
    out["Discount_Band"] = pd.cut(out["Discount_Rate"], BANDS, labels=LABELS)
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
    g["Margin"] = np.where(g["Sales"] != 0, g["Profit"] / g["Sales"] * 100, 0.0)
    total_orders = g["Orders"].sum()
    g["Order_Share"] = g["Orders"] / total_orders * 100 if total_orders else 0.0
    return g


def category_margin_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Profit margin (%) for every category x discount band (rows = category)."""
    d = add_band(df)
    g = d.groupby(["Product_Category", "Discount_Band"], observed=True)[["Profit", "Sales_Amount"]].sum()
    g["Margin"] = np.where(g["Sales_Amount"] != 0, g["Profit"] / g["Sales_Amount"] * 100, 0.0)
    return g["Margin"].unstack("Discount_Band")


def deep_discount_cost(df: pd.DataFrame, threshold: float = 0.20) -> dict:
    """Estimated discount value for orders above threshold (fractional rate).

    Assumes Sales_Amount is already net of discount, so gross = sales / (1 - rate).
    """
    rates = _discount_rate(df)
    mask = rates > threshold
    deep = df.loc[mask]
    deep_rates = rates.loc[mask]
    given = (deep["Sales_Amount"] / (1 - deep_rates) - deep["Sales_Amount"]).sum()
    return {
        "orders": len(deep),
        "order_share": len(deep) / len(df) * 100 if len(df) else 0.0,
        "discount_value": float(given),
    }


def insights(df: pd.DataFrame) -> list[str]:
    """Plain-English findings that handle missing bands and zero-valued data safely."""
    s = band_summary(df)
    if len(s) < 2:
        return ["Not enough discount variety in the current filters to compare bands."]

    low, high = s.iloc[0], s.iloc[-1]
    margin = df["Profit"] / df["Sales_Amount"].where(df["Sales_Amount"] != 0)
    corr = _discount_rate(df).corr(margin)
    corr_text = f"{corr:+.2f}" if pd.notna(corr) else "not available"
    margin_spread = s["Margin"].max() - s["Margin"].min()
    if low["Units_per_Order"] > 0:
        unit_change = (high["Units_per_Order"] / low["Units_per_Order"] - 1) * 100
        unit_line = (
            f"{high['Discount_Band']} orders average {high['Units_per_Order']:.2f} units "
            f"vs {low['Units_per_Order']:.2f} for {low['Discount_Band']} ({unit_change:+.1f}%)."
        )
        if abs(unit_change) < 5:
            unit_line = "Deeper discounts do not buy more volume: " + unit_line
        else:
            unit_line = "Units per order comparison: " + unit_line
    else:
        unit_line = "Units-per-order comparison is unavailable because the lowest discount band has zero average quantity."

    lines = [
        f"Profit margin ranges {s['Margin'].min():.1f}%–{s['Margin'].max():.1f}% "
        f"({margin_spread:.1f} pts) across discount bands; correlation between discount and margin is {corr_text}.",
        unit_line,
    ]
    cost = deep_discount_cost(df)
    lines.append(
        f"{cost['order_share']:.0f}% of orders ({cost['orders']:,}) get more than 20% off, worth about {inr(cost['discount_value'])} "
        "of price given away (estimate assumes Sales_Amount is after discount). If volume does not respond, capping discounts at ~15–20% is worth testing."
    )
    return lines
