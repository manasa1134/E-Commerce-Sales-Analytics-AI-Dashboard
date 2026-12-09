"""Monthly sales forecasting with a simple back-test. Numpy/pandas only (no heavy ML deps)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analytics import inr


def monthly_series(df: pd.DataFrame, value: str = "Sales_Amount") -> pd.Series:
    s = df.groupby(df["Order_Date"].dt.to_period("M"))[value].sum().sort_index()
    full = pd.period_range(s.index.min(), s.index.max(), freq="M")
    return s.reindex(full, fill_value=0.0)


def _linear(train: np.ndarray, steps: int) -> np.ndarray:
    x = np.arange(len(train))
    slope, intercept = np.polyfit(x, train, 1)
    return intercept + slope * np.arange(len(train), len(train) + steps)


def _avg(train: np.ndarray, steps: int) -> np.ndarray:
    return np.repeat(train[-6:].mean(), steps)


def _seasonal(train: np.ndarray, steps: int) -> np.ndarray:
    """Same calendar month last year, scaled by YoY growth when 24+ months exist."""
    if len(train) < 12:
        return _avg(train, steps)
    if len(train) >= 24:
        prior_year = train[-24:-12].sum()
        growth = train[-12:].sum() / prior_year if prior_year > 0 else 1.0
    else:
        growth = 1.0
    n = len(train)
    return np.array([
        train[n + i - 12] * growth if n + i - 12 < n else train[n - 12 + (i % 12)] * growth
        for i in range(steps)
    ])


MODELS = {"Recent average": _avg, "Linear trend": _linear, "Seasonal (same month last year)": _seasonal}


def mape(actual: np.ndarray, pred: np.ndarray) -> float:
    """MAPE over non-zero actuals; if all actuals are zero, return a safe sentinel."""
    actual = np.asarray(actual, dtype=float)
    pred = np.asarray(pred, dtype=float)
    valid = actual != 0
    if valid.any():
        return float(np.mean(np.abs((actual[valid] - pred[valid]) / actual[valid])) * 100)
    return 0.0 if np.all(pred == 0) else 100.0


def backtest(series: pd.Series, holdout: int = 6) -> pd.DataFrame:
    """Train on everything but the last holdout months and score each model."""
    y = series.to_numpy(dtype=float)
    if len(y) < holdout + 12:
        raise ValueError(f"Need at least {holdout + 12} months of data to back-test.")
    train, test = y[:-holdout], y[-holdout:]
    rows = [{"Model": n, "MAPE": mape(test, fn(train, holdout))} for n, fn in MODELS.items()]
    return pd.DataFrame(rows).sort_values("MAPE").reset_index(drop=True)


def forecast(series: pd.Series, horizon: int = 6, model: str | None = None) -> dict:
    """Forecast ahead using the back-test winner and a residual-based range."""
    scores = backtest(series)
    chosen = model or scores.iloc[0]["Model"]
    y = series.to_numpy(dtype=float)
    fn = MODELS[chosen]
    pred = fn(y, horizon)
    holdout = 6
    resid = y[-holdout:] - fn(y[:-holdout], holdout)
    sigma = float(np.std(resid, ddof=1)) if len(resid) > 1 else 0.0
    months = pd.period_range(series.index[-1] + 1, periods=horizon, freq="M")
    fc = pd.DataFrame({
        "Month": months.to_timestamp(),
        "Forecast": np.maximum(pred, 0),
        "Lower": np.maximum(pred - 1.96 * sigma, 0),
        "Upper": np.maximum(pred + 1.96 * sigma, 0),
    })
    return {"model": chosen, "scores": scores, "forecast": fc, "history": series, "sigma": sigma}


def insights(result: dict) -> list[str]:
    fc, hist = result["forecast"], result["history"]
    best = result["scores"].iloc[0]
    last6 = hist.iloc[-6:].mean()
    nxt = fc["Forecast"].mean()
    if last6:
        change_text = f"{(nxt / last6 - 1) * 100:+.1f}% vs the last 6 months' average"
    else:
        change_text = "compared with zero sales in the last 6 months (percentage change is undefined)"
    lines = [
        f"Best back-test model: **{best['Model']}** (average error {best['MAPE']:.1f}% on the last 6 known months).",
        f"Next {len(fc)} months are forecast at ~{inr(nxt)} per month, {change_text}.",
    ]
    cv = hist.std() / hist.mean() * 100 if hist.mean() else 0.0
    if cv < 10:
        lines.append(f"Monthly sales vary only {cv:.1f}% around their mean, so the forecast is close to flat. Treat it as a baseline, not a promise.")
    else:
        lines.append(f"Monthly sales vary {cv:.1f}% around their mean, so expect wider swings than the range suggests.")
    return lines
