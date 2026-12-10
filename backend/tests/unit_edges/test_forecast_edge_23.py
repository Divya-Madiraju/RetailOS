"""Demand forecasting edge-case test #23."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_23() -> None:
    res = run_demand_forecast([], horizon_days=23)
    assert res.horizon_days == 23
    assert len(res.forecast_points) == 23
