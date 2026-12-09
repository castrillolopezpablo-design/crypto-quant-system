# Informe de validación (Fase 5)

Costes Bitvavo: 0,25 % taker por lado, spread 0,05 %, slippage 0,05 % por lado, latencia de una vela de 4h. Capital 500 €. Criterios para paper: {'min_trades': 30, 'min_pf': 1.2, 'min_sharpe': 0.7, 'max_mc_dd_p95': 15.0}.

| Exchange | Par | Estrategia | Ops | Neto € | PF | E[R] | Sharpe | DD % | Ops OOS | Neto OOS € | PF OOS | E[R] OOS | DD MC p95 % | Azar pct | Sens. + % | Neto con Kraken € | Pasa |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bitvavo | BTC/EUR | trend | 55 | 13.6 | 1.25 | 0.11 | 0.25 | 4.7 | 34 | -18.1 | 0.58 | -0.23 | 8.9 | 91 | 94 | -4.2 | no |
| bitvavo | BTC/EUR | mean_reversion | 5 | 0.9 | 1.33 | 0.18 | 0.13 | 0.7 | 13 | -4.1 | 0.51 | -0.30 | 2.5 | 83 | 89 | -2.0 | no |
| bitvavo | BTC/EUR | breakout | 53 | 12.1 | 1.33 | 0.16 | 0.30 | 2.5 | 35 | -1.4 | 0.95 | -0.02 | 5.1 | 87 | 100 | -24.0 | no |
| bitvavo | ETH/EUR | trend | 49 | -3.4 | 0.92 | -0.02 | -0.05 | 3.1 | 47 | -11.5 | 0.74 | -0.10 | 8.4 | 35 | 17 | -23.5 | no |
| bitvavo | ETH/EUR | mean_reversion | 4 | 2.2 | 2.36 | 0.55 | 0.25 | 0.3 | 6 | 0.8 | 1.36 | 0.13 | 1.0 | 77 | 83 | -0.6 | no |
| bitvavo | ETH/EUR | breakout | 42 | -13.4 | 0.53 | -0.20 | -0.53 | 2.8 | 34 | -11.4 | 0.48 | -0.21 | 4.8 | 24 | 0 | -25.1 | no |
| binance | BTC/EUR | trend | 75 | 30.5 | 1.42 | 0.18 | 0.41 | 3.5 | 39 | 4.8 | 1.11 | 0.05 | 7.8 | 79 | 100 | -5.2 | no |
| binance | BTC/EUR | mean_reversion | 7 | -1.0 | 0.83 | -0.13 | -0.10 | 0.7 | 25 | -1.7 | 0.89 | -0.07 | 3.3 | 67 | 11 | -4.4 | no |
| binance | BTC/EUR | breakout | 62 | 36.8 | 1.92 | 0.39 | 0.65 | 2.3 | 33 | 23.8 | 2.08 | 0.51 | 4.4 | 93 | 100 | 0.7 | no |
| binance | ETH/EUR | trend | 65 | 7.4 | 1.13 | 0.05 | 0.12 | 3.8 | 34 | 2.2 | 1.06 | 0.03 | 6.0 | 61 | 100 | -15.7 | no |
| binance | ETH/EUR | mean_reversion | 3 | -2.9 | 0.00 | -0.89 | -0.56 | 0.7 | 9 | 2.0 | 1.47 | 0.22 | 1.4 | 19 | 0 | -3.7 | no |
| binance | ETH/EUR | breakout | 49 | -15.0 | 0.54 | -0.19 | -0.54 | 3.2 | 30 | -9.7 | 0.53 | -0.20 | 4.7 | 31 | 4 | -24.5 | no |
