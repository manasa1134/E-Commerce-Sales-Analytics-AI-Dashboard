"""Chat assistant for the dashboard.

* With GEMINI_API_KEY set, questions go to Gemini together with a compact summary
  of the data, so answers stay grounded in the real numbers.
* Without a key (or if Gemini fails) a built-in analyst answers directly from the
  DataFrame: rankings, totals, trends, comparisons and overviews, with filters
  such as "in Delhi", "for Electronics" or "in 2024".

No web framework is imported here.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

import pandas as pd

from analytics import inr
import discount as discount_mod
import forecast as forecast_mod
import rfm as rfm_mod

from analytics import MONTH_NAMES, discount_to_percent, inr, kpis, state_category_cube

MONTH_FULL = ["January", "February", "March", "April", "May", "June",
              "July", "August", "September", "October", "November", "December"]

# --------------------------------------------------------------------------
# Vocabulary
# --------------------------------------------------------------------------
# Columns a question can filter on, in priority order (State wins over City for "Delhi").
ENTITY_COLUMNS = ["State", "Product_Category", "Payment_Mode", "Product_Name", "City"]
ALIASES = {"cod": ("Payment_Mode", "Cash on Delivery"), "cash on delivery": ("Payment_Mode", "Cash on Delivery")}

DIMENSIONS = {  # key -> (column, keywords)
    "state": ("State", ["state", "states", "region", "regions"]),
    "category": ("Product_Category", ["category", "categories"]),
    "product": ("Product_Name", ["product", "products", "item", "items"]),
    "payment": ("Payment_Mode", ["payment", "payments", "mode", "modes", "method", "methods"]),
    "city": ("City", ["city", "cities"]),
    "customer": ("Customer_ID", ["customer", "customers", "buyer", "buyers"]),
    "month": ("Month", ["month", "months", "monthly"]),
    "year": ("Year", ["year", "years", "yearly", "annual"]),
}
SINGULAR = {"State": "state", "Product_Category": "category", "Product_Name": "product",
            "Payment_Mode": "payment mode", "City": "city", "Customer_ID": "customer",
            "Month": "month", "Year": "year"}
PLURAL = {"State": "states", "Product_Category": "categories", "Product_Name": "products",
          "Payment_Mode": "payment modes", "City": "cities", "Customer_ID": "customers",
          "Month": "months", "Year": "years"}

METRIC_WORDS = {
    "margin": ["margin", "margins"],
    "profit": ["profit", "profits", "profitable", "profitability", "earning", "earnings", "earn"],
    "discount": ["discount", "discounts", "discounted"],
    "quantity": ["quantity", "units", "unit", "sold", "volume", "pieces"],
    "orders": ["order", "orders", "purchases", "transactions"],
    "sales": ["sales", "revenue", "sell", "selling", "turnover", "generate", "generates"],
}
POPULARITY_WORDS = {"popular", "used", "common", "commonly", "frequently", "often", "preferred", "favourite", "favorite"}
PHRASE = {"sales": "sales", "profit": "profit", "orders": "orders", "quantity": "units sold",
          "margin": "profit margin", "discount": "average discount", "customers": "customers"}
COUNT_METRICS = {"orders", "quantity", "customers"}
ADDITIVE_METRICS = {"sales", "profit", "orders", "quantity"}

MAX_WORDS = {"top", "highest", "most", "best", "maximum", "max", "leading", "biggest", "largest",
             "greatest", "strongest", "higher", "popular", "used"}
MIN_WORDS = {"lowest", "least", "worst", "minimum", "min", "smallest", "weakest", "bottom", "fewest", "lower"}
BREAKDOWN_WORDS = {"by", "wise", "each", "every", "per", "breakdown", "distribution", "split", "all", "list", "ranking", "rank"}
TREND_WORDS = {"trend", "trends", "seasonal", "seasonality", "growth", "trajectory", "timeline"}
OVERVIEW_WORDS = {"summary", "summarize", "summarise", "overview", "insights", "insight", "highlights", "overall", "report"}
COMPARE_WORDS = {"vs", "versus", "compare", "comparison", "difference", "against"}
GREETING_WORDS = {"hi", "hello", "hey", "help", "thanks", "thank", "hola", "namaste"}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}

HELP_TEXT = (
    "I'm your sales analyst. I answer straight from the 15,000-order dataset. Try:\n"
    "• Which state has the highest sales?\n"
    "• Who are my best customers?\n"
    "• Are discounts worth it?\n"
    "• Forecast next 6 months\n"
    "• What should I do to improve sales?\n"
    "• Top 5 products by revenue\n"
    "• Compare Electronics vs Clothing\n"
    "• Give me an overview"
)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def _count(value: float) -> str:
    return inr(value).replace("₹", "")


def _fmt(metric: str, value: float) -> str:
    if metric in ("sales", "profit"):
        return inr(value)
    if metric in ("margin", "discount"):
        return f"{value:.2f}%"
    return _count(value)


def _label(column: str, key: Any) -> str:
    if column == "Month":
        return pd.Period(str(key), freq="M").strftime("%b %Y")
    return str(key)


def _has_word(text: str, words: list[str] | set[str]) -> int:
    """Index of the earliest whole-word match, or -1."""
    best = -1
    for word in words:
        match = re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text)
        if match and (best == -1 or match.start() < best):
            best = match.start()
    return best


def _apply(df: pd.DataFrame, filters: dict[str, list]) -> pd.DataFrame:
    for column, values in filters.items():
        df = df[df[column].isin(values)]
    return df


def _scope(filters: dict[str, list]) -> str:
    values = []
    for column, vals in filters.items():
        values += [MONTH_NAMES[v - 1] if column == "MonthNo" else str(v) for v in vals]
    return " for " + ", ".join(values) if values else ""


def metric_value(df: pd.DataFrame, metric: str) -> float:
    if metric == "sales":
        return float(df["Sales_Amount"].sum())
    if metric == "profit":
        return float(df["Profit"].sum())
    if metric == "quantity":
        return float(df["Quantity"].sum())
    if metric == "orders":
        return float(df["Order_ID"].nunique())
    if metric == "customers":
        return float(df["Customer_ID"].nunique())
    if metric == "margin":
        sales = float(df["Sales_Amount"].sum())
        return float(df["Profit"].sum()) / sales * 100 if sales else 0.0
    if metric == "discount":
        return discount_to_percent(df)
    raise ValueError(metric)


def metric_by(df: pd.DataFrame, column: str, metric: str) -> pd.Series:
    group = df.groupby(column)
    if metric == "sales":
        series = group["Sales_Amount"].sum()
    elif metric == "profit":
        series = group["Profit"].sum()
    elif metric == "quantity":
        series = group["Quantity"].sum()
    elif metric == "orders":
        series = group["Order_ID"].nunique()
    elif metric == "customers":
        series = group["Customer_ID"].nunique()
    elif metric == "margin":
        series = group["Profit"].sum() / group["Sales_Amount"].sum() * 100
    elif metric == "discount":
        scale = 100 if float(df["Discount"].max()) <= 1.0 else 1
        series = group["Discount"].mean() * scale
    else:
        raise ValueError(metric)
    return series.sort_values(ascending=False)


def _spread_note(series: pd.Series) -> str:
    if len(series) < 3 or float(series.max()) <= 0:
        return ""
    gap = (float(series.max()) - float(series.min())) / float(series.max()) * 100
    if gap < 10:
        return f"\nNote: results are close, the top and bottom differ by only {gap:.1f}%."
    return ""


# --------------------------------------------------------------------------
# Question parsing
# --------------------------------------------------------------------------
def _parse(df: pd.DataFrame, question: str) -> dict[str, Any]:
    work = " " + question.lower().replace(" and ", " & ") + " "
    work = re.sub(r"product (category|categories)", r"\1", work)

    # 1) Entity filters (longest value first so "T-Shirt" wins over "Shirt").
    filters: dict[str, list] = {}
    candidates = []
    for priority, column in enumerate(ENTITY_COLUMNS):
        for value in df[column].unique():
            candidates.append((len(value), priority, column, str(value)))
    candidates.sort(key=lambda c: (-c[0], c[1]))
    for alias, (column, value) in ALIASES.items():
        if value in set(df[column].unique()):
            pattern = rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"
            if re.search(pattern, work):
                filters.setdefault(column, []).append(value)
                work = re.sub(pattern, " ", work)
    for _, _, column, value in candidates:
        pattern = rf"(?<![a-z0-9]){re.escape(value.lower())}(?![a-z0-9])"
        if re.search(pattern, work):
            if value not in filters.get(column, []):
                filters.setdefault(column, []).append(value)
            work = re.sub(pattern, " ", work)

    # 1b) A "Delhi" that is both a state and a city: when another city is named, it is a city.
    if filters.get("City") and filters.get("State"):
        cities = set(df["City"].unique())
        moved = [s for s in filters["State"] if s in cities]
        if moved:
            filters["City"] += [s for s in moved if s not in filters["City"]]
            filters["State"] = [s for s in filters["State"] if s not in moved]
            if not filters["State"]:
                del filters["State"]

    # 1c) Month names ("in March"). "may" only counts after in/for/of, so "may I ask" is safe.
    for number, name in enumerate(MONTH_NAMES, 1):
        full = MONTH_FULL[number - 1].lower()
        short = name.lower()
        pattern = rf"(?<![a-z0-9])(?:{full}|{short}|sept)(?![a-z0-9])" if short == "sep" else rf"(?<![a-z0-9])(?:{full}|{short})(?![a-z0-9])"
        if short == "may":
            pattern = r"(?<=\bin )may(?![a-z0-9])|(?<=\bfor )may(?![a-z0-9])|(?<=\bof )may(?![a-z0-9])"
        if re.search(pattern, work):
            filters.setdefault("MonthNo", []).append(number)
            work = re.sub(pattern, " ", work)

    # 2) Years that exist in the data.
    years = {int(y) for y in df["Year"].unique()}
    for match in re.findall(r"(?<!\d)(20\d\d)(?!\d)", work):
        if int(match) in years and int(match) not in filters.get("Year", []):
            filters.setdefault("Year", []).append(int(match))
    work = re.sub(r"(?<!\d)20\d\d(?!\d)", " ", work)

    tokens = set(re.findall(r"[a-z]+", work))

    # 3) "top 5", "bottom three", ...
    top_n, n_direction = None, None
    match = re.search(r"\b(top|bottom|best|worst)\s+(\d+|" + "|".join(NUMBER_WORDS) + r")\b", work)
    if match:
        raw = match.group(2)
        top_n = int(raw) if raw.isdigit() else NUMBER_WORDS[raw]
        n_direction = "min" if match.group(1) in ("bottom", "worst") else "max"
        top_n = max(1, min(top_n, 25))

    # 4) Metrics, in order of mention.
    wants_count = bool(tokens & {"many", "unique", "number", "count"})
    found = []
    for metric, words in METRIC_WORDS.items():
        index = _has_word(work, words)
        if index >= 0:
            found.append((index, metric))
    if "customers" in tokens and wants_count:
        found.append((work.find("customer"), "customers"))
    metrics = [m for _, m in sorted(found)]
    if "margin" in metrics:  # "profit margin" is one thing: the margin, not profit
        metrics = [m for m in metrics if m != "profit"]
    if not metrics and tokens & POPULARITY_WORDS:
        metrics = ["orders"]

    # 5) Dimension = the earliest dimension word in the question.
    dimension, best_index = None, -1
    for key, (column, words) in DIMENSIONS.items():
        if key == "customer" and "customers" in metrics:
            continue
        index = _has_word(work, words)
        if index >= 0 and (best_index == -1 or index < best_index):
            dimension, best_index = column, index

    superlative = n_direction
    if superlative is None:
        if tokens & MIN_WORDS:
            superlative = "min"
        elif tokens & MAX_WORDS:
            superlative = "max"
    if "which" in tokens and dimension and superlative is None:
        superlative = "max"

    return {
        "filters": filters, "tokens": tokens, "top_n": top_n, "superlative": superlative,
        "metrics": metrics, "dimension": dimension,
        "breakdown": bool(tokens & BREAKDOWN_WORDS), "work": work,
    }


# --------------------------------------------------------------------------
# Answer builders
# --------------------------------------------------------------------------
def _ranking(sub: pd.DataFrame, parsed: dict[str, Any]) -> str:
    column = parsed["dimension"]
    metric = (parsed["metrics"] or ["sales"])[0]
    series = metric_by(sub, column, metric)
    scope = _scope(parsed["filters"])
    superlative, top_n = parsed["superlative"], parsed["top_n"]
    total = float(series.sum()) if metric in ADDITIVE_METRICS else None

    def share(value: float) -> str:
        return f" ({value / total * 100:.1f}%)" if total else ""

    def line(rank: int, key: Any, value: float) -> str:
        return f"{rank}. {_label(column, key)}: {_fmt(metric, value)}{share(value)}"

    if superlative == "min":
        series = series.sort_values(ascending=True)

    if top_n and top_n > 1:
        direction = "Bottom" if superlative == "min" else "Top"
        shown = series.head(top_n)
        lines = [line(i, k, v) for i, (k, v) in enumerate(shown.items(), 1)]
        return f"{direction} {len(shown)} {PLURAL[column]} by {PHRASE[metric]}{scope}:\n" + "\n".join(lines) + _spread_note(series)

    if superlative:
        key, value = next(iter(series.items()))
        if metric in COUNT_METRICS:
            adjective = "fewest" if superlative == "min" else "most"
        else:
            adjective = "lowest" if superlative == "min" else "highest"
        text = f"**{_label(column, key)}** has the {adjective} {PHRASE[metric]}{scope}: {_fmt(metric, value)}{share(value)}."
        runners = list(series.items())[1:4]
        if runners:
            text += "\nNext: " + "; ".join(f"{_label(column, k)} {_fmt(metric, v)}" for k, v in runners) + "."
        return text + _spread_note(series)

    ordered = series.sort_values(ascending=False)
    shown = ordered.head(10)
    lines = [line(i, k, v) for i, (k, v) in enumerate(shown.items(), 1)]
    more = f"\n(+{len(ordered) - len(shown)} more)" if len(ordered) > len(shown) else ""
    return f"{PHRASE[metric].capitalize()} by {SINGULAR[column]}{scope}:\n" + "\n".join(lines) + more + _spread_note(ordered)


def _trend(sub: pd.DataFrame, parsed: dict[str, Any]) -> str:
    metric = (parsed["metrics"] or ["sales"])[0]
    if metric in ("margin", "discount", "customers"):
        metric = "sales"
    scope = _scope(parsed["filters"])
    monthly = metric_by(sub, "Month", metric).sort_index()
    if monthly.empty:
        return "There is no monthly data for that selection."
    best_key, best = monthly.idxmax(), float(monthly.max())
    worst_key, worst = monthly.idxmin(), float(monthly.min())
    lines = [
        f"Monthly {PHRASE[metric]} trend{scope} ({_label('Month', monthly.index[0])} to {_label('Month', monthly.index[-1])}):",
        f"• Best month: {_label('Month', best_key)} at {_fmt(metric, best)}",
        f"• Weakest month: {_label('Month', worst_key)} at {_fmt(metric, worst)}",
        f"• Average month: {_fmt(metric, float(monthly.mean()))}",
    ]
    yearly = metric_by(sub, "Year", metric).sort_index()
    if len(yearly) >= 2:
        parts, years = [], list(yearly.items())
        for i, (year, value) in enumerate(years):
            text = f"{year}: {_fmt(metric, float(value))}"
            if i > 0 and years[i - 1][1]:
                change = (float(value) - float(years[i - 1][1])) / float(years[i - 1][1]) * 100
                text += f" ({change:+.1f}% vs {years[i - 1][0]})"
            parts.append(text)
        lines.append("• Yearly: " + " | ".join(parts))
    spread = (best - worst) / best * 100 if best else 0
    if spread < 35:
        lines.append("Note: monthly sales are fairly steady, with no strong seasonal swing.")
    return "\n".join(lines)


def _compare(base: pd.DataFrame, column: str, values: list, parsed: dict[str, Any]) -> str:
    rows = []
    for value in values:
        part = base[base[column] == value]
        rows.append((value, part, metric_value(part, "sales"), metric_value(part, "profit")))
    others = {k: v for k, v in parsed["filters"].items() if k != column}
    title = " vs ".join(str(v) for v in values) + _scope(others)
    lines = [f"**{title}**"]
    for value, part, sales, profit in rows:
        if part.empty:
            lines.append(f"• {value}: no orders")
            continue
        lines.append(
            f"• {value}: sales {inr(sales)}, profit {inr(profit)}, "
            f"orders {_count(metric_value(part, 'orders'))}, margin {metric_value(part, 'margin'):.2f}%"
        )
    ranked = sorted(rows, key=lambda r: r[2], reverse=True)
    if len(ranked) >= 2 and ranked[1][2] > 0:
        lead = (ranked[0][2] - ranked[1][2]) / ranked[1][2] * 100
        lines.append(f"{ranked[0][0]} leads on sales by {lead:.1f}%.")
    by_profit = sorted(rows, key=lambda r: r[3], reverse=True)
    if len(by_profit) >= 2 and by_profit[0][0] != ranked[0][0]:
        lines.append(f"{by_profit[0][0]} leads on profit.")
    return "\n".join(lines)


def _overview(sub: pd.DataFrame, parsed: dict[str, Any]) -> str:
    k = kpis(sub)
    lines = [
        f"**Overview{_scope(parsed['filters'])}**",
        f"• Sales {inr(k['sales'])}, profit {inr(k['profit'])} (margin {k['margin']:.2f}%)",
        f"• {_count(k['orders'])} orders, {_count(k['quantity'])} units, average discount {k['avg_discount']:.2f}%",
    ]
    tops = []
    for column, metric, name in [("State", "sales", "state"), ("Product_Category", "profit", "most profitable category"),
                                 ("Product_Name", "sales", "product"), ("Payment_Mode", "orders", "payment mode")]:
        if column in parsed["filters"] and len(parsed["filters"][column]) == 1:
            continue
        series = metric_by(sub, column, metric)
        if not series.empty:
            tops.append(f"{name}: {_label(column, series.index[0])}")
    if tops:
        lines.append("• Top " + " · ".join(tops))
    monthly = metric_by(sub, "Month", "sales")
    if len(monthly) > 1:
        lines.append(f"• Best month: {_label('Month', monthly.index[0])} ({inr(monthly.iloc[0])})")
    return "\n".join(lines)


def _totals(sub: pd.DataFrame, parsed: dict[str, Any]) -> str:
    scope = _scope(parsed["filters"])
    metrics = parsed["metrics"]
    if not metrics:  # a filter with no metric: show the standard slice summary
        metrics = ["sales", "profit", "orders", "discount", "quantity"]
        header = f"Here is the picture{scope}:"
    else:
        header = ""
    names = {"sales": "Total sales", "profit": "Total profit", "orders": "Total orders", "quantity": "Units sold",
             "margin": "Profit margin", "discount": "Average discount", "customers": "Unique customers"}
    lines = [f"• {names[m]}{scope if header == '' else ''}: {_fmt(m, metric_value(sub, m))}" for m in metrics]
    if len(lines) == 1 and not header:
        return lines[0].lstrip("• ")
    return (header + "\n" if header else "") + "\n".join(lines)


def _unknown_place(df: pd.DataFrame, question: str) -> str | None:
    """A capitalised name after in/for/from that is not in the data (e.g. "sales in Mars")."""
    known = {str(v).lower() for column in ENTITY_COLUMNS for v in df[column].unique()}
    known |= {m.lower() for m in MONTH_FULL} | {m.lower() for m in MONTH_NAMES} | {"cod"}
    for match in re.finditer(r"\b(?:in|for|from|at)\s+([A-Z][A-Za-z]{2,}(?:\s+[A-Z][A-Za-z]+)*)", question):
        name = match.group(1)
        lowered = name.lower()
        if lowered in known or any(lowered.startswith(k) or k.startswith(lowered) for k in known if len(k) > 3):
            continue
        if lowered in {"total", "general", "short", "detail", "details", "summary", "brief", "depth"}:
            continue
        return name
    return None


# --------------------------------------------------------------------------
# Public: built-in analyst
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Extra intents: customers (RFM), discounts, forecast, order value, quarters, advice
# --------------------------------------------------------------------------
SEGMENT_WORDS = {"segment", "segments", "segmentation", "rfm", "champions", "loyal", "churn", "retention", "lost", "valuable", "loyalty", "vip"}
FORECAST_WORDS = {"forecast", "predict", "prediction", "projection", "project", "future", "expect", "estimate"}
ADVICE_WORDS = {"improve", "increase", "boost", "grow", "recommend", "recommendation", "recommendations", "suggest", "suggestion",
                "strategy", "advice", "advise", "should", "action", "actions", "opportunity", "opportunities", "problem", "problems", "risk", "risks"}
DISCOUNT_QUESTION_WORDS = {"worth", "effect", "impact", "affect", "pay", "work", "works", "help", "helps", "useful", "relationship",
                           "correlation", "hurt", "reduce", "loss", "margin", "volume", "analysis", "insight", "insights", "good", "bad", "cap"}


NO_DATA = "There are no orders in the current selection. Widen the Year, State or Category filters in the sidebar."

RFM_EXPLAINER = ("RFM scores each customer on Recency (days since last order), Frequency (number of orders) and Monetary value (total spend), "
                 "each from 1 to 5, then groups them into segments like Champions or At Risk.\n\n")


def _rfm_answer(df: pd.DataFrame, question: str = "") -> str:
    if df.empty:
        return NO_DATA
    seg = rfm_mod.segment_summary(rfm_mod.compute_rfm(df))
    intro = RFM_EXPLAINER if re.search(r"what is|what's|meaning|explain|define", question.lower()) else ""
    lines = [intro + f"Customer segments (RFM) across {int(seg['Customers'].sum()):,} customers:"]
    for _, r in seg.iterrows():
        lines.append(f"• {r['Segment']}: {int(r['Customers']):,} customers ({r['Customer_Share']:.1f}%), {r['Revenue_Share']:.1f}% of sales, avg spend {inr(r['Avg_Spend'])}")
    lines.append("")
    lines.extend(rfm_mod.insights(seg))
    lines.append("See the Customer segments tab for charts and recommended actions.")
    return "\n".join(lines).replace("**", "")


def _discount_answer(df: pd.DataFrame) -> str:
    if df.empty:
        return NO_DATA
    lines = ["Discount vs profit:"] + ["• " + x for x in discount_mod.insights(df)]
    lines.append("See the Discount vs profit tab for the charts.")
    return "\n".join(lines)


def _forecast_answer(df: pd.DataFrame, question: str) -> str:
    series = forecast_mod.monthly_series(df)
    if len(series) < 18:
        return (f"The current selection covers only {len(series)} month(s) of data. A forecast needs at least 18 months, "
                "so select both years (and more states/categories) in the sidebar filters.")
    res = forecast_mod.forecast(series, 12)
    fc = res["forecast"]
    wanted = 12 if re.search(r"year|12", question.lower()) else 3 if re.search(r"quarter|3 month|three month", question.lower()) else 1 if "next month" in question.lower() else 6
    show = fc.head(wanted)
    lines = [f"Sales forecast using the {res['model']} model (best on back-test, ~{res['scores'].iloc[0]['MAPE']:.1f}% error):"]
    for _, r in show.iterrows():
        lines.append(f"• {r['Month']:%b %Y}: {inr(r['Forecast'])} (range {inr(r['Lower'])} – {inr(r['Upper'])})")
    if wanted > 1:
        lines.append(f"Total for {wanted} months: {inr(show['Forecast'].sum())}")
    lines.append("Sales are stable month to month, so treat this as a baseline, not a promise.")
    return "\n".join(lines)


def _aov_answer(df: pd.DataFrame) -> str:
    if df.empty:
        return NO_DATA
    aov = df["Sales_Amount"].sum() / len(df)
    by_cat = (df.groupby("Product_Category")["Sales_Amount"].mean()).sort_values(ascending=False)
    top = ", ".join(f"{k} ₹{v:,.0f}" for k, v in by_cat.items())
    per_customer = df["Sales_Amount"].sum() / df["Customer_ID"].nunique()
    orders_pc = len(df) / df["Customer_ID"].nunique()
    return (f"Average order value: ₹{aov:,.0f}\nBy category: {top}\n"
            f"Each customer spends ₹{per_customer:,.0f} on average across {orders_pc:.1f} orders.")


def _quarter_answer(df: pd.DataFrame) -> str:
    q = df.assign(Quarter=df["Order_Date"].dt.to_period("Q").astype(str)).groupby("Quarter")[["Sales_Amount", "Profit"]].sum()
    lines = ["Sales by quarter:"] + [f"• {k}: sales {inr(r['Sales_Amount'])}, profit {inr(r['Profit'])}" for k, r in q.iterrows()]
    best, worst = q["Sales_Amount"].idxmax(), q["Sales_Amount"].idxmin()
    lines.append(f"Best quarter: {best}. Weakest: {worst}.")
    return "\n".join(lines)


def _repeat_answer(df: pd.DataFrame) -> str:
    orders = df.groupby("Customer_ID")["Order_ID"].nunique()
    repeat = (orders > 1).mean() * 100
    return f"Repeat customers: {repeat:.1f}% of {len(orders):,} customers ordered more than once (average {orders.mean():.2f} orders per customer)."


def _advice_answer(df: pd.DataFrame) -> str:
    if df.empty:
        return NO_DATA
    seg = rfm_mod.segment_summary(rfm_mod.compute_rfm(df)).set_index("Segment")
    risk_share = sum(seg.loc[x, "Revenue_Share"] for x in ("At Risk", "Lost") if x in seg.index)
    cost = discount_mod.deep_discount_cost(df)
    bands = discount_mod.band_summary(df)
    flat = (len(bands) >= 2 and abs(bands.iloc[-1]["Units_per_Order"] / bands.iloc[0]["Units_per_Order"] - 1) < 0.05
            and bands["Margin"].max() - bands["Margin"].min() < 1.5)
    monthly = df.groupby(df["Order_Date"].dt.to_period("M"))["Sales_Amount"].sum()
    state = metric_by(df, "State", "sales")
    cat = metric_by(df, "Product_Category", "profit")

    tips = [f"Win back customers: At Risk + Lost customers hold {risk_share:.1f}% of this selection's historical revenue. "
            "Start a win-back campaign with the At Risk group, they used to buy often."]
    if flat:
        tips.append(f"Rethink deep discounts: {cost['order_share']:.0f}% of orders get more than 20% off (about {inr(cost['discount_value'])} given away), "
                    "yet units per order and margin do not improve. A/B test capping discounts at 15–20%.")
    else:
        tips.append(f"Review discounts: {cost['order_share']:.0f}% of orders get more than 20% off (about {inr(cost['discount_value'])} given away). "
                    "Check the Discount vs profit tab to see whether deeper discounts raise volume or hurt margin.")
    if "Champions" in seg.index:
        c = seg.loc["Champions"]
        tips.append(f"Reward Champions: they bring {c['Revenue_Share']:.1f}% of sales from {c['Customer_Share']:.1f}% of customers, so loyalty perks protect the most revenue.")
    else:
        tips.append("Build loyalty: there are no Champions in this selection yet, so focus on getting repeat orders from new customers.")
    tips.append(f"Lean into what works: {cat.idxmax()} is the most profitable category and {state.idxmax()} the top state; "
                f"the weakest month is {monthly.idxmin().strftime('%b %Y')} ({inr(monthly.min())}), a good time to plan a promotion.")
    lines = ["Data-backed opportunities (for the current filters):"] + [f"{i}. {t}" for i, t in enumerate(tips, 1)]
    lines.append("Differences between states and categories are small, so test changes before rolling them out.")
    return "\n".join(lines)


def _extra_intent(df: pd.DataFrame, question: str) -> str | None:
    text = question.lower()
    words = set(re.findall(r"[a-z]+", text))
    if words & ADVICE_WORDS and not re.search(r"\btop\b|\bhighest\b|\blowest\b", text):
        return _advice_answer(df)
    if words & FORECAST_WORDS or re.search(r"next (month|quarter|year|\d+ months?)", text):
        return _forecast_answer(df, question)
    if "discount" in text and words & DISCOUNT_QUESTION_WORDS:
        return _discount_answer(df)
    if words & SEGMENT_WORDS or re.search(r"(best|top|valuable|loyal|big|biggest) customers?", text) and not re.search(r"top \d+|top (one|two|three|four|five|six|seven|eight|nine|ten)", text):
        return _rfm_answer(df, question)
    if re.search(r"average order|avg order|\baov\b|order value|per order|spend per customer|average spend", text):
        return _aov_answer(df)
    if re.search(r"quarter|\bq[1-4]\b", text):
        return _quarter_answer(df)
    if re.search(r"repeat|returning|retention rate|orders per customer", text):
        return _repeat_answer(df)
    return None


# --------------------------------------------------------------------------
# Small talk (greetings, thanks, goodbye)
# --------------------------------------------------------------------------
def _small_talk(question: str) -> str | None:
    text = re.sub(r"[^a-z\s]", " ", question.lower())
    words = text.split()
    if not words or len(words) > 6:
        return None
    joined = " ".join(words)
    greet = re.match(r"^(h+i+|h+e+l+o+|h+e+y+|hii+|hola|namaste|namaskaram|namaskar|yo|sup|good (morning|afternoon|evening))\b", joined)
    if re.search(r"how are you|how r u|hows it going|what s up|whats up|how do you do", joined):
        return "I'm doing great, thanks for asking! 😊 I'm ready to dig into the sales data with you. What would you like to know?\n\n" + HELP_TEXT
    if re.search(r"\b(thanks|thank you|thankyou|thx|ty|tq|dhanyavadalu)\b", joined):
        return "You're welcome! 😊 Ask me anything else about the sales data whenever you like."
    if re.search(r"\b(bye|goodbye|see you|cya|good night)\b", joined):
        return "Bye! 👋 Come back anytime you want to explore the sales data."
    if re.search(r"who are you|what are you|your name|what can you do|what do you do|\bhelp\b", joined):
        return "I'm the AI sales analyst for this dashboard. I can answer questions about states, products, customers (RFM), discounts, forecasts and trends, and suggest what to do next.\n\n" + HELP_TEXT
    filler = {"there", "bot", "friend", "everyone", "all", "sir", "madam", "ji", "anna", "bro", "buddy", "assistant", "ai", "claude", "analyst", "morning", "afternoon", "evening", "good", "again"}
    rest = [w for w in words[1:] if w not in filler]
    if greet and not rest:
        return "Hi there! 👋 Great to see you. I'm your sales analyst: ask me about sales, customers, discounts, forecasts, or what to do next.\n\n" + HELP_TEXT
    return None


def rule_based_answer(df: pd.DataFrame, question: str) -> str:
    question = (question or "").strip()
    if not question:
        return HELP_TEXT
    if df.empty:
        return NO_DATA
    parsed = _parse(df, question)
    tokens, filters = parsed["tokens"], parsed["filters"]
    sub = _apply(df, filters)

    chat = _small_talk(question)
    if chat:
        return chat
    extra = _extra_intent(df, question)
    if extra:
        return extra
    unknown = _unknown_place(df, question)
    if unknown:
        return (f"I don't have data for \"{unknown}\".\n"
                f"States: {', '.join(sorted(df['State'].unique()))}.\n"
                f"Categories: {', '.join(sorted(df['Product_Category'].unique()))}.")
    if sub.empty:
        return f"I couldn't find any orders{_scope(filters)}. Try a different state, category or year."

    # Comparison: two or more values of the same column.
    compare_column = next((c for c, v in filters.items() if len(v) >= 2), None)
    if compare_column and (tokens & COMPARE_WORDS or not parsed["dimension"]):
        return _compare(_apply(df, {k: v for k, v in filters.items() if k != compare_column}),
                        compare_column, filters[compare_column], parsed)

    dimension = parsed["dimension"]
    time_dimension = dimension in ("Month", "Year")
    ranked_time = time_dimension and (parsed["superlative"] or parsed["top_n"])
    if tokens & OVERVIEW_WORDS:
        return _overview(sub, parsed)
    if tokens & TREND_WORDS or (time_dimension and not ranked_time):
        return _trend(sub, parsed)
    if dimension:
        return _ranking(sub, parsed)
    if parsed["metrics"] or filters:
        return _totals(sub, parsed)
    return "I'm not sure I understood that.\n\n" + HELP_TEXT


# --------------------------------------------------------------------------
# Gemini (optional)
# --------------------------------------------------------------------------
def ai_enabled() -> bool:
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def build_context(df: pd.DataFrame) -> str:
    """Compact, exact summary handed to Gemini so it never has to guess numbers."""
    def table(column: str, *metrics: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for metric in metrics:
            series = metric_by(df, column, metric)
            out[metric] = {_label(column, k): round(float(v), 2) for k, v in series.items()}
        return out

    cube = state_category_cube(df)
    seg = rfm_mod.segment_summary(rfm_mod.compute_rfm(df))
    bands = discount_mod.band_summary(df)
    series = forecast_mod.monthly_series(df)
    fc = forecast_mod.forecast(series, 6) if len(series) >= 18 else None
    quarterly = df.assign(Q=df["Order_Date"].dt.to_period("Q").astype(str)).groupby("Q")[["Sales_Amount", "Profit"]].sum()
    per_customer = df.groupby("Customer_ID")["Order_ID"].nunique()
    context = {
        "avg_order_value": round(float(df["Sales_Amount"].sum() / max(len(df), 1)), 2),
        "unique_customers": int(df["Customer_ID"].nunique()),
        "repeat_customer_pct": round(float((per_customer > 1).mean() * 100), 1),
        "customer_segments_rfm": [{k: (round(float(v), 1) if not isinstance(v, str) else v) for k, v in r.items()}
                                  for r in seg[["Segment", "Customers", "Customer_Share", "Revenue_Share", "Avg_Recency", "Avg_Frequency", "Avg_Spend"]].to_dict("records")],
        "discount_bands": [{k: (round(float(v), 2) if not isinstance(v, str) else v) for k, v in r.items()}
                           for r in bands[["Discount_Band", "Orders", "Margin", "Units_per_Order", "Avg_Order_Value"]].astype({"Discount_Band": str}).to_dict("records")],
        "forecast_next_6_months": ({f"{r['Month']:%b %Y}": round(float(r["Forecast"]), 0) for _, r in fc["forecast"].iterrows()}
                                   if fc else "not available: fewer than 18 months in the current selection"),
        "forecast_model": fc["model"] if fc else None,
        "quarterly": {k: {"sales": round(float(r["Sales_Amount"]), 0), "profit": round(float(r["Profit"]), 0)} for k, r in quarterly.iterrows()},
        "currency": "INR",
        "period": [df["Order_Date"].min().strftime("%Y-%m-%d"), df["Order_Date"].max().strftime("%Y-%m-%d")],
        "kpis": kpis(df),
        "by_state": table("State", "sales", "profit", "orders"),
        "by_category": table("Product_Category", "sales", "profit", "margin"),
        "by_payment_mode": table("Payment_Mode", "orders", "sales"),
        "by_city": table("City", "sales"),
        "by_year": table("Year", "sales", "profit"),
        "by_product": table("Product_Name", "sales", "profit", "quantity"),
        "monthly_sales": {_label("Month", k): round(float(v), 2) for k, v in metric_by(df, "Month", "sales").sort_index().items()},
        "state_x_category_sales": {s: dict(zip(cube["categories"], row)) for s, row in zip(cube["states"], cube["sales"])},
    }
    return json.dumps(context, separators=(",", ":"))


def _clean_history(history: list[dict[str, str]] | None) -> str:
    lines = []
    for turn in (history or [])[-6:]:
        role = "User" if turn.get("role") == "user" else "Assistant"
        lines.append(f"{role}: {str(turn.get('content', ''))[:600]}")
    return "\n".join(lines)


def gemini_answer(df: pd.DataFrame, question: str, history: list[dict[str, str]] | None = None, scope: str = "") -> str:
    from google import genai  # imported lazily: the app works without the package/key

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip())
    prompt = (
        "You are a friendly, sharp e-commerce business analyst inside a sales dashboard for a fresher data analyst's portfolio. "
        "Every number you quote must come from the DATA below; never invent figures. If the data cannot answer, say what is missing. "
        "You may give practical business advice, explain analytics concepts (RFM, margin, forecasting, discount strategy) and suggest next steps, "
        "grounded in this data. If the question is unrelated to sales analytics, answer in one short sentence and steer back to the data. "
        "Reply in the same language the user writes in (English, or Telugu/Hindi written in English letters). "
        "Amounts are in Indian rupees (use the ₹ sign). Lead with a direct answer, then at most three short bullet points of insight. "
        "Plain text with **bold** for key figures.\n\n"
        f"CURRENT DASHBOARD FILTERS: {scope or 'none (all data)'}. The DATA below already contains only these orders; mention the filters when relevant.\n\n"
        f"DATA (JSON):\n{build_context(df)}\n\n"
        f"CONVERSATION SO FAR:\n{_clean_history(history) or '(none)'}\n\n"
        f"User: {question}\nAssistant:"
    )
    response = client.models.generate_content(model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"), contents=prompt)
    return (response.text or "").strip()


def answer(df: pd.DataFrame, question: str, history: list[dict[str, str]] | None = None, scope: str = "") -> dict[str, Any]:
    """Answer a question. Returns {"answer", "source": "gemini"|"built-in", "notice"?}."""
    notice = None
    chat = _small_talk(question or "")
    if chat:
        return {"answer": chat, "source": "built-in"}
    if df.empty:
        return {"answer": NO_DATA, "source": "built-in"}
    if ai_enabled():
        try:
            text = gemini_answer(df, question, history, scope)
            if text:
                return {"answer": text, "source": "gemini"}
            notice = "Gemini returned an empty reply, so the built-in analyst answered."
        except Exception as exc:  # network, quota, bad key, missing package ...
            notice = f"Gemini is unavailable right now ({type(exc).__name__}), so the built-in analyst answered."
    result: dict[str, Any] = {"answer": rule_based_answer(df, question), "source": "built-in"}
    if notice:
        result["notice"] = notice
    return result
