"""
Strategy #8: Statistical Opening Range Breakout (ORB)
======================================================

Core Logic:
    - Opening Range = first 4 x 15-min bars after 13:30 UTC
      (bars at 13:30, 13:45, 14:00, 14:15)
    - Long entry:  price breaks above OR_high + buffer
    - Short entry: price breaks below OR_low  - buffer
    - Buffer = configurable % of OR range
    - Stop = entry ± (atr_multiplier × Daily ATR14)
    - Target = entry ± (tp_multiplier × R)
    - Time exit at configurable hour (default 20:00 UTC)

Filters (all togglable via config):
    - combined_range_filter   : only trade SMALL/MEDIUM range days
    - prev_day_pattern_filter : avoid after TYPE_C fake breakouts
    - gap_filter              : skip large gaps, fade mid-size gaps
    - volatility_filter       : only trade if ATR > 20th percentile
    - day_of_week_filter      : prefer Tue-Thu

Phase 1: All filters OFF (baseline)
"""

import pandas as pd
import numpy as np
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from strategies.base_strategy import BaseStrategy


# Default configuration - all overridable when instantiating
DEFAULT_CONFIG = {
    # Capital & risk
    'initial_capital': 10000,
    'risk_per_trade': 0.01,          # 1% risk per trade

    # Opening Range
    'or_start_hour': 13,
    'or_start_minute': 30,
    'or_bars': 4,                    # Number of 15-min bars = 60 min OR

    # Entry
    'entry_buffer_pct': 0.10,        # Buffer = 10% of OR range

    # Stop & Target
    'atr_multiplier': 0.5,           # Stop = entry ± 0.5 × ATR
    'atr_column': 'ATR_14',          # Column name from data_loader_15m
    'tp_multiplier': 2.0,            # Target = entry ± 2.0R

    # Time management
    'time_exit_hour': 20,            # Exit at or after this UTC hour
    'time_exit_minute': 0,

    # Trade direction
    'allow_long': True,
    'allow_short': True,

    # Filters (Phase 1: all OFF)
    'filter_combined_range': False,
    'filter_prev_day_pattern': False,
    'filter_gap': False,
    'filter_volatility': False,
    'filter_day_of_week': False,

    # Filter parameters (used when filters are ON)
    'allowed_range_categories': ['SMALL', 'MEDIUM'],   # combined_range_filter
    'avoid_patterns': ['TYPE_C_FAKE_BREAKOUT'],         # prev_day_pattern_filter
    'gap_threshold_large': 0.003,    # >0.3% gap → skip
    'gap_threshold_small': 0.001,    # <0.1% gap → trade ORB
    'volatility_percentile': 20,     # ATR must be above this percentile
    'allowed_days': [1, 2, 3],       # 0=Mon 1=Tue 2=Wed 3=Thu 4=Fri
}


class Strategy8_ORB(BaseStrategy):
    """Opening Range Breakout strategy on 15-minute bars."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        super().__init__(name='Strategy_8_ORB', config=cfg)

        # Build ATR percentile cache (filled during run if volatility filter on)
        self._atr_values = []

    # ------------------------------------------------------------------
    # Entry point called by run_backtest.py
    # ------------------------------------------------------------------

    def run(self, m15_df):
        """
        Main entry point.

        Args:
            m15_df: DataFrame of 15-min bars with columns:
                    Time, Open, High, Low, Close, Volume, Date,
                    Hour, Minute, ATR_14 (from data_loader_15m)

        Returns:
            trades_df  : DataFrame, one row per trade
            equity_df  : DataFrame, equity curve
        """
        self.trades = []
        self.equity_curve = []
        self.equity = self.config['initial_capital']

        # Group by trading day
        trading_days = sorted(m15_df['Date'].unique())
        print(f"\n  📅 Trading days in dataset: {len(trading_days)}")

        skipped_no_or = 0
        skipped_filter = 0
        skipped_no_atr = 0

        for i, date in enumerate(trading_days):
            day_bars = m15_df[m15_df['Date'] == date].copy()

            # ── 1. Extract Opening Range ───────────────────────────────
            or_result = self._extract_opening_range(day_bars)
            if or_result is None:
                skipped_no_or += 1
                continue

            or_high, or_low, or_range, or_end_time, post_or_bars = or_result

            # ── 2. Get ATR for this day ────────────────────────────────
            atr_col = self.config['atr_column']
            atr = day_bars[atr_col].iloc[0] if atr_col in day_bars.columns else None

            if atr is None or pd.isna(atr) or atr <= 0:
                skipped_no_atr += 1
                continue

            # Accumulate ATR for volatility percentile filter
            self._atr_values.append(atr)

            # ── 3. Apply regime filters ────────────────────────────────
            prev_day_bars = m15_df[m15_df['Date'] < date]
            prev_date = prev_day_bars['Date'].iloc[-1] if len(prev_day_bars) > 0 else None

            if not self._passes_filters(date, day_bars, prev_date, m15_df, atr):
                skipped_filter += 1
                continue

            # ── 4. Determine entry parameters ─────────────────────────
            buffer = or_range * self.config['entry_buffer_pct']
            long_entry_level  = or_high + buffer
            short_entry_level = or_low  - buffer

            stop_distance = atr * self.config['atr_multiplier']

            # ── 5. Scan post-OR bars for entry trigger ─────────────────
            # We allow one trade per day (first trigger wins)
            trade = self._scan_for_entry(
                date=date,
                post_or_bars=post_or_bars,
                long_entry_level=long_entry_level,
                short_entry_level=short_entry_level,
                stop_distance=stop_distance,
            )

            if trade is None:
                continue  # No breakout today

            # ── 6. Record trade & update equity ───────────────────────
            r_distance = trade['stop_distance']
            raw_pnl_r = trade['r_achieved']

            # Dollar risk = equity × risk_per_trade
            dollar_risk = self.equity * self.config['risk_per_trade']
            pnl_dollars = raw_pnl_r * dollar_risk

            self.equity += pnl_dollars

            trade_record = {
                'date':           str(date),
                'direction':      trade['direction'],
                'or_high':        round(or_high, 3),
                'or_low':         round(or_low, 3),
                'or_range':       round(or_range, 3),
                'entry_price':    round(trade['entry_price'], 3),
                'sl_price':       round(trade['sl_price'], 3),
                'tp_price':       round(trade['tp_price'], 3),
                'exit_price':     round(trade['exit_price'], 3),
                'exit_reason':    trade['exit_reason'],
                'entry_time':     str(trade['entry_time']),
                'exit_time':      str(trade['exit_time']),
                'atr':            round(atr, 3),
                'stop_distance':  round(r_distance, 3),
                'r_achieved':     round(raw_pnl_r, 4),
                'pnl_dollars':    round(pnl_dollars, 2),
                'equity':         round(self.equity, 2),
            }

            self.trades.append(trade_record)
            self.equity_curve.append({
                'date':   str(date),
                'equity': round(self.equity, 2),
            })

        # Summary
        total_days = len(trading_days)
        total_trades = len(self.trades)
        print(f"\n  📊 Days processed : {total_days}")
        print(f"     Skipped (no OR): {skipped_no_or}")
        print(f"     Skipped (ATR)  : {skipped_no_atr}")
        print(f"     Skipped (filter): {skipped_filter}")
        print(f"     Trades taken   : {total_trades}")

        trades_df = pd.DataFrame(self.trades) if self.trades else pd.DataFrame()
        equity_df = pd.DataFrame(self.equity_curve) if self.equity_curve else pd.DataFrame()

        return trades_df, equity_df

    # ------------------------------------------------------------------
    # Opening Range extraction
    # ------------------------------------------------------------------

    def _extract_opening_range(self, day_bars):
        """
        Extract the Opening Range from the first N 15-min bars after open.

        OR bars: 13:30, 13:45, 14:00, 14:15 (4 bars = 60 min)
        All 4 bars must be present, else the day is skipped.

        Returns:
            (or_high, or_low, or_range, or_end_time, post_or_bars)
            or None if not enough bars
        """
        start_h = self.config['or_start_hour']
        start_m = self.config['or_start_minute']
        n_bars  = self.config['or_bars']

        # Get bars from OR start time onwards (UTC)
        or_start_mask = (
            (day_bars['Hour'] > start_h) |
            ((day_bars['Hour'] == start_h) & (day_bars['Minute'] >= start_m))
        )
        session_bars = day_bars[or_start_mask].copy()

        if len(session_bars) < n_bars:
            return None  # Not enough bars for full OR

        or_bars = session_bars.iloc[:n_bars]

        or_high = or_bars['High'].max()
        or_low  = or_bars['Low'].min()
        or_range = or_high - or_low

        if or_range <= 0:
            return None  # Degenerate range (shouldn't happen on real data)

        or_end_time  = or_bars['Time'].iloc[-1]
        post_or_bars = session_bars.iloc[n_bars:].copy()

        return or_high, or_low, or_range, or_end_time, post_or_bars

    # ------------------------------------------------------------------
    # Filter logic
    # ------------------------------------------------------------------

    def _passes_filters(self, date, day_bars, prev_date, all_bars, atr):
        """
        Run all enabled regime filters.
        Returns True if the day passes all active filters.
        """

        # ── Day of week filter ─────────────────────────────────────────
        if self.config['filter_day_of_week']:
            dow = pd.Timestamp(date).weekday()  # 0=Mon, 4=Fri
            if dow not in self.config['allowed_days']:
                return False

        # ── Volatility filter ──────────────────────────────────────────
        if self.config['filter_volatility']:
            if len(self._atr_values) >= 20:  # need enough history
                threshold = np.percentile(
                    self._atr_values[:-1],   # exclude today's ATR
                    self.config['volatility_percentile']
                )
                if atr < threshold:
                    return False

        # ── Gap filter ────────────────────────────────────────────────
        if self.config['filter_gap'] and prev_date is not None:
            gap = self._calculate_gap(date, day_bars, prev_date, all_bars)
            if gap is not None:
                gap_pct = abs(gap)
                if gap_pct > self.config['gap_threshold_large']:
                    return False  # Large gap → skip entirely

        # ── Combined range filter (placeholder for Phase 2) ───────────
        # if self.config['filter_combined_range']:
        #     ... integrate with pattern classification CSV

        # ── Prev day pattern filter (placeholder for Phase 2) ─────────
        # if self.config['filter_prev_day_pattern']:
        #     ... integrate with pattern classification CSV

        return True

    def _calculate_gap(self, date, day_bars, prev_date, all_bars):
        """Calculate gap between prev day close and today's open as a %."""
        prev_bars = all_bars[all_bars['Date'] == prev_date]
        if len(prev_bars) == 0:
            return None

        prev_close = prev_bars['Close'].iloc[-1]
        today_open = day_bars['Open'].iloc[0]

        if prev_close == 0:
            return None

        return (today_open - prev_close) / prev_close

    # ------------------------------------------------------------------
    # Entry scanning and trade simulation
    # ------------------------------------------------------------------

    def _scan_for_entry(
        self,
        date,
        post_or_bars,
        long_entry_level,
        short_entry_level,
        stop_distance,
    ):
        """
        Scan post-OR bars bar-by-bar for first breakout trigger.
        Once triggered, simulate the trade through remaining bars.

        Returns trade dict or None.
        """
        allow_long  = self.config['allow_long']
        allow_short = self.config['allow_short']

        time_exit_hour   = self.config['time_exit_hour']
        time_exit_minute = self.config['time_exit_minute']
        tp_multiplier    = self.config['tp_multiplier']

        for i, bar in post_or_bars.iterrows():
            bar_time = bar['Time']

            # Time exit: if we reach exit time without entry, stop looking
            bar_minutes = bar['Hour'] * 60 + bar['Minute']
            exit_minutes = time_exit_hour * 60 + time_exit_minute
            if bar_minutes >= exit_minutes:
                break

            # Check for long breakout (bar high touches or exceeds entry level)
            if allow_long and bar['High'] >= long_entry_level:
                entry_price = long_entry_level
                sl_price    = entry_price - stop_distance
                tp_price    = entry_price + (stop_distance * tp_multiplier)

                # Simulate from this bar onwards
                remaining = post_or_bars.loc[i:]
                result = self._simulate_trade_15m(
                    bars=remaining,
                    entry_price=entry_price,
                    sl_price=sl_price,
                    tp_price=tp_price,
                    direction='LONG',
                    entry_bar_time=bar_time,
                )

                if result:
                    result['direction']     = 'LONG'
                    result['entry_price']   = entry_price
                    result['sl_price']      = sl_price
                    result['tp_price']      = tp_price
                    result['stop_distance'] = stop_distance
                    result['entry_time']    = bar_time
                    return result

            # Check for short breakout
            if allow_short and bar['Low'] <= short_entry_level:
                entry_price = short_entry_level
                sl_price    = entry_price + stop_distance
                tp_price    = entry_price - (stop_distance * tp_multiplier)

                remaining = post_or_bars.loc[i:]
                result = self._simulate_trade_15m(
                    bars=remaining,
                    entry_price=entry_price,
                    sl_price=sl_price,
                    tp_price=tp_price,
                    direction='SHORT',
                    entry_bar_time=bar_time,
                )

                if result:
                    result['direction']     = 'SHORT'
                    result['entry_price']   = entry_price
                    result['sl_price']      = sl_price
                    result['tp_price']      = tp_price
                    result['stop_distance'] = stop_distance
                    result['entry_time']    = bar_time
                    return result

        return None  # No breakout triggered today

    def _simulate_trade_15m(
        self,
        bars,
        entry_price,
        sl_price,
        tp_price,
        direction,
        entry_bar_time,
    ):
        """
        Simulate a trade bar-by-bar on 15-min data.

        On the entry bar, we assume fill at entry_price (limit/stop order
        filled when price touches the level). We then check SL/TP/time
        exit on every subsequent bar.

        Priority on any bar: SL > TP > Time exit > EOD
        (Conservative: if a bar hits both SL and TP, SL wins.)

        Returns:
            dict with exit_price, exit_time, exit_reason, r_achieved
        """
        time_exit_hour   = self.config['time_exit_hour']
        time_exit_minute = self.config['time_exit_minute']

        r_distance = abs(entry_price - sl_price)

        for _, bar in bars.iterrows():
            high  = bar['High']
            low   = bar['Low']
            close = bar['Close']
            t     = bar['Time']

            bar_minutes  = t.hour * 60 + t.minute
            exit_minutes = time_exit_hour * 60 + time_exit_minute

            if direction == 'LONG':
                # SL check (priority)
                if low <= sl_price:
                    r = (sl_price - entry_price) / r_distance  # negative
                    return {
                        'exit_price':  sl_price,
                        'exit_time':   t,
                        'exit_reason': 'SL_HIT',
                        'r_achieved':  round(r, 4),
                    }
                # TP check
                if high >= tp_price:
                    r = (tp_price - entry_price) / r_distance  # positive
                    return {
                        'exit_price':  tp_price,
                        'exit_time':   t,
                        'exit_reason': 'TP_HIT',
                        'r_achieved':  round(r, 4),
                    }
                # Time exit
                if bar_minutes >= exit_minutes:
                    r = (close - entry_price) / r_distance
                    return {
                        'exit_price':  close,
                        'exit_time':   t,
                        'exit_reason': 'TIME_EXIT',
                        'r_achieved':  round(r, 4),
                    }

            else:  # SHORT
                # SL check (priority)
                if high >= sl_price:
                    r = (entry_price - sl_price) / r_distance  # negative
                    return {
                        'exit_price':  sl_price,
                        'exit_time':   t,
                        'exit_reason': 'SL_HIT',
                        'r_achieved':  round(r, 4),
                    }
                # TP check
                if low <= tp_price:
                    r = (entry_price - tp_price) / r_distance  # positive
                    return {
                        'exit_price':  tp_price,
                        'exit_time':   t,
                        'exit_reason': 'TP_HIT',
                        'r_achieved':  round(r, 4),
                    }
                # Time exit
                if bar_minutes >= exit_minutes:
                    r = (entry_price - close) / r_distance
                    return {
                        'exit_price':  close,
                        'exit_time':   t,
                        'exit_reason': 'TIME_EXIT',
                        'r_achieved':  round(r, 4),
                    }

        # Reached end of available bars without exit (shouldn't happen
        # if data runs to 20:00 but handle gracefully)
        last_bar = bars.iloc[-1]
        r = (last_bar['Close'] - entry_price) / r_distance if direction == 'LONG' \
            else (entry_price - last_bar['Close']) / r_distance
        return {
            'exit_price':  last_bar['Close'],
            'exit_time':   last_bar['Time'],
            'exit_reason': 'EOD_EXIT',
            'r_achieved':  round(r, 4),
        }

    # ------------------------------------------------------------------
    # Compatibility shim (BaseStrategy abstract methods)
    # ------------------------------------------------------------------

    def setup_conditions(self, row):
        """Not used - ORB overrides run() directly."""
        raise NotImplementedError("Use run() not setup_conditions()")

    def get_direction(self, row):
        raise NotImplementedError("Use run() not get_direction()")

    def get_entry_price(self, row):
        raise NotImplementedError("Use run() not get_entry_price()")

    def get_sl_tp(self, row, entry_price, direction):
        raise NotImplementedError("Use run() not get_sl_tp()")