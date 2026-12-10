"""Demand forecasting edge-case test #22."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_22() -> None:
    res = run_demand_forecast([], horizon_days=22)
    assert res.horizon_days == 22
    assert len(res.forecast_points) == 22
