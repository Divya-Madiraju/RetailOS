"""Demand forecasting edge-case test #15."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_15() -> None:
    res = run_demand_forecast([], horizon_days=15)
    assert res.horizon_days == 15
    assert len(res.forecast_points) == 15
