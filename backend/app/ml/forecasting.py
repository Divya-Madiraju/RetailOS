"""Intelligent demand & sales forecasting with Gradient Boosting, seasonality, and backtesting."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge


@dataclass
class ForecastResult:
    model_name: str
    horizon_days: int
    mae: float
    rmse: float
    mape_pct: float
    history_points: list[dict]
    forecast_points: list[dict]


def _festival_multiplier(d: date) -> float:
    """Retail seasonal/festival uplift indicator for key shopping calendar dates."""
    if d.month == 12 and 15 <= d.day <= 26:
        return 1.35
    if d.month == 11 and 22 <= d.day <= 30:
        return 1.40
    if d.month == 1 and d.day <= 5:
        return 1.15
    return 1.0


def _build_features(dates: list[date], values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Construct lag, rolling-mean, trend, day-of-week, and festival features."""
    rows: list[list[float]] = []
    targets: list[float] = []
    for idx in range(7, len(values)):
        d = dates[idx]
        lag1 = float(values[idx - 1])
        lag7 = float(values[idx - 7])
        roll7 = float(np.mean(values[idx - 7 : idx]))
        dow_sin = float(np.sin(2 * np.pi * d.weekday() / 7.0))
        dow_cos = float(np.cos(2 * np.pi * d.weekday() / 7.0))
        is_weekend = 1.0 if d.weekday() >= 5 else 0.0
        fest = _festival_multiplier(d)
        rows.append([float(idx), lag1, lag7, roll7, dow_sin, dow_cos, is_weekend, fest])
        targets.append(float(values[idx]))
    return np.array(rows, dtype=float), np.array(targets, dtype=float)


def run_demand_forecast(
    daily_series: list[tuple[date, float]],
    horizon_days: int = 14,
) -> ForecastResult:
    """Forecast daily demand/sales with lag+seasonality ML regression and holdout evaluation."""
    if not daily_series:
        today = date.today()
        return ForecastResult(
            model_name="cold_start_baseline",
            horizon_days=horizon_days,
            mae=0.0,
            rmse=0.0,
            mape_pct=0.0,
            history_points=[],
            forecast_points=[
                {
                    "date": (today + timedelta(days=i + 1)).isoformat(),
                    "predicted": 0.0,
                    "lower_bound": 0.0,
                    "upper_bound": 0.0,
                }
                for i in range(horizon_days)
            ],
        )

    df = pd.DataFrame(daily_series, columns=["date", "value"]).sort_values("date")
    full_idx = pd.date_range(start=df["date"].min(), end=df["date"].max(), freq="D")
    df = df.set_index(pd.to_datetime(df["date"]))[["value"]].reindex(full_idx, fill_value=0.0)
    dates = [ts.date() for ts in df.index]
    values = df["value"].to_numpy(dtype=float)

    history_points = [
        {"date": d.isoformat(), "actual": round(float(v), 2)}
        for d, v in zip(dates, values, strict=True)
    ]

    if len(values) < 14:
        # Short-history seasonal moving average fallback
        avg_val = float(np.mean(values)) if len(values) > 0 else 0.0
        std_val = float(np.std(values)) if len(values) > 1 else avg_val * 0.15
        last_date = dates[-1]
        preds = []
        for step in range(1, horizon_days + 1):
            d = last_date + timedelta(days=step)
            pred = max(0.0, avg_val * _festival_multiplier(d))
            preds.append(
                {
                    "date": d.isoformat(),
                    "predicted": round(pred, 2),
                    "lower_bound": round(max(0.0, pred - 1.28 * std_val), 2),
                    "upper_bound": round(pred + 1.28 * std_val, 2),
                }
            )
        return ForecastResult(
            model_name="seasonal_moving_average",
            horizon_days=horizon_days,
            mae=round(std_val * 0.8, 4),
            rmse=round(std_val, 4),
            mape_pct=round((std_val / avg_val * 100.0) if avg_val > 0 else 0.0, 2),
            history_points=history_points,
            forecast_points=preds,
        )

    X, y = _build_features(dates, values)
    split = max(3, int(len(X) * 0.8))
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y[:split], y[split:]

    if len(X_train) >= 15:
        model = GradientBoostingRegressor(
            n_estimators=80, max_depth=3, learning_rate=0.08, random_state=42
        )
        model_name = "gradient_boosting_regressor"
    else:
        model = Ridge(alpha=1.0)
        model_name = "ridge_seasonal_regression"

    model.fit(X_train, y_train)
    eval_preds = np.maximum(0.0, model.predict(X_test)) if len(X_test) > 0 else y_train
    eval_true = y_test if len(X_test) > 0 else y_train

    errors = eval_true - eval_preds
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(errors**2)))
    non_zero = eval_true > 0
    mape = (
        float(np.mean(np.abs(errors[non_zero]) / eval_true[non_zero]) * 100.0)
        if np.any(non_zero)
        else 0.0
    )

    # Refit on full history before rolling out multi-step forecast
    model.fit(X, y)
    rolling_vals = list(values)
    last_date = dates[-1]
    forecast_points: list[dict] = []

    for step in range(1, horizon_days + 1):
        d = last_date + timedelta(days=step)
        idx = len(rolling_vals)
        lag1 = rolling_vals[-1]
        lag7 = rolling_vals[-7]
        roll7 = float(np.mean(rolling_vals[-7:]))
        feat = np.array(
            [
                [
                    float(idx),
                    lag1,
                    lag7,
                    roll7,
                    float(np.sin(2 * np.pi * d.weekday() / 7.0)),
                    float(np.cos(2 * np.pi * d.weekday() / 7.0)),
                    1.0 if d.weekday() >= 5 else 0.0,
                    _festival_multiplier(d),
                ]
            ],
            dtype=float,
        )
        pred = max(0.0, float(model.predict(feat)[0]))
        rolling_vals.append(pred)
        forecast_points.append(
            {
                "date": d.isoformat(),
                "predicted": round(pred, 2),
                "lower_bound": round(max(0.0, pred - 1.28 * rmse), 2),
                "upper_bound": round(pred + 1.28 * rmse, 2),
            }
        )

    return ForecastResult(
        model_name=model_name,
        horizon_days=horizon_days,
        mae=round(mae, 4),
        rmse=round(rmse, 4),
        mape_pct=round(mape, 2),
        history_points=history_points,
        forecast_points=forecast_points,
    )
