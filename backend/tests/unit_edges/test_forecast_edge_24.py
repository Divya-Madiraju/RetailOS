"""Demand forecasting edge-case test #24."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_24() -> None:
    res = run_demand_forecast([], horizon_days=24)
    assert res.horizon_days == 24
    assert len(res.forecast_points) == 24
