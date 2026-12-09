"""El experimento DOGE (solo paper) nunca puede ser más laxo que la cartera principal."""

from pathlib import Path

from cqs.paper import cli
from cqs.risk import RiskLimits

CFG = Path(__file__).resolve().parents[3] / "config"


def test_doge_limits_not_looser_than_main():
    main = RiskLimits.from_yaml(CFG / "risk_limits.yaml").model_dump()
    doge = RiskLimits.from_yaml(CFG / "risk_limits_doge.yaml").model_dump()
    assert doge["leverage"] == 1
    assert doge["trend_filter_allocation_pct"] <= main["trend_filter_allocation_pct"] / 2
    for k in (
        "max_daily_loss_pct",
        "max_drawdown_pct",
        "max_open_positions",
        "max_total_exposure_pct",
        "max_exposure_per_asset_pct",
        "max_spread_pct",
        "max_data_lag_bars",
    ):
        assert doge[k] <= main[k], k
    assert doge["min_net_expectancy_R"] >= main["min_net_expectancy_R"]
    for k, v in doge["risk_per_trade_pct"].items():
        assert v <= main["risk_per_trade_pct"][k], k


def test_cli_step_uses_requested_symbols(tmp_path, monkeypatch):
    seen = {}

    def fake_fetch(exchange, now, symbols=cli.SYMBOLS):
        seen["symbols"] = symbols
        return {}, {}

    class FakeTrader:
        def __init__(self, *a, **k):
            pass

        def step(self, now, dailies, quotes):
            class R:
                pass

            return R()

    monkeypatch.setattr(cli, "fetch_market", fake_fetch)
    monkeypatch.setattr(cli, "PaperTrader", FakeTrader)
    db = f"sqlite:///{tmp_path}/doge.db"
    cli.main(
        [
            "--db",
            db,
            "--limits",
            str(CFG / "risk_limits_doge.yaml"),
            "step",
            "--symbols",
            "DOGE/EUR",
        ]
    )
    assert seen["symbols"] == ("DOGE/EUR",)
