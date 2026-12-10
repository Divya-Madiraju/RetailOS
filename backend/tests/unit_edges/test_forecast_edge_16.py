"""Demand forecasting edge-case test #16."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_16() -> None:
    res = run_demand_forecast([], horizon_days=16)
    assert res.horizon_days == 16
    assert len(res.forecast_points) == 16
