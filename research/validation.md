# Informe de validación (Fase 5)

Costes Bitvavo: 0,25 % taker por lado, spread 0,05 %, slippage 0,05 % por lado, latencia de una vela de 4h. Capital 500 €. Criterios para paper: {'min_trades': 30, 'min_pf': 1.2, 'min_sharpe': 0.7, 'max_mc_dd_p95': 15.0}.

| Exchange | Par | Estrategia | Ops | Neto € | PF | E[R] | Sharpe | DD % | Ops OOS | Neto OOS € | PF OOS | E[R] OOS | DD MC p95 % | Azar pct | Sens. + % | Neto con Kraken € | Pasa |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bitvavo | BTC/EUR | trend | 55 | 12.6 | 1.23 | 0.10 | 0.23 | 4.7 | 32 | -12.1 | 0.68 | -0.16 | 7.9 | 90 | 89 | -7.1 | no |
| bitvavo | BTC/EUR | mean_reversion | 4 | -0.6 | 0.79 | -0.11 | -0.09 | 0.7 | 9 | -2.7 | 0.51 | -0.29 | 1.9 | 55 | 6 | -2.8 | no |
| bitvavo | BTC/EUR | breakout | 53 | 14.4 | 1.41 | 0.19 | 0.35 | 2.5 | 24 | 10.7 | 1.95 | 0.29 | 2.3 | 89 | 100 | -12.9 | no |
| bitvavo | ETH/EUR | trend | 65 | 2.4 | 1.04 | 0.02 | 0.04 | 3.2 | 50 | -10.2 | 0.78 | -0.08 | 8.8 | 41 | 78 | -16.3 | no |
| bitvavo | ETH/EUR | mean_reversion | 6 | -1.4 | 0.67 | -0.19 | -0.14 | 0.9 | 9 | -2.9 | 0.57 | -0.28 | 2.0 | 39 | 22 | -3.8 | no |
| bitvavo | ETH/EUR | breakout | 51 | -13.0 | 0.61 | -0.16 | -0.41 | 3.7 | 32 | -6.8 | 0.63 | -0.13 | 3.9 | 29 | 12 | -22.0 | no |
| binance | BTC/EUR | trend | 78 | 28.7 | 1.39 | 0.16 | 0.39 | 3.8 | 39 | 7.4 | 1.18 | 0.08 | 7.2 | 78 | 100 | -3.8 | no |
| binance | BTC/EUR | mean_reversion | 7 | -1.0 | 0.83 | -0.13 | -0.10 | 0.7 | 25 | -1.7 | 0.89 | -0.07 | 3.3 | 68 | 11 | -4.4 | no |
| binance | BTC/EUR | breakout | 64 | 30.1 | 1.74 | 0.32 | 0.55 | 2.3 | 36 | 21.6 | 1.81 | 0.43 | 5.2 | 84 | 100 | -5.3 | no |
| binance | ETH/EUR | trend | 64 | 17.5 | 1.32 | 0.12 | 0.26 | 3.3 | 34 | 5.0 | 1.14 | 0.07 | 5.9 | 69 | 100 | -9.4 | no |
| binance | ETH/EUR | mean_reversion | 3 | -2.9 | 0.00 | -0.89 | -0.56 | 0.7 | 9 | 2.0 | 1.47 | 0.22 | 1.4 | 20 | 0 | -3.7 | no |
| binance | ETH/EUR | breakout | 50 | -15.6 | 0.54 | -0.20 | -0.56 | 3.4 | 31 | -11.4 | 0.48 | -0.23 | 5.1 | 27 | 4 | -25.3 | no |
