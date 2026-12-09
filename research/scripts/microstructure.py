"""Microestructura de mercados en Bitvavo: spread, profundidad y deslizamiento para órdenes pequeñas.

Uso: python research/scripts/microstructure.py OUT.json SYM1 SYM2 ...
Solo lectura pública (sin claves).
"""

import json
import sys
import time

import ccxt


def slippage_pct(levels: list[list[float]], eur: float, mid: float) -> float | None:
    left, qty = eur, 0.0
    for price, amount in levels:
        take = min(left, price * amount)
        qty += take / price
        left -= take
        if left <= 1e-9:
            break
    if left > 1e-9 or qty == 0:
        return None
    avg = eur / qty
    return abs(avg / mid - 1) * 100


def main() -> None:
    out, symbols = sys.argv[1], sys.argv[2:]
    ex = ccxt.bitvavo({"enableRateLimit": True})
    markets = ex.load_markets()
    res = {}
    for s in symbols:
        if s not in markets:
            res[s] = {"listed": False}
            continue
        try:
            ob = ex.fetch_order_book(s, limit=100)
            t = ex.fetch_ticker(s)
            bid, ask = ob["bids"][0][0], ob["asks"][0][0]
            mid = (bid + ask) / 2
            res[s] = {
                "listed": True,
                "spread_pct": (ask - bid) / mid * 100,
                "quote_volume_24h_eur": t.get("quoteVolume"),
                "slip_buy_50eur_pct": slippage_pct(ob["asks"], 50, mid),
                "slip_buy_500eur_pct": slippage_pct(ob["asks"], 500, mid),
                "slip_sell_500eur_pct": slippage_pct(ob["bids"], 500, mid),
            }
        except Exception as e:  # noqa: BLE001
            res[s] = {"listed": True, "error": str(e)}
        time.sleep(0.3)
    json.dump(res, open(out, "w"), indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
