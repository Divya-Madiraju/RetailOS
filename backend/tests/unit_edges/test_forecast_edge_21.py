"""Demand forecasting edge-case test #21."""

from app.ml.forecasting import run_demand_forecast

def test_empty_series_horizon_21() -> None:
    res = run_demand_forecast([], horizon_days=21)
    assert res.horizon_days == 21
    assert len(res.forecast_points) == 21
