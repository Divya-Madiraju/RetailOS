"""Demand forecasting edge-case test #13."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_13() -> None:
    res = run_demand_forecast([], horizon_days=13)
    assert res.horizon_days == 13
    assert len(res.forecast_points) == 13
