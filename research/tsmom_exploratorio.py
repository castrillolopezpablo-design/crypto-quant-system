import numpy as np, pandas as pd
from cqs.core.timeframes import Timeframe
from cqs.data.store import ParquetStore
st=ParquetStore("/home/user/datastore")
cost=0.0035  # por lado: 0.25 fee + 0.025 half spread + 0.05 slip + redondeo
for ex,sym in [("bitvavo","BTC/EUR"),("bitvavo","ETH/EUR"),("binance","BTC/EUR"),("binance","ETH/EUR")]:
    d=st.load(ex,sym,Timeframe.D1)["close"]
    r=d.pct_change().fillna(0)
    for n in (50,100,200):
        sig=(d>d.rolling(n).mean()).astype(float).shift(1).fillna(0)   # decide al cierre, opera al día siguiente
        w=0.4*sig
        turn=w.diff().abs().fillna(0)
        pr=w*r - turn*cost
        start=d.index[250]
        pr=pr[pr.index>=start]; bh=0.4*r[r.index>=start]
        eq=(1+pr).cumprod(); eqb=(1+bh).cumprod()
        yrs=(pr.index[-1]-pr.index[0]).days/365.25
        f=lambda e,p:((e.iloc[-1]**(1/yrs)-1)*100, p.mean()/p.std()*np.sqrt(365), (1-e/e.cummax()).max()*100)
        a=f(eq,pr); b=f(eqb,bh)
        # mitad 1 / mitad 2
        h=len(pr)//2; s1=pr.iloc[:h]; s2=pr.iloc[h:]
        print(f"{ex} {sym} SMA{n}: CAGR {a[0]:5.1f}% Sharpe {a[1]:.2f} DD {a[2]:4.1f}% trades/año {turn.sum()/2/yrs:4.1f} | B&H40% CAGR {b[0]:5.1f}% Sharpe {b[1]:.2f} DD {b[2]:4.1f}% | Sharpe 1ª/2ª mitad {s1.mean()/s1.std()*np.sqrt(365):.2f}/{s2.mean()/s2.std()*np.sqrt(365):.2f}")
