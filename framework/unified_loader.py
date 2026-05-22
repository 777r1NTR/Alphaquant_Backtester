"""
Unified Data Loader
===================
Single loader that handles both data sources and all timeframes.

Strategies never see file format differences — they always get back
a DataFrame with consistent columns:

    Time    : datetime64 (UTC, no timezone)
    Open    : float
    High    : float
    Low     : float
    Close   : float
    Volume  : float
    Date    : date  (for daily grouping)

For 15M/5M data, additionally:
    Hour    : int
    Minute  : int

For data with ATR attached (via load_with_atr):
    ATR_14  : float (previous day's ATR, no look-ahead)

Usage:
    from framework.unified_loader import UnifiedLoader

    loader = UnifiedLoader(data_dir='data/')

    # Hourly data
    df = loader.load(instrument='US30', timeframe='1H', source='dukascopy')

    # 15-min data with daily ATR attached
    df = loader.load_with_atr(instrument='US30', timeframe='15M',
                               source='new', atr_period=14)

    # Filter to date range
    df = loader.filter_dates(df, '2022-01-01', '2024-12-31')
"""

import os
import pandas as pd
import numpy as np

from data_catalogue import (
    DATA_CATALOGUE,
    get_data_file,
    get_available_sources,
    get_available_timeframes,
    STRATEGY_TIMEFRAME,
    STRATEGY_DAILY_DATA,
)


class UnifiedLoader:

    def __init__(self, data_dir='data/'):
        self.data_dir = data_dir

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def load(self, instrument, timeframe, source, start_date=None, end_date=None):
        """
        Load data for a given instrument/timeframe/source combination.

        Returns a clean DataFrame with standardised columns.
        Optionally filters to a date range.
        """
        filename = get_data_file(instrument, timeframe, source)
        path     = os.path.join(self.data_dir, filename)

        if not os.path.exists(path):
            raise FileNotFoundError(
                f"File not found: {path}\n"
                f"Instrument={instrument}, TF={timeframe}, Source={source}\n"
                f"Check your data/ directory."
            )

        # Route to correct parser based on source
        if source == 'dukascopy':
            df = self._load_dukascopy(path)
        else:
            df = self._load_new_source(path)

        # Add helper columns
        df = self._add_helper_columns(df, timeframe)

        # Date filter
        if start_date or end_date:
            df = self.filter_dates(
                df,
                start_date or '2000-01-01',
                end_date   or '2099-12-31'
            )

        print(f"  ✅ {instrument} {timeframe} [{source}]: "
              f"{len(df):,} bars | "
              f"{df['Date'].iloc[0]} → {df['Date'].iloc[-1]}")

        return df

    def load_with_atr(
        self,
        instrument,
        timeframe,
        source,
        atr_period=14,
        start_date=None,
        end_date=None,
    ):
        """
        Load intraday data (15M or 5M) with daily ATR attached.

        The daily file is loaded separately, ATR is calculated on it,
        then merged onto the intraday bars with a 1-day shift to prevent
        look-ahead bias.

        Requires a '1D' entry in the catalogue for this instrument.
        """
        # Load intraday bars (no date filter yet — we need all history for ATR)
        df_intra = self.load(instrument, timeframe, source)

        # Load daily bars for ATR
        daily_source = self._get_daily_source(instrument)
        df_daily = self.load(instrument, '1D', daily_source)

        # Calculate ATR on daily, shift by 1 day
        df_daily = self._calculate_atr(df_daily, period=atr_period)
        atr_col  = f'ATR_{atr_period}'

        # Merge ATR onto intraday
        atr_map   = df_daily[['Date', atr_col]].copy()
        df_merged = df_intra.merge(atr_map, on='Date', how='left')

        missing = df_merged[atr_col].isna().sum()
        if missing > 0:
            print(f"  ⚠️  {missing:,} bars have no ATR "
                  f"(early history before daily file starts)")

        # Apply date filter after ATR is attached
        if start_date or end_date:
            df_merged = self.filter_dates(
                df_merged,
                start_date or '2000-01-01',
                end_date   or '2099-12-31'
            )

        print(f"  ✅ ATR({atr_period}) attached | "
              f"Final: {len(df_merged):,} bars")

        return df_merged

    def filter_dates(self, df, start_date, end_date):
        """Filter DataFrame to inclusive date range."""
        start = pd.to_datetime(start_date).date()
        end   = pd.to_datetime(end_date).date()
        mask  = (df['Date'] >= start) & (df['Date'] <= end)
        return df[mask].copy().reset_index(drop=True)

    # ------------------------------------------------------------------
    # Source-specific parsers
    # ------------------------------------------------------------------

    def _load_dukascopy(self, path):
        """
        Load Dukascopy hourly CSV.
        Format: comma-separated, header = UTC,Open,High,Low,Close,Volume
        """
        df = pd.read_csv(path, sep=',')
        df.columns = [c.strip() for c in df.columns]

        # Rename UTC → Time for consistency
        if 'UTC' in df.columns:
            df.rename(columns={'UTC': 'Time'}, inplace=True)

        df['Time'] = pd.to_datetime(df['Time'], utc=False)

        # Remove timezone offset if present (IBKR files have -06:00 etc.)
        if df['Time'].dt.tz is not None:
            df['Time'] = df['Time'].dt.tz_localize(None)

        for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
            df[col] = pd.to_numeric(df[col], errors='coerce')

        df.dropna(subset=['Time', 'Open', 'High', 'Low', 'Close'], inplace=True)
        df.sort_values('Time', inplace=True)
        df.reset_index(drop=True, inplace=True)

        return df[['Time', 'Open', 'High', 'Low', 'Close', 'Volume']]

    def _load_new_source(self, path):
        """
        Load new source file (all timeframes).
        Format: tab-separated, 7 columns, header has 6 labels
        (7th data column is a constant bar-period identifier with no header).

        Header row:  Time  Open  High  Low  Close  Volume        (6 labels)
        Data rows:   TIME  O     H     L    C      CONST  VOL    (7 values)

        We skip the broken header and assign names manually.
        """
        # Peek to detect separator
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            first_line = f.readline()

        sep = '\t' if first_line.count('\t') >= 4 else ','

        df = pd.read_csv(
            path,
            sep=sep,
            header=None,
            skiprows=1,
            engine='python',
            dtype=str,
            skipinitialspace=True,
        )

        df = df.apply(lambda c: c.str.strip() if c.dtype == object else c)

        if len(df.columns) == 7:
            df.columns = ['Time', 'Open', 'High', 'Low', 'Close', '_drop', 'Volume']
            df.drop(columns=['_drop'], inplace=True)
        elif len(df.columns) == 6:
            df.columns = ['Time', 'Open', 'High', 'Low', 'Close', 'Volume']
        else:
            raise ValueError(
                f"Unexpected column count ({len(df.columns)}) in {path}. "
                f"Expected 6 or 7."
            )

        # Parse timestamps — they are normal datetime strings in this source
        df['Time'] = pd.to_datetime(df['Time'], errors='coerce')

        # Validate years look sane
        valid = df['Time'].notna()
        if valid.sum() > 0:
            yr_min = df.loc[valid, 'Time'].dt.year.min()
            yr_max = df.loc[valid, 'Time'].dt.year.max()
            if yr_min < 2000 or yr_max > 2030:
                # Timestamps parsed as epoch — try numeric conversion
                numeric = pd.to_numeric(
                    df['Time'].astype(str).str.extract(r'(\d+)')[0],
                    errors='coerce'
                )
                median_val = numeric.median()
                if median_val > 1e15:
                    df['Time'] = pd.to_datetime(numeric, unit='ns', utc=True).dt.tz_localize(None)
                else:
                    df['Time'] = pd.to_datetime(numeric, unit='ms', utc=True).dt.tz_localize(None)

        for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
            df[col] = pd.to_numeric(df[col], errors='coerce')

        df.dropna(subset=['Time', 'Open', 'High', 'Low', 'Close'], inplace=True)
        df.sort_values('Time', inplace=True)
        df.reset_index(drop=True, inplace=True)

        return df[['Time', 'Open', 'High', 'Low', 'Close', 'Volume']]

    # ------------------------------------------------------------------
    # Helper column additions
    # ------------------------------------------------------------------

    def _add_helper_columns(self, df, timeframe):
        """Add Date, Hour, Minute columns."""
        df['Date'] = df['Time'].dt.date

        if timeframe in ('15M', '5M', '1H'):
            df['Hour']   = df['Time'].dt.hour
            df['Minute'] = df['Time'].dt.minute

        return df

    # ------------------------------------------------------------------
    # ATR calculation
    # ------------------------------------------------------------------

    def _calculate_atr(self, df_daily, period=14):
        """
        Calculate Wilder ATR on daily bars.
        Result is shifted by 1 day to prevent look-ahead bias.
        """
        d = df_daily.copy()
        d['prev_close'] = d['Close'].shift(1)
        d['tr'] = d[['High', 'Low', 'prev_close']].apply(
            lambda r: max(
                r['High'] - r['Low'],
                abs(r['High'] - r['prev_close']),
                abs(r['Low']  - r['prev_close'])
            ) if pd.notna(r['prev_close']) else r['High'] - r['Low'],
            axis=1
        )

        atr_col = f'ATR_{period}'
        d[atr_col] = d['tr'].ewm(
            alpha=1.0 / period,
            min_periods=period,
            adjust=False
        ).mean()

        # Shift: when trading day N, use ATR from day N-1
        d[atr_col] = d[atr_col].shift(1)
        d.drop(columns=['prev_close', 'tr'], inplace=True)

        return d

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_daily_source(self, instrument):
        """Find the best available source for daily bars."""
        sources = get_available_sources(instrument, '1D')
        if not sources:
            raise KeyError(
                f"No daily (1D) data available for {instrument}. "
                f"Cannot calculate ATR. Add a 1D file to the catalogue."
            )
        # Prefer 'new' source, fall back to whatever exists
        return 'new' if 'new' in sources else sources[0]

    # ------------------------------------------------------------------
    # Convenience: load everything a strategy needs in one call
    # ------------------------------------------------------------------

    def load_for_strategy(
        self,
        strategy_num,
        instrument,
        source=None,
        start_date=None,
        end_date=None,
        atr_period=14,
        full_history=False,
    ):
        """
        Load the correct data for a given strategy number.

        If full_history=True: load entire available history (no date filter).
        Strategy handles its own internal filtering after indicator warmup.
        Use this for strategies that calculate EMA/ATR internally (e.g. Strategy 1).

        If full_history=False (default): filter to start_date/end_date before return.
        """
        timeframe = STRATEGY_TIMEFRAME.get(strategy_num, '1H')
        needs_atr = strategy_num in STRATEGY_DAILY_DATA

        if source is None:
            available = get_available_sources(instrument, timeframe)
            if not available:
                raise KeyError(
                    f"No data available for {instrument} {timeframe}. "
                    f"Check data catalogue."
                )
            source = 'new' if 'new' in available else available[0]

        # For full_history mode: load without date filter
        load_start = None if full_history else start_date
        load_end   = None if full_history else end_date

        if needs_atr:
            return self.load_with_atr(
                instrument, timeframe, source,
                atr_period=atr_period,
                start_date=load_start,
                end_date=load_end,
            )
        else:
            return self.load(
                instrument, timeframe, source,
                start_date=load_start,
                end_date=load_end,
            )