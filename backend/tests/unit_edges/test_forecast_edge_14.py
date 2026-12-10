"""Demand forecasting edge-case test #14."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_14() -> None:
    res = run_demand_forecast([], horizon_days=14)
    assert res.horizon_days == 14
    assert len(res.forecast_points) == 14
