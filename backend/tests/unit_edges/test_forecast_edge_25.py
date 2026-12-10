"""Demand forecasting edge-case test #25."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_25() -> None:
    res = run_demand_forecast([], horizon_days=25)
    assert res.horizon_days == 25
    assert len(res.forecast_points) == 25
