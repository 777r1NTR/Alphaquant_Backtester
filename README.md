# AlphaQuant — Systematic Backtesting Framework

A Python-based backtesting framework for testing and evaluating intraday trading strategies on historical price data. Built from scratch with a focus on statistical rigour, clean signal logic, and avoiding common backtesting pitfalls like lookahead bias and phantom fills.

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-red)
![Status](https://img.shields.io/badge/Status-Active-green)

---

## What Is This?

Most retail backtesting tools are either too simple (no regime awareness, no proper fill logic) or too complex (institutional-grade platforms requiring significant setup). AlphaQuant sits in the middle — rigorous enough to catch real issues like lookahead bias, phantom fills, and incorrect indicator warmup, while remaining fast and flexible enough to test new strategy ideas quickly.

**Key design principles:**
- No lookahead bias — indicators calculated on full history before regime filtering, then shifted forward so today's decision only uses yesterday's data
- Realistic fill simulation — limit orders only fill if price genuinely retraces to the level; candle direction is validated on the fill bar to prevent phantom wins
- Instrument-agnostic — same framework runs on indices, forex, and commodities
- Config-driven — every strategy parameter is adjustable from the UI without touching code

---

## Features

- **Interactive Streamlit dashboard** with strategy selector, parameter controls, and results visualisation
- **Unified data layer** supporting multiple sources and timeframes (1H, 15M, 5M, 1D)
- **Comprehensive metrics** — expectancy, profit factor, max drawdown, consecutive win/loss streaks, year-by-year breakdown
- **Trade viewer** with candlestick chart, entry/exit arrows, and context window showing surrounding days
- **Regime-aware backtesting** — pre-defined market regimes (bull, bear, COVID, recovery) or custom date ranges
- **4 included strategies** across different market mechanics

---

## Project Structure

```
alphaquant/
├── data/                          # Place CSV data files here (not included)
│   └── README.md
├── dashboard/
│   └── metrics_panel.py           # Extended performance statistics UI
├── framework/
│   ├── data_loader.py             # Dukascopy hourly loader (original)
│   ├── data_loader_15m.py         # 15-min new source loader
│   ├── unified_loader.py          # Single interface for all sources/timeframes
│   ├── indicators.py              # EMA, ATR, session levels (no lookahead)
│   └── metrics_engine.py         # Performance calculations
├── strategies/
│   ├── base_strategy.py           # Base class with fill simulation logic
│   ├── strategy_1_ema.py          # EMA Momentum
│   ├── strategy_2_expansion.py    # Range Expansion
│   ├── strategy_7_london.py       # London Breakout Fade
│   └── strategy_8_orb.py          # Opening Range Breakout (15-min)
├── data_catalogue.py              # Instrument/timeframe/source mapping
├── config.py                      # Global settings and regimes
├── streamlit_app.py               # Main dashboard
├── run_backtest.py                # CLI runner
├── run_orb.py                     # Standalone ORB runner
├── gap_eda.py                     # Gap analysis EDA tool
└── requirements.txt
```

---

## Quick Start

**1. Clone and install dependencies**
```bash
git clone https://github.com/YOURUSERNAME/alphaquant.git
cd alphaquant
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

**2. Add data files**

Place your CSV data files in the `data/` folder. The framework supports two formats:

| Source | Format | Example filename |
|--------|--------|-----------------|
| Dukascopy | Comma-separated, `UTC` column | `USA30.IDX-USD_Hour_2016-01-01_to_2025-12-31_UTC.csv` |
| New source | Tab-separated, 7 columns | `USA30IDXUSD_M15.csv` |

See `data_catalogue.py` for the full instrument/timeframe mapping.

**3. Launch the dashboard**
```bash
streamlit run streamlit_app.py
```

**4. Or run from CLI**
```bash
python run_backtest.py --instrument USA30 --regime bull_2021_2023 --strategy 1
```

---

## Included Strategies

### Strategy 1 — EMA Momentum
Entries at key price levels after a qualifying signal candle, filtered by 50-period EMA bias.

- **Long:** Price above EMA + previous day green → limit buy at configurable level
- **Short:** Price below EMA + previous day red → limit sell at configurable level
- **Entry levels:** Previous day close, previous day open, Asia high/low, London high/low, EMA, combined centre
- **Timeframe:** 1H | **Instruments:** All

### Strategy 2 — Range Expansion
Fades exhausted expansion moves after significant range extension relative to ATR.

- **Timeframe:** 1H | **Instruments:** Indices, Forex

### Strategy 7 — London Breakout Fade
Fades aggressive London session breakouts above Asia range when NY session fails to confirm.

- **Signal:** London breaks above Asia high by minimum threshold AND first 2 hours of NY fail to extend the move
- **Entry:** Limit short at Asia high (original resistance)
- **Timeframe:** 1H | **Instruments:** Indices, Forex

### Strategy 8 — Statistical Opening Range Breakout (ORB)
Breakout strategy on the first 60 minutes of the NY session.

- **Opening Range:** 13:30–14:15 UTC (4 × 15-min bars)
- **Entry:** Stop order above/below OR high/low with configurable buffer
- **Stops:** 0.5× Daily ATR(14) — no lookahead
- **Timeframe:** 15M | **Instruments:** Indices

---

## How to Add a Strategy

1. Create `strategies/strategy_N_name.py` inheriting from `BaseStrategy`
2. Implement `setup_conditions()`, `get_direction()`, `get_entry_price()`, `get_sl_tp()`
3. Implement `run(data)` returning `(trades_df, equity_df)`
4. Add to `STRATEGIES` dict in `config.py`
5. Add `elif strategy_num == N:` block in `streamlit_app.py → build_strategy()`
6. Add parameter panel in Streamlit sidebar `if strategy_num == N:` block
7. Add to `STRATEGY_TIMEFRAME` in `data_catalogue.py`

**Regime filter (required for all strategies):**
Add these lines in `run()` after building your daily DataFrame, before the trading loop:
```python
regime_start = self.config.get('regime_start')
regime_end   = self.config.get('regime_end')
if regime_start and regime_end:
    start = pd.to_datetime(regime_start).date()
    end   = pd.to_datetime(regime_end).date()
    daily_data = daily_data[
        (daily_data['Date'] >= start) &
        (daily_data['Date'] <= end)
    ].copy().reset_index(drop=True)
```

---

## How to Add Indicators

All shared indicators live in `framework/indicators.py`. The `add_daily_indicators()` function is called on the **full dataset** before regime filtering to ensure proper warmup history.

To add a new indicator:
```python
# In framework/indicators.py → add_daily_indicators()

# Example: RSI(14)
delta     = daily['Close'].diff()
gain      = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
loss      = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
rsi_raw   = 100 - (100 / (1 + gain / loss))
daily['rsi'] = rsi_raw.shift(1)   # ← always shift 1 to prevent lookahead
```

The `.shift(1)` is **mandatory** — it ensures today's strategy decision uses yesterday's indicator value, not today's.

---

## How to Add Entry Levels

Entry levels are resolved in each strategy's `get_entry_price()` method. To add a new level:

1. Calculate it in `framework/indicators.py` or in the strategy's session extraction
2. Add it to the `options` dict in `get_entry_price()`:
```python
options = {
    'my_new_level': row.get('my_new_level'),
    # ... existing levels
}
```
3. Add it to the Streamlit sidebar selectbox for that strategy

---

## How the Data Catalogue Works

`data_catalogue.py` is the single source of truth for all data files. It maps:
```
instrument → timeframe → source → filename
```

When you select an instrument and run a strategy, the framework looks up the correct file automatically. The strategy's required timeframe is defined in `STRATEGY_TIMEFRAME` — the UI enforces this and only shows valid combinations.

To add a new data file:
```python
# In data_catalogue.py
DATA_CATALOGUE['EURUSD'] = {
    '1H': {'dukascopy': 'EUR-USD_Hour_2020-01-01_to_2025-12-31_UTC.csv'},
    '15M': {'new': 'EURUSD_M15.csv'},
}
```

---

## Backtesting Integrity Notes

Several known failure modes in backtesting were explicitly addressed:

| Issue | How it's handled |
|-------|-----------------|
| EMA/ATR lookahead | Calculated on full history, shifted 1 day forward |
| Phantom fills | `first_open` check — limit orders only fill from the correct side |
| Same-bar entry/exit | Candle direction validated on fill bar |
| Regime filter warmup | Full data loaded for indicators, regime applied after |
| Sunday bars | Reassigned to Monday before daily groupby |

---

## Requirements

```
streamlit
pandas
numpy
plotly
```

Generate `requirements.txt`:
```bash
pip freeze > requirements.txt
```

---

## Data Sources

This project was built using:
- **Dukascopy** historical tick/bar data (hourly, 2016–2025)
- Supplementary multi-timeframe data (5M, 15M, 1H, 1D, 2021–2026)

Data files are not included in this repository. You will need to source your own OHLCV data in the supported formats described above.

---

## Author
OJ "Int'l Moneyman St.jess" Mfelang 
Built as a personal quantitative research project to systematically test intraday trading ideas with statistical rigour.