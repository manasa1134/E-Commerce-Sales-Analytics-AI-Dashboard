"""RFM (Recency, Frequency, Monetary) customer segmentation. Pure pandas."""
from __future__ import annotations

import pandas as pd

SEGMENT_ORDER = ["Champions", "Loyal Customers", "Potential Loyalists",
                 "New Customers", "Need Attention", "At Risk", "Lost"]
SEGMENT_ACTIONS = {
    "Champions": "Reward them: early access, loyalty perks, ask for reviews.",
    "Loyal Customers": "Upsell higher-value products and bundle offers.",
    "Potential Loyalists": "Nudge a repeat purchase with a small, targeted offer.",
    "New Customers": "Onboard well: welcome offer and a quick follow-up.",
    "Need Attention": "Remind them with personalised recommendations.",
    "At Risk": "Win-back campaign: they used to buy often but have gone quiet.",
    "Lost": "Low-cost reactivation only; do not over-spend on discounts.",
}


def _score(series: pd.Series, ascending: bool = True) -> pd.Series:
    """Score 1-5 by rank quintile (rank first, so ties never break qcut)."""
    ranked = series.rank(method="first", ascending=ascending)
    if len(ranked) < 5:  # too few customers for quintiles: spread them over the 1-5 scale
        return ((ranked - 1) / max(len(ranked) - 1, 1) * 4 + 1).round().astype(int)
    return pd.qcut(ranked, 5, labels=[1, 2, 3, 4, 5]).astype(int)


def _segment(row) -> str:
    r, f, m = row["R"], row["F"], row["M"]
    if r >= 4 and f >= 4 and m >= 4:
        return "Champions"
    if r <= 2 and f >= 4:
        return "At Risk"
    if r <= 2 and f <= 2:
        return "Lost"
    if f >= 4 or (f >= 3 and m >= 4):
        return "Loyal Customers"
    if r >= 4 and f <= 2:
        return "New Customers"
    if r >= 3 and f >= 2:
        return "Potential Loyalists"
    return "Need Attention"


def compute_rfm(df: pd.DataFrame) -> pd.DataFrame:
    """One row per customer with Recency (days), Frequency (orders), Monetary (sales), scores and segment."""
    if df.empty:
        return pd.DataFrame(columns=["Customer_ID", "Recency", "Frequency", "Monetary", "Profit", "R", "F", "M", "RFM_Score", "Segment"])
    snapshot = df["Order_Date"].max() + pd.Timedelta(days=1)
    rfm = df.groupby("Customer_ID").agg(
        Recency=("Order_Date", lambda d: (snapshot - d.max()).days),
        Frequency=("Order_ID", "nunique"),
        Monetary=("Sales_Amount", "sum"),
        Profit=("Profit", "sum"),
    ).reset_index()
    rfm["R"] = _score(rfm["Recency"], ascending=False)   # recent = high score
    rfm["F"] = _score(rfm["Frequency"])
    rfm["M"] = _score(rfm["Monetary"])
    rfm["RFM_Score"] = rfm["R"].astype(str) + rfm["F"].astype(str) + rfm["M"].astype(str)
    rfm["Segment"] = rfm.apply(_segment, axis=1)
    return rfm


def segment_summary(rfm: pd.DataFrame) -> pd.DataFrame:
    """Customers, revenue share, average R/F/M and recommended action per segment."""
    total = rfm["Monetary"].sum()
    if rfm.empty:
        return pd.DataFrame(columns=["Segment", "Customers", "Revenue", "Profit", "Avg_Recency", "Avg_Frequency", "Avg_Spend", "Revenue_Share", "Customer_Share", "Action"])
    out = rfm.groupby("Segment").agg(
        Customers=("Customer_ID", "count"),
        Revenue=("Monetary", "sum"),
        Profit=("Profit", "sum"),
        Avg_Recency=("Recency", "mean"),
        Avg_Frequency=("Frequency", "mean"),
        Avg_Spend=("Monetary", "mean"),
    ).reset_index()
    out["Revenue_Share"] = out["Revenue"] / total * 100 if total else 0.0
    out["Customer_Share"] = out["Customers"] / len(rfm) * 100
    out["Action"] = out["Segment"].map(SEGMENT_ACTIONS)
    out["_o"] = out["Segment"].map({s: i for i, s in enumerate(SEGMENT_ORDER)})
    return out.sort_values("_o").drop(columns="_o").reset_index(drop=True)


def insights(summary: pd.DataFrame) -> list[str]:
    """Plain-English findings for the top of the tab."""
    s = summary.set_index("Segment")
    lines = []
    if summary.empty:
        return ["No customers in the current selection."]
    top = summary.sort_values("Revenue_Share", ascending=False).iloc[0]
    lines.append(f"**{top['Segment']}** are the biggest revenue source: {top['Customer_Share']:.1f}% of customers bring {top['Revenue_Share']:.1f}% of sales.")
    if "Champions" in s.index:
        c = s.loc["Champions"]
        lines.append(f"**Champions** ({int(c['Customers']):,} customers) spend ₹{c['Avg_Spend']:,.0f} each on average and last ordered ~{c['Avg_Recency']:.0f} days ago.")
    risk = [seg for seg in ("At Risk", "Lost") if seg in s.index]
    if risk:
        share = sum(s.loc[x, "Revenue_Share"] for x in risk)
        lines.append(f"**At Risk + Lost** customers hold {share:.1f}% of historical revenue: a win-back campaign is the clearest opportunity.")
    return lines
