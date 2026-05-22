# ============================================================
# UNIFIED DATA CATALOGUE
# ============================================================
# Single source of truth for every instrument/timeframe/source
# combination that exists on disk.
#
# Structure:
#   DATA_CATALOGUE[instrument][timeframe][source] = filename
#
# instrument : 'US30' | 'US500' | 'XAUUSD' | 'GBPUSD' |
#              'USDJPY' | 'USDCHF' | 'BRENT'
# timeframe  : '1H' | '15M' | '5M' | '1D'
# source     : 'dukascopy' | 'new'
#
# Add new files here as you download them.
# The loaders read from this dict - nothing is hardcoded elsewhere.
# ============================================================

DATA_CATALOGUE = {

    'US30': {
        '1H': {
            'dukascopy': 'USA30.IDX-USD_Hour_2016-01-01_to_2025-12-31_UTC.csv',
            'new':       'USA30IDXUSD_H1.csv',
        },
        '15M': {
            'new':       'USA30IDXUSD_M15.csv',
        },
        '5M': {
            'new':       'USA30IDXUSD_M5.csv',
        },
        '1D': {
            'new':       'USA30IDXUSD_D1.csv',
        },
    },

    'US500': {
        '1H': {
            'dukascopy': 'USA500.IDX-USD_Hour_2016-01-01_to_2025-12-31_UTC.csv',
            'new':       'USA500IDXUSD_H1.csv',
        },
        '15M': {
            'new':       'USA500IDXUSD_M15.csv',
        },
        '5M': {
            'new':       'USA500IDXUSD_M5.csv',
        },
        '1D': {
            'new':       'USA500IDXUSD_D1.csv',
        },
    },

    'XAUUSD': {
        '1H': {
            'dukascopy': 'XAU-USD_Hour_2016-01-01_to_2025-12-31_UTC.csv',
            'new':       'XAUUSD_H1.csv',
        },
        '15M': {
            'new':       'XAUUSD_M15.csv',
        },
        '5M': {
            'new':       'XAUUSD_M5.csv',
        },
        '1D': {
            'new':       'XAUUSD_D1.csv',
        },
    },

    'GBPUSD': {
        '1H': {
            'dukascopy': 'GBP-USD_Hour_2020-01-01_to_2025-12-31_UTC.csv',
            'new':       'GBPUSD_H1.csv',
        },
        '15M': {
            'new':       'GBPUSD_M15.csv',
        },
        '5M': {
            'new':       'GBPUSD_M5.csv',
        },
        '1D': {
            'new':       'GBPUSD_D1.csv',
        },
    },

    'USDJPY': {
        '1H': {
            'dukascopy': 'USD-JPY_Hour_2020-01-01_to_2025-12-31_UTC.csv',
            # No new source files for USDJPY yet
        },
        # No sub-hourly data yet
    },

    'USDCHF': {
        '1H': {
            'dukascopy': 'USD-CHF_Hour_2020-01-01_to_2025-12-31_UTC.csv',
            'new':       'USDCHF_H1.csv',
        },
        '15M': {
            'new':       'USDCHF_M15.csv',
        },
        '5M': {
            'new':       'USDCHF_M5.csv',
        },
        '1D': {
            'new':       'USDCHF_D1.csv',
        },
    },

    'BRENT': {
        '1H': {
            'dukascopy': 'BRENT.CMD-USD_Hour_2020-01-01_to_2025-12-31_UTC.csv',
            'new':       'BRENTCMDUSD_H1.csv',
        },
        '15M': {
            'new':       'BRENTCMDUSD_M15.csv',
        },
        '5M': {
            'new':       'BRENTCMDUSD_M5.csv',
        },
        '1D': {
            'new':       'BRENTCMDUSD_D1.csv',
        },
    },
}


# ============================================================
# STRATEGY → TIMEFRAME COMPATIBILITY
# ============================================================
# Defines which timeframe each strategy requires.
# The UI uses this to show only valid combinations and warn
# if an incompatible selection is made.
# ============================================================

STRATEGY_TIMEFRAME = {
    1:  '1H',
    2:  '1H',
    3:  '1H',
    5:  '1H',
    6:  '1H',
    7:  '1H',
    8:  '15M',   # ORB - requires 15-min bars
}

# Daily data required by strategy (for ATR etc.)
# Maps strategy_num -> timeframe key for the companion daily file
STRATEGY_DAILY_DATA = {
    8: '1D',     # ORB needs daily ATR
}


# ============================================================
# HELPER: resolve filename from catalogue
# ============================================================

def get_data_file(instrument, timeframe, source):
    """
    Look up a filename from the data catalogue.

    Args:
        instrument : e.g. 'US30'
        timeframe  : e.g. '1H', '15M', '5M', '1D'
        source     : 'dukascopy' or 'new'

    Returns:
        filename string

    Raises:
        KeyError with a clear message if the combination doesn't exist
    """
    if instrument not in DATA_CATALOGUE:
        available = list(DATA_CATALOGUE.keys())
        raise KeyError(
            f"Instrument '{instrument}' not in catalogue.\n"
            f"Available: {available}"
        )

    tf_map = DATA_CATALOGUE[instrument]

    if timeframe not in tf_map:
        available_tfs = list(tf_map.keys())
        raise KeyError(
            f"Timeframe '{timeframe}' not available for {instrument}.\n"
            f"Available timeframes: {available_tfs}"
        )

    src_map = tf_map[timeframe]

    if source not in src_map:
        available_sources = list(src_map.keys())
        raise KeyError(
            f"Source '{source}' not available for {instrument} {timeframe}.\n"
            f"Available sources: {available_sources}"
        )

    return src_map[source]


def get_available_sources(instrument, timeframe):
    """Return list of available sources for a given instrument/timeframe."""
    try:
        return list(DATA_CATALOGUE[instrument][timeframe].keys())
    except KeyError:
        return []


def get_available_timeframes(instrument):
    """Return list of available timeframes for a given instrument."""
    if instrument not in DATA_CATALOGUE:
        return []
    return list(DATA_CATALOGUE[instrument].keys())