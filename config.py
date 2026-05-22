"""
Backtest Configuration
All settings in one place - edit here instead of touching core code
"""

# ============================================================================
# DATA FILES
# ============================================================================

DATA_DIR = 'data'

INSTRUMENTS = {
    'USA30': 'USA30.IDX-USD_Hour_2016-01-01_to_2025-12-31_UTC.csv',
    'USA500': 'USA500.IDX-USD_Hour_2016-01-01_to_2025-12-31_UTC.csv',
    'XAUUSD': 'XAU-USD_Hour_2016-01-01_to_2025-12-31_UTC.csv',
    'BRENT': 'BRENT.CMD-USD_Hour_2020-02-01_to_2020-02-29_UTC.csv',
    'USDJPY': 'USD-JPY_Hour_2020-02-01_to_2020-02-29_UTC.csv',
    'GBPUSD': 'GBP-USD_Hour_2020-02-01_to_2020-02-29_UTC.csv',
    'USDCHF': 'USD-CHF_Hour_2020-01-01_to_2020-01-31_UTC.csv',
    'YM': 'YM_Hourly_2025-02-11_to_2026-02-11.csv',
    'USA30_M15': 'USA30IDXUSD_M15',    # 15-min bars (new source)
    'USA30_D1':  'USA30IDXUSD_D1',     # Daily bars  (new source)
}

# ============================================================================
# PRE-DEFINED REGIMES (Quick access)
# ============================================================================

REGIMES = {
    # Full ranges
    'full_range': ('2016-01-01', '2025-12-31'),
    
    # Your regime splits
    'regime_1': ('2016-01-01', '2020-12-31'),  # Pre-COVID era
    'regime_1a': ('2016-01-01', '2018-12-31'),  # Bull market
    'regime_1b': ('2019-01-01', '2020-12-31'),  # Pre-COVID + crash
    
    'regime_2': ('2021-01-01', '2025-12-31'),  # Post-COVID
    'regime_2a': ('2021-01-01', '2023-12-31'),  # Recovery + inflation
    'regime_2b': ('2024-01-01', '2025-12-31'),  # Normalization
    
    # Specific events
    'covid_crash': ('2020-02-01', '2020-04-30'),
    'recovery': ('2020-05-01', '2021-12-31'),
    'rate_hike': ('2022-01-01', '2023-12-31'),
    'current': ('2024-01-01', '2025-12-31'),
    
    # Futures sanity check
    'futures_2025': ('2025-02-11', '2026-02-11')
}

# ============================================================================
# STRATEGY SETTINGS
# ============================================================================

STRATEGIES = {
    1: {
        'name': 'EMA Momentum',
        'file': 'strategy_1_ema.py',
        'enabled': True,
        'priority': 1  # Test first
    },
    2: {
        'name': 'Expansion Fade',
        'file': 'strategy_2_expansion.py',
        'enabled': True,
        'priority': 3  # Test last
    },
    3: {
        'name': 'Asia-London Combined',
        'file': 'strategy_3_asia_london.py',
        'enabled': True,
        'priority': 4  # Test third
    },
    5: {
        'name': 'First Hour Breakout',
        'file': 'strategy_5_first_hour.py',
        'enabled': True,
        'priority': 5  # Test fourth
    },
    6: {
        'name': '14:00-15:00 Reversal',
        'file': 'strategy_6_hour_reversal.py',
        'enabled': True,
        'priority': 6
    },
    7: {
        'name': 'London Fade',
        'file': 'strategy_7_london.py',
        'enabled': True,
        'priority': 2  # Test second
    },
    8: {
        'name':     'Statistical ORB',
        'enabled':  True,
        'priority': 8,
    }
    
}

# ============================================================================
# BACKTEST PARAMETERS
# ============================================================================

INITIAL_CAPITAL = 10000
RISK_PER_TRADE = 0.01  # 1% risk

STRATEGY_8_CONFIG = {
    # Capital & risk (inherits globals)
    'initial_capital': 10000,      # replace with INITIAL_CAPITAL
    'risk_per_trade':  0.01,       # replace with RISK_PER_TRADE

    # Opening Range
    'or_start_hour':   13,
    'or_start_minute': 30,
    'or_bars':         4,          # 4 × 15min = 60min OR

    # Entry
    'entry_buffer_pct': 0.10,      # 10% of OR range

    # Stop & Target
    'atr_multiplier':  0.5,        # Stop = 0.5 × ATR
    'atr_column':      'ATR_14',
    'tp_multiplier':   2.0,        # Target = 2R

    # Time management
    'time_exit_hour':   20,
    'time_exit_minute': 0,

    # Direction
    'allow_long':  True,
    'allow_short': True,

    # ── Filters (Phase 1: ALL OFF) ────────────────────────────────────
    'filter_combined_range':    False,
    'filter_prev_day_pattern':  False,
    'filter_gap':               False,
    'filter_volatility':        False,
    'filter_day_of_week':       False,

    # Filter parameters (ready for Phase 2)
    'allowed_range_categories': ['SMALL', 'MEDIUM'],
    'avoid_patterns':           ['TYPE_C_FAKE_BREAKOUT'],
    'gap_threshold_large':      0.003,
    'gap_threshold_small':      0.001,
    'volatility_percentile':    20,
    'allowed_days':             [1, 2, 3],  # Tue, Wed, Thu
}


# ============================================================================
# OUTPUT SETTINGS
# ============================================================================

RESULTS_DIR = 'results'
SAVE_EQUITY_CURVES = True
SAVE_TRADE_LOGS = True
SAVE_SUMMARY_REPORT = True