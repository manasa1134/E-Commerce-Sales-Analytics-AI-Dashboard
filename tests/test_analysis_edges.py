"""Regression tests for discount normalization and forecast edge cases."""
import numpy as np
import pandas as pd
import pytest

import discount
import forecast


@pytest.mark.parametrize("values", [
    [0, 5, 10, 15, 20, 25, 30],
    [0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30],
])
def test_discount_bands_support_percentage_and_fraction_storage(values):
    df = pd.DataFrame({
        "Order_ID": [f"O{i}" for i in range(len(values))],
        "Discount": values,
        "Sales_Amount": [100.0] * len(values),
        "Profit": [20.0] * len(values),
        "Quantity": [1] * len(values),
        "Product_Category": ["A"] * len(values),
    })
    result = discount.add_band(df)
    assert result["Discount_Band"].notna().all()
    assert result["Discount_Band"].astype(str).tolist() == [
        "0-5%", "0-5%", "6-10%", "11-15%", "16-20%", "21-25%", "26%+"
    ]


def test_deep_discount_cost_normalizes_percentage_values():
    df = pd.DataFrame({
        "Order_ID": ["A", "B"],
        "Discount": [15, 25],
        "Sales_Amount": [100.0, 100.0],
        "Profit": [20.0, 10.0],
        "Quantity": [1, 1],
        "Product_Category": ["A", "A"],
    })
    result = discount.deep_discount_cost(df)
    assert result["orders"] == 1
    assert result["discount_value"] == pytest.approx(100 / 0.75 - 100)


def test_discount_insights_handle_zero_units_in_low_band():
    df = pd.DataFrame({
        "Order_ID": ["A", "B"],
        "Discount": [5, 25],
        "Sales_Amount": [100.0, 100.0],
        "Profit": [20.0, 10.0],
        "Quantity": [0, 2],
        "Product_Category": ["A", "A"],
    })
    assert discount.insights(df)


def test_mape_skips_zero_actual_months_without_division_errors():
    assert forecast.mape(np.array([0, 100]), np.array([10, 110])) == pytest.approx(10.0)
    assert forecast.mape(np.array([0, 0]), np.array([0, 0])) == 0.0
    assert forecast.mape(np.array([0, 0]), np.array([10, 0])) == 100.0


def test_seasonal_forecast_handles_zero_prior_year_sales():
    result = forecast._seasonal(np.array([0.0] * 24), 3)
    assert np.isfinite(result).all()
    assert (result == 0).all()
