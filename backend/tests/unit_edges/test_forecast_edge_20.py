"""Demand forecasting edge-case test #20."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_20() -> None:
    res = run_demand_forecast([], horizon_days=20)
    assert res.horizon_days == 20
    assert len(res.forecast_points) == 20
