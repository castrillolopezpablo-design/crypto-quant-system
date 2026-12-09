"""Estrés: 20.000 escenarios aleatorios; los invariantes del motor de riesgo se cumplen."""

import numpy as np

from cqs.risk import (
    AccountState,
    HaltReason,
    MarketState,
    OrderIntent,
    Position,
    RiskEngine,
    RiskLimits,
)


def test_risk_invariants_hold_under_random_inputs():
    L = RiskLimits()
    eng = RiskEngine(L)
    rng = np.random.default_rng(42)
    approved = 0
    for i in range(20_000):
        equity = float(rng.uniform(50, 1000))
        peak = equity * float(rng.uniform(1.0, 1.10))
        n_pos = int(rng.integers(0, 3))
        positions = [
            Position(f"X{j}/EUR", "trend", float(rng.uniform(0, 0.002)), 50_000.0, 48_000.0)
            for j in range(n_pos)
        ]
        acct = AccountState(
            equity=equity,
            cash=float(rng.uniform(0, equity)),
            peak_equity=peak,
            day_start_equity=equity * float(rng.uniform(0.98, 1.02)),
            positions=positions,
            consecutive_api_errors=int(rng.integers(0, 7)),
        )
        price = float(rng.uniform(100, 100_000))
        spread = price * float(rng.uniform(0, 0.003))
        mkt = MarketState(
            symbol="BTC/EUR",
            bid=price - spread / 2,
            ask=price + spread / 2,
            atr_pct=float(rng.uniform(0.1, 12)),
            bar_quote_volume=float(rng.uniform(0, 1e6)),
            data_lag_bars=int(rng.integers(0, 3)),
        )
        strat = str(rng.choice(["trend", "breakout", "mean_reversion"]))
        intent = OrderIntent(
            signal_id=f"s{i}",
            strategy=strat,
            symbol="BTC/EUR",
            entry_price=price,
            stop_price=price * float(rng.uniform(0.85, 1.02)),
            expected_gross_R=float(rng.uniform(-0.5, 2.0)),
        )
        d = eng.evaluate(intent, acct, mkt)
        if not d.approved:
            assert d.reasons
            continue
        approved += 1
        assert not acct.halts
        assert len(positions) < L.max_open_positions
        assert intent.stop_price < intent.entry_price
        assert d.risk_eur <= equity * L.risk_per_trade_pct[strat] / 100 + 1e-6
        assert d.notional <= acct.cash + 1e-6  # sin apalancamiento
        assert d.notional + acct.exposure() <= equity * L.max_total_exposure_pct / 100 + 1e-6
        assert d.notional >= mkt.min_order_quote
        assert mkt.data_lag_bars <= L.max_data_lag_bars
        assert d.net_expectancy_R >= L.min_net_expectancy_R
        assert HaltReason.MAX_DRAWDOWN not in acct.halts
    assert approved > 100  # el test ejercita también el camino aprobado
