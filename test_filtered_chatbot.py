"""The chatbot must answer from the filtered data and survive small selections."""
import pytest

import analytics
import chatbot
import rfm


@pytest.fixture(scope="module")
def full():
    return analytics.load_data()


QUESTIONS = ["are discounts worth it", "forecast next 6 months", "who are my best customers",
             "what should i do to improve sales", "average order value", "give me an overview",
             "which product has the highest sales", "sales by quarter", "repeat customers rate", "hi"]


@pytest.mark.parametrize("name", ["year_2024", "one_state_category", "three_rows", "one_row", "empty"])
def test_no_question_crashes_on_small_or_empty_selections(full, name):
    subsets = {
        "year_2024": full[full["Year"] == 2024],
        "one_state_category": full[(full["State"] == "Rajasthan") & (full["Product_Category"] == "Electronics")],
        "three_rows": full.head(3),
        "one_row": full.head(1),
        "empty": full[full["State"] == "Nowhere"],
    }
    df = subsets[name]
    for q in QUESTIONS:
        assert isinstance(chatbot.rule_based_answer(df, q), str)
        assert isinstance(chatbot.answer(df, q)["answer"], str)
    if len(df):
        chatbot.build_context(df)  # Gemini context must build for any selection


def test_answer_uses_only_the_filtered_orders(full):
    sub = full[(full["State"] == "Karnataka") & (full["Product_Category"] == "Electronics") & (full["Year"] == 2024)]
    top_sub = sub.groupby("Product_Name")["Sales_Amount"].sum().idxmax()
    reply = chatbot.answer(sub, "which product has the highest sales")["answer"]
    assert top_sub in reply
    assert analytics.inr(sub.groupby("Product_Name")["Sales_Amount"].sum().max()) in reply


def test_filtered_total_differs_from_full_total(full):
    sub = full[full["State"] == "Karnataka"]
    assert chatbot.answer(sub, "total sales")["answer"] != chatbot.answer(full, "total sales")["answer"]
    assert analytics.inr(sub["Sales_Amount"].sum()) in chatbot.answer(sub, "total sales")["answer"]


def test_forecast_needs_18_months_message(full):
    msg = chatbot.answer(full[full["Year"] == 2024], "forecast next 6 months")["answer"]
    assert "18 months" in msg


def test_empty_selection_message(full):
    assert "no orders" in chatbot.answer(full.iloc[0:0], "total sales")["answer"].lower()


def test_rfm_handles_few_customers(full):
    out = rfm.compute_rfm(full.head(3))
    assert len(out) == 3 and out["R"].between(1, 5).all()
    assert rfm.compute_rfm(full.iloc[0:0]).empty
    assert rfm.segment_summary(rfm.compute_rfm(full.iloc[0:0])).empty


def test_scope_is_accepted_by_answer(full):
    assert chatbot.answer(full.head(200), "hi", scope="State: X")["source"] == "built-in"
