# Crypto Quant System

Sistema de trading algorítmico **spot** para BTC/EUR y ETH/EUR con capital pequeño (< 500 €),
gestión de riesgo independiente y validación estadística antes de operar con dinero real.

> Arranca siempre en **PAPER**. LIVE exige autorización humana explícita y una clave API
> sin permiso de retirada. Sin apalancamiento, futuros, martingala ni promediado de pérdidas.

Análisis y arquitectura (Fase 1): ver el documento del proyecto.

## Estado por fases

| Fase | Estado |
| --- | --- |
| 1. Investigación y arquitectura | Hecha |
| 2. Datos: descarga, validación, almacenamiento | En curso |
| 3–10 | Pendientes |

## Estructura

```
engine/   Motor Python (paquete cqs): datos, indicadores, estrategias, riesgo, backtest, ejecución
config/   default.yaml y risk_limits.yaml (este último solo lo edita un humano)
.github/  CI (lint, tipos, tests) y workflow de descarga de datos históricos
```

## Desarrollo

```bash
cd engine
pip install -e ".[dev]"
ruff check . && mypy cqs && pytest -q
```

## Datos

```bash
cd engine
python -m cqs.data.cli --root ../data download --source ccxt:bitvavo --symbol BTC/EUR --tf 15m --since 2019-01-01 --limit 1440
python -m cqs.data.cli --root ../data build  --exchange bitvavo --symbol BTC/EUR
python -m cqs.data.cli --root ../data report --exchange bitvavo --symbol BTC/EUR --cost 0.60
```

Reglas de datos: solo velas cerradas; 1h/4h/1d se construyen desde 15m únicamente con
intervalos completos (sin look-ahead); duplicados, velas incoherentes o desalineadas invalidan
la serie; datos con más de una vela de retraso bloquean la operativa.

El workflow `Datos históricos` (GitHub Actions) descarga y valida los datos y los publica en la
rama `data`.
