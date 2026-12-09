"""Tests for the pure-pandas layers (no web server needed).

Run:  pytest -q
"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import analytics  # noqa: E402
import chatbot  # noqa: E402


@pytest.fixture(scope="module")
def df():
    return analytics.load_data()


# ---------------- loading / cleaning ----------------
def test_loads_the_orders_sheet_not_a_pivot_sheet(df):
    assert len(df) == 15000
    assert set(analytics.REQUIRED) <= set(df.columns)


def test_cleaning_removes_duplicates_and_bad_values():
    raw = pd.DataFrame([
        ["O1", "2024-01-05", "C1", "Beauty", "Perfume", "Delhi", "Delhi", "UPI", 2, 100, 0.1, 20],
        ["O1", "2024-01-05", "C1", "Beauty", "Perfume", "Delhi", "Delhi", "UPI", 2, 100, 0.1, 20],   # duplicate
        ["O2", "not a date", "C2", "Beauty", "Perfume", "Delhi", "Delhi", "UPI", 1, 50, 0.0, 5],      # bad date
        ["O3", "2024-02-01", "C3", None, "Perfume", "Delhi", "Delhi", "UPI", "x", 70, None, 7],       # missing values
    ], columns=analytics.REQUIRED)
    out = analytics.clean(raw)
    assert list(out["Order_ID"]) == ["O1", "O3"]
    assert out.loc[1, "Product_Category"] == "Unknown"
    assert out.loc[1, "Quantity"] == 0 and out.loc[1, "Discount"] == 0


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="missing required columns"):
        analytics.clean(pd.DataFrame({"Order_ID": [1]}))


# ---------------- numbers match the workbook's own Analysis sheet ----------------
def test_kpis_match_workbook_analysis_sheet(df):
    k = analytics.kpis(df)
    assert k["sales"] == 49384840
    assert k["profit"] == pytest.approx(7377771.09, abs=0.01)
    assert k["orders"] == 15000
    assert k["avg_discount"] == pytest.approx(15.01, abs=0.01)   # a percentage, not 0.15


def test_payload_is_json_safe_and_consistent(df):
    payload = analytics.dashboard_payload(df)
    json.dumps(payload)
    cube = payload["cube"]
    assert sum(map(sum, cube["sales"])) == pytest.approx(payload["kpis"]["sales"])
    assert sum(map(sum, cube["profit"])) == pytest.approx(payload["kpis"]["profit"], abs=0.05)
    assert len(cube["sales"]) == len(cube["states"]) and len(cube["sales"][0]) == len(cube["categories"])
    cal = payload["calendar"]
    assert cal["years"] == [2023, 2024] and len(cal["sales"][0]) == 12
    assert len(payload["top_products"]) == 10 and len(payload["monthly_sales"]) == 24


def test_inr_formatting():
    assert analytics.inr(7230100) == "₹72,30,100"
    assert analytics.inr(999) == "₹999"
    assert analytics.inr(1234) == "₹1,234"
    assert analytics.inr(-125000) == "-₹1,25,000"
    assert analytics.inr(0) == "₹0"


# ---------------- chatbot ----------------
def ask(df, question):
    return chatbot.rule_based_answer(df, question)


def test_highest_state_and_category(df):
    assert "**Rajasthan**" in ask(df, "Which state has the highest sales?")
    assert "**Electronics**" in ask(df, "Which category is most profitable?")


def test_top_n_and_bottom_n(df):
    text = ask(df, "Top 5 products by revenue")
    assert text.count("\n") == 5 and "1. Tablet" in text
    assert "Bottom 3 products by profit" in ask(df, "bottom 3 products by profit")


def test_payment_mode_popularity(df):
    assert "**Cash on Delivery**" in ask(df, "Most used payment mode")


def test_filters_and_totals(df):
    assert "₹35,59,159" in ask(df, "Sales in Delhi for 2024")
    assert "2,156" in ask(df, "how many orders in Karnataka")
    assert "15.01%" in ask(df, "average discount")


def test_month_filter(df):
    text = ask(df, "sales in March 2024")
    expected = analytics.inr(df[(df.MonthNo == 3) & (df.Year == 2024)].Sales_Amount.sum())
    assert expected in text


def test_compare_two_values(df):
    text = ask(df, "Compare Electronics vs Clothing")
    assert "Electronics:" in text and "Clothing:" in text and "leads on sales" in text
    # Delhi is both a state and a city: naming another city makes it a city comparison
    text = ask(df, "Delhi vs Mumbai")
    assert "Delhi:" in text and "Mumbai:" in text
    expected = analytics.inr(df[df.City == "Mumbai"].Sales_Amount.sum())
    assert expected in text


def test_margin_is_not_confused_with_profit(df):
    text = ask(df, "profit margin by category")
    assert text.startswith("Profit margin by category")
    assert "1. Electronics: 15.16%" in text   # a percentage margin, not a rupee profit figure


def test_trend_overview_and_help(df):
    assert "Best month" in ask(df, "Monthly sales trend")
    assert "Overview" in ask(df, "Give me an overview")
    assert "Try:" in ask(df, "hello")


def test_unknown_place_is_not_silently_ignored(df):
    text = ask(df, "sales in Mars")
    assert "don't have data" in text and "Mars" in text


def test_nonsense_and_empty_input(df):
    assert "not sure" in ask(df, "what is the weather")
    assert "Try:" in ask(df, "   ")


def test_answer_falls_back_when_gemini_fails(df, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")

    def boom(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(chatbot, "gemini_answer", boom)
    result = chatbot.answer(df, "Which state has the highest sales?")
    assert result["source"] == "built-in" and "Rajasthan" in result["answer"] and "notice" in result


def test_answer_uses_gemini_when_available(df, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.setattr(chatbot, "gemini_answer", lambda *a, **k: "From Gemini")
    assert chatbot.answer(df, "anything") == {"answer": "From Gemini", "source": "gemini"}


def test_gemini_context_is_compact_and_valid_json(df):
    context = chatbot.build_context(df)
    assert len(context) < 20000
    assert json.loads(context)["kpis"]["orders"] == 15000
