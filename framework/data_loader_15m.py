"""
Data Loader for New Data Source (15-min and Daily bars)
Handles tab-separated files with 7 columns:
    Time | Open | High | Low | Close | [period_constant] | Volume

Completely separate from existing DataLoader - does not affect
any existing strategies or the Dukascopy hourly pipeline.
"""

import pandas as pd
import numpy as np
import os


class DataLoader15m:
    """
    Loads and prepares 15-minute and daily bar data from new data source.

    Usage:
        loader = DataLoader15m(data_dir='data/')
        m15 = loader.load_m15('USA30IDXUSD_M15')
        d1  = loader.load_d1('USA30IDXUSD_D1')
        m15_with_atr = loader.attach_daily_atr(m15, d1, period=14)
    """

    def __init__(self, data_dir='data/'):
        self.data_dir = data_dir

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _resolve_path(self, filename):
        """Accept filename with or without extension, return full path."""
        if not filename.endswith('.csv'):
            filename = filename + '.csv'
        return os.path.join(self.data_dir, filename)

    def _detect_separator(self, path):
        """
        Peek at first two lines of the file to detect the separator.
        Returns the separator character.
        """
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            first_line = f.readline()

        # Count candidate separators in the header line
        tab_count   = first_line.count('\t')
        comma_count = first_line.count(',')
        semi_count  = first_line.count(';')

        if tab_count >= 5:
            return '\t'
        elif comma_count >= 5:
            return ','
        elif semi_count >= 5:
            return ';'
        else:
            # Fall back: treat multiple spaces as separator
            return r'\s+'

    def _load_raw(self, filename):
        """
        Load a file from the new data source.

        The file has 7 columns:
            Time, Open, High, Low, Close, [period_constant], Volume

        The 6th column (index 5) is a constant integer (e.g. 15 for M15,
        1440 for D1) that identifies the bar period. We drop it.

        Handles tab, comma, semicolon, and whitespace-separated files.
        Handles timestamps stored as strings OR as large integers (epoch ms/ns).
        """
        path = self._resolve_path(filename)

        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Data file not found: {path}\n"
                f"Make sure the file is in: {self.data_dir}"
            )

        # Print raw first 3 lines for diagnosis
        print(f"  🔬 RAW FILE PREVIEW (first 3 lines):")
        with open(path, "r", encoding="utf-8", errors="replace") as _f:
            for _i, _line in enumerate(_f):
                if _i >= 3:
                    break
                print(f"     line {_i}: {repr(_line[:200])}")

        sep = self._detect_separator(path)
        print(f"  🔍 Detected separator: {repr(sep)}")

        # The header row has 6 columns but data rows have 7 (extra constant column
        # between Close and Volume with no header label). We skip the header entirely
        # and assign column names manually so alignment is always correct.
        df = pd.read_csv(
            path,
            sep=sep,
            header=None,        # ignore the broken header
            skiprows=1,         # skip the header row
            engine='python',
            dtype=str,
            skipinitialspace=True,
        )

        # Strip whitespace from all cells
        df = df.apply(lambda col: col.str.strip() if col.dtype == object else col)

        print(f"  📋 Columns found ({len(df.columns)}): {list(df.columns)}")

        # Assign names based on actual column count in data rows
        if len(df.columns) == 7:
            # Expected: Time, Open, High, Low, Close, [constant=15], Volume
            df.columns = ['Time', 'Open', 'High', 'Low', 'Close', '_drop', 'Volume']
            df.drop(columns=['_drop'], inplace=True)
        elif len(df.columns) == 6:
            # Constant column already absent
            df.columns = ['Time', 'Open', 'High', 'Low', 'Close', 'Volume']
        else:
            raise ValueError(
                f"Unexpected number of columns ({len(df.columns)}) in {filename}. "
                f"Expected 6 or 7.\n"
                f"Columns found: {list(df.columns)}\n"
                f"Check file format."
            )

        # ── Parse timestamp ────────────────────────────────────────────
        # The Time column could be:
        #   (a) A readable string: '2021-09-28 22:00:00'   ← expected
        #   (b) A large integer (epoch milliseconds or nanoseconds) ← broken export
        sample = df['Time'].iloc[0]
        try:
            # Try parsing as a normal datetime string first
            test = pd.to_datetime(sample)
            if test.year < 2000:
                # Parsed but landed in 1970 → it's a numeric epoch value stored as string
                raise ValueError("Epoch numeric masquerading as datetime string")
            df['Time'] = pd.to_datetime(df['Time'])
        except Exception:
            # Treat as numeric epoch - try ms then ns
            numeric = pd.to_numeric(df['Time'], errors='coerce')
            # Heuristic: epoch ms values for 2020s are ~1.6e12; ns are ~1.6e18
            if numeric.median() > 1e15:
                print("  ⚠️  Timestamps appear to be nanoseconds - converting...")
                df['Time'] = pd.to_datetime(numeric, unit='ns', utc=True).dt.tz_localize(None)
            else:
                print("  ⚠️  Timestamps appear to be milliseconds - converting...")
                df['Time'] = pd.to_datetime(numeric, unit='ms', utc=True).dt.tz_localize(None)

        # Verify timestamps look sane
        year_min = df['Time'].dt.year.min()
        year_max = df['Time'].dt.year.max()
        if year_min < 2000 or year_max > 2030:
            raise ValueError(
                f"Timestamp parsing produced suspicious years: {year_min}–{year_max}\n"
                f"Sample raw value: {sample}\n"
                f"Please check the file and report the raw Time column format."
            )

        # ── Parse numeric columns ──────────────────────────────────────
        for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
            df[col] = pd.to_numeric(df[col], errors='coerce')

        # Drop rows that failed to parse
        df.dropna(subset=['Time', 'Open', 'High', 'Low', 'Close'], inplace=True)

        df.sort_values('Time', inplace=True)
        df.reset_index(drop=True, inplace=True)

        print(f"  ✅ Loaded {len(df):,} bars from {filename}")
        print(f"     Range: {df['Time'].iloc[0]} → {df['Time'].iloc[-1]}")

        return df

    # ------------------------------------------------------------------
    # Public loaders
    # ------------------------------------------------------------------

    def load_m15(self, filename='USA30IDXUSD_M15'):
        """
        Load 15-minute bars.

        Adds helper columns:
            Date     - date portion of Time (for grouping)
            Hour     - integer hour (UTC)
            Minute   - integer minute (UTC)
        """
        df = self._load_raw(filename)

        df['Date'] = df['Time'].dt.date
        df['Hour'] = df['Time'].dt.hour
        df['Minute'] = df['Time'].dt.minute

        return df

    def load_d1(self, filename='USA30IDXUSD_D1'):
        """
        Load daily bars.

        Adds helper column:
            Date - date portion of Time (for merging with M15)
        """
        df = self._load_raw(filename)
        df['Date'] = df['Time'].dt.date
        return df

    # ------------------------------------------------------------------
    # ATR calculation and attachment
    # ------------------------------------------------------------------

    def calculate_atr(self, d1_df, period=14):
        """
        Calculate ATR(period) on daily bars.

        Uses standard Wilder ATR (True Range smoothed with EWM).
        Result is shifted by 1 day so ATR on date N = ATR calculated
        through close of day N-1. This prevents any look-ahead bias.

        Returns:
            d1_df with added columns: TR, ATR_{period}
        """
        df = d1_df.copy()

        # True Range
        df['prev_close'] = df['Close'].shift(1)
        df['tr1'] = df['High'] - df['Low']
        df['tr2'] = (df['High'] - df['prev_close']).abs()
        df['tr3'] = (df['Low'] - df['prev_close']).abs()
        df['TR'] = df[['tr1', 'tr2', 'tr3']].max(axis=1)

        # Wilder's smoothing (equivalent to EWM with alpha = 1/period)
        atr_col = f'ATR_{period}'
        df[atr_col] = df['TR'].ewm(
            alpha=1.0 / period,
            min_periods=period,
            adjust=False
        ).mean()

        # ⚠️ SHIFT BY 1: when trading on day N, we use ATR from day N-1 close
        df[atr_col] = df[atr_col].shift(1)

        # Clean up intermediate columns
        df.drop(columns=['prev_close', 'tr1', 'tr2', 'tr3'], inplace=True)

        return df

    def attach_daily_atr(self, m15_df, d1_df, period=14):
        """
        Attach the previous-day ATR to each 15-min bar.

        Merges on Date so every 15-min bar for a given trading day
        gets the ATR calculated through the PREVIOUS day's close.

        Returns:
            m15_df with added column: ATR_{period}
        """
        atr_col = f'ATR_{period}'

        # Calculate ATR on daily data
        d1_with_atr = self.calculate_atr(d1_df, period=period)

        # Keep only Date and ATR column for merge
        atr_map = d1_with_atr[['Date', atr_col]].copy()

        # Merge onto 15-min data
        m15_merged = m15_df.merge(atr_map, on='Date', how='left')

        # Report how many bars got ATR (some early bars may not if D1 starts later)
        missing = m15_merged[atr_col].isna().sum()
        if missing > 0:
            print(f"  ⚠️  {missing:,} M15 bars have no ATR (likely start of D1 history)")

        return m15_merged

    # ------------------------------------------------------------------
    # Date range filtering
    # ------------------------------------------------------------------

    def filter_date_range(self, df, start_date, end_date):
        """
        Filter dataframe to a date range (inclusive).

        Args:
            start_date: str 'YYYY-MM-DD' or datetime
            end_date:   str 'YYYY-MM-DD' or datetime
        """
        start = pd.to_datetime(start_date).date()
        end = pd.to_datetime(end_date).date()

        mask = (df['Date'] >= start) & (df['Date'] <= end)
        filtered = df[mask].copy().reset_index(drop=True)

        print(f"  📅 Filtered to {start} → {end}: {len(filtered):,} bars remaining")
        return filtered

    # ------------------------------------------------------------------
    # Full pipeline convenience method
    # ------------------------------------------------------------------

    def load_and_prepare(
        self,
        m15_filename='USA30IDXUSD_M15',
        d1_filename='USA30IDXUSD_D1',
        atr_period=14,
        start_date=None,
        end_date=None
    ):
        """
        Full pipeline: load M15, load D1, calculate ATR, attach to M15.

        Optionally filter to a date range after loading.

        Returns:
            m15_df - 15-min bars with ATR column attached
        """
        print("\n📂 Loading 15-min data...")
        m15 = self.load_m15(m15_filename)

        print("\n📂 Loading daily data for ATR...")
        d1 = self.load_d1(d1_filename)

        print(f"\n📐 Calculating ATR({atr_period}) with no look-ahead...")
        m15 = self.attach_daily_atr(m15, d1, period=atr_period)

        if start_date or end_date:
            print("\n📅 Applying date filter...")
            m15 = self.filter_date_range(
                m15,
                start_date or '2000-01-01',
                end_date or '2099-12-31'
            )

        print(f"\n✅ Data ready: {len(m15):,} bars | ATR column: ATR_{atr_period}")
        return m15