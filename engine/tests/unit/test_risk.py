import pytest
from pydantic import ValidationError

from cqs.risk import (
    AccountState,
    HaltReason,
    MarketState,
    OrderIntent,
    Position,
    RiskEngine,
    RiskLimits,
)

ENGINE = RiskEngine(RiskLimits())


def acct(**kw) -> AccountState:
    base = dict(equity=500.0, cash=500.0, peak_equity=500.0, day_start_equity=500.0)
    base.update(kw)
    return AccountState(**base)


def mkt(**kw) -> MarketState:
    base = dict(
        symbol="BTC/EUR",
        bid=59_990.0,
        ask=60_010.0,
        atr_pct=1.0,
        bar_quote_volume=5_000_000.0,
        data_lag_bars=0,
    )
    base.update(kw)
    return MarketState(**base)


def intent(**kw) -> OrderIntent:
    base = dict(
        signal_id="trend:BTC/EUR:2026-01-01T00",
        strategy="trend",
        symbol="BTC/EUR",
        entry_price=60_000.0,
        stop_price=57_000.0,
        expected_gross_R=0.5,
    )
    base.update(kw)
    return OrderIntent(**base)


def test_sizing_respects_risk_per_trade():
    d = ENGINE.evaluate(intent(), acct(), mkt())
    assert d.approved, d.reasons
    assert d.risk_eur == pytest.approx(2.5, rel=0.01)  # 0,5 % de 500 €
    assert d.risk_eur <= 2.5 + 1e-9
    assert d.notional < 500 * 0.40 + 1e-6


def test_exposure_cap_applies_with_tight_stop():
    d = ENGINE.evaluate(intent(stop_price=59_700.0, expected_gross_R=2.0), acct(), mkt())
    assert d.approved
    assert d.notional <= 500 * 0.40 + 1e-6
    assert any("exposición" in a for a in d.adjustments)


def test_rejects_when_fees_kill_expectancy():
    # stop al 0,5 %: el coste (~0,7 %) es > 1 R
    d = ENGINE.evaluate(intent(stop_price=59_700.0, expected_gross_R=0.6), acct(), mkt())
    assert not d.approved
    assert "comisiones" in d.reasons[0]


def test_rejects_duplicate_signal_and_averaging_down():
    a = acct()
    ENGINE.register_fill(a, intent())
    assert "duplicada" in ENGINE.evaluate(intent(), a, mkt()).reasons[0]
    a2 = acct(positions=[Position("BTC/EUR", "trend", 0.001, 60_000, 57_000)])
    d = ENGINE.evaluate(intent(signal_id="otra"), a2, mkt())
    assert not d.approved and any("no se promedia" in r for r in d.reasons)


def test_max_positions():
    a = acct(
        positions=[
            Position("ETH/EUR", "trend", 0.01, 3000, 2900),
            Position("SOL/EUR", "breakout", 1, 100, 95),
        ]
    )
    assert not ENGINE.evaluate(intent(), a, mkt()).approved


def test_stale_data_wide_spread_and_extreme_vol_rejected():
    assert not ENGINE.evaluate(intent(), acct(), mkt(data_lag_bars=2)).approved
    assert not ENGINE.evaluate(intent(), acct(), mkt(bid=59_800, ask=60_200)).approved
    assert not ENGINE.evaluate(intent(), acct(), mkt(atr_pct=12)).approved
    assert not ENGINE.evaluate(intent(), acct(), mkt(bid=0, ask=0)).approved


def test_invalid_stop_rejected():
    assert not ENGINE.evaluate(intent(stop_price=61_000), acct(), mkt()).approved


def test_daily_loss_halts_until_next_day():
    a = acct(equity=494.0)  # -1,2 % hoy
    d = ENGINE.evaluate(intent(), a, mkt())
    assert not d.approved and HaltReason.DAILY_LOSS in a.halts
    ENGINE.new_day(a)
    assert ENGINE.evaluate(intent(), a, mkt()).approved


def test_drawdown_halt_requires_human():
    a = acct(equity=470.0, peak_equity=500.0, day_start_equity=470.0)  # -6 %
    assert not ENGINE.evaluate(intent(), a, mkt()).approved
    assert HaltReason.MAX_DRAWDOWN in a.halts
    ENGINE.new_day(a)
    assert HaltReason.MAX_DRAWDOWN in a.halts  # no se levanta solo
    with pytest.raises(PermissionError):
        RiskEngine.human_resume(a, HaltReason.MAX_DRAWDOWN, confirmed_by=" ")
    RiskEngine.human_resume(a, HaltReason.MAX_DRAWDOWN, confirmed_by="Pablo")
    assert ENGINE.evaluate(intent(), a, mkt()).approved


def test_api_error_circuit_breaker_and_kill_switch():
    a = acct(consecutive_api_errors=5)
    assert not ENGINE.evaluate(intent(), a, mkt()).approved
    b = acct()
    b.halts.add(HaltReason.KILL_SWITCH)
    assert "kill_switch" in ENGINE.evaluate(intent(), b, mkt()).reasons[0]


def test_correlation_halves_risk():
    a = acct(
        positions=[Position("ETH/EUR", "trend", 0.02, 3000, 2850)],
        correlations={frozenset({"BTC/EUR", "ETH/EUR"}): 0.85},
    )
    a.cash = 440
    d = ENGINE.evaluate(intent(), a, mkt())
    assert d.approved
    assert d.risk_eur == pytest.approx(1.25, rel=0.02)


def test_liquidity_and_min_order():
    d = ENGINE.evaluate(intent(), acct(), mkt(bar_quote_volume=300))
    assert not d.approved and "mínimo" in d.reasons[0]


def test_no_leverage_cash_cap():
    d = ENGINE.evaluate(intent(stop_price=59_000, expected_gross_R=1), acct(cash=20), mkt())
    assert d.approved and d.notional <= 20


def test_limits_reject_leverage_and_excess_risk(tmp_path):
    with pytest.raises(ValidationError):
        RiskLimits(leverage=2)
    with pytest.raises(ValidationError):
        RiskLimits(risk_per_trade_pct={"trend": 2.0})
    p = tmp_path / "r.yaml"
    p.write_text("max_drawdown_pct: 5\nleverage: 1\n")
    assert RiskLimits.from_yaml(p).max_drawdown_pct == 5
    with pytest.raises(ValidationError):
        RiskLimits(max_daily_loss_pct=1).model_copy(update={}).__setattr__("max_daily_loss_pct", 9)


def test_repo_risk_config_is_valid():
    from pathlib import Path

    cfg = Path(__file__).resolve().parents[3] / "config" / "risk_limits.yaml"
    lim = RiskLimits.from_yaml(cfg)
    assert lim.leverage == 1 and lim.max_open_positions == 2
