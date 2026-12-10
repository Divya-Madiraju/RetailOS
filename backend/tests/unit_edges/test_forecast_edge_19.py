"""Demand forecasting edge-case test #19."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_19() -> None:
    res = run_demand_forecast([], horizon_days=19)
    assert res.horizon_days == 19
    assert len(res.forecast_points) == 19
