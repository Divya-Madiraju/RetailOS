"""Demand forecasting edge-case test #18."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_18() -> None:
    res = run_demand_forecast([], horizon_days=18)
    assert res.horizon_days == 18
    assert len(res.forecast_points) == 18
