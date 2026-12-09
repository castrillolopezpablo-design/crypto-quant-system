"""Límites de riesgo: inmutables en ejecución y solo editables por un humano en disco."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator


class RiskLimits(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_per_trade_pct: dict[str, float] = Field(
        default_factory=lambda: {"trend": 0.50, "breakout": 0.35, "mean_reversion": 0.25}
    )
    max_daily_loss_pct: float = 1.0
    max_drawdown_pct: float = 5.0
    max_open_positions: int = 2
    max_total_exposure_pct: float = 60.0
    max_exposure_per_asset_pct: float = 40.0
    leverage: int = 1
    min_net_expectancy_R: float = 0.10
    max_spread_pct: float = 0.15
    max_data_lag_bars: int = 1
    max_atr_pct: float = 8.0  # control de volatilidad: ATR/precio por encima de esto no se entra
    max_participation_pct: float = 1.0  # tamaño <= 1 % del volumen negociado en la vela
    correlation_threshold: float = 0.7
    correlated_size_factor: float = 0.5
    max_consecutive_api_errors: int = 5
    trend_filter_allocation_pct: float = 10.0

    @field_validator("leverage")
    @classmethod
    def _no_leverage(cls, v: int) -> int:
        if v != 1:
            raise ValueError("el apalancamiento está prohibido: leverage debe ser 1")
        return v

    @field_validator("risk_per_trade_pct")
    @classmethod
    def _risk_range(cls, v: dict[str, float]) -> dict[str, float]:
        for k, r in v.items():
            if not 0 < r <= 0.5:
                raise ValueError(f"riesgo por operación de {k} fuera de (0, 0.5] %: {r}")
        return v

    @field_validator("trend_filter_allocation_pct")
    @classmethod
    def _allocation(cls, v: float) -> float:
        if not 0 < v <= 100:
            raise ValueError("la asignación debe estar en (0, 100] %: sin apalancamiento")
        return v

    @field_validator("max_drawdown_pct", "max_daily_loss_pct", "max_total_exposure_pct")
    @classmethod
    def _positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("debe ser positivo")
        return v

    @classmethod
    def from_yaml(cls, path: str | Path) -> RiskLimits:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls(**data)
