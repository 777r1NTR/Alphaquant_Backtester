"""
Base Strategy Class

Limit order fill logic:
    LONG  limit at X: price must start ABOVE X, fill when LOW  <= X
    SHORT limit at X: price must start BELOW X, fill when HIGH >= X
    If price already through level at window open → no fill (missed it)

    limit_aggressive: fill even if already through level

    stop:
        LONG  stop: fill when HIGH >= X
        SHORT stop: fill when LOW  <= X

    market: fill at first bar open after entry_time

Same-candle fill/exit guard:
    On the bar where fill occurs, we can only exit in the direction
    consistent with how the candle moved AFTER the fill point.

    SHORT filled when HIGH >= entry (price came up to us):
        - Green candle (close > open): price went UP after fill
          → only SL (above entry) possible on this bar, not TP
        - Red candle (close < open): price came up to entry then fell
          → TP possible on this bar

    LONG filled when LOW <= entry (price came down to us):
        - Red candle (close < open): price went DOWN after fill
          → only SL (below entry) possible on this bar, not TP
        - Green candle (close > open): price came down to entry then rose
          → TP possible on this bar
"""

import pandas as pd
import numpy as np


class BaseStrategy:

    def __init__(self, name, config):
        self.name           = name
        self.config         = config
        self.trades         = []
        self.equity_curve   = []
        self.equity         = config.get('initial_capital', 10000)
        self.risk_per_trade = config.get('risk_per_trade', 0.01)

    def setup_conditions(self, row):
        raise NotImplementedError

    def get_direction(self, row):
        raise NotImplementedError

    def get_entry_price(self, row):
        raise NotImplementedError

    def get_sl_tp(self, row, entry_price, direction):
        raise NotImplementedError

    def simulate_trade(self, date, entry_price, sl_price, tp_price,
                       direction, hourly_data):

        order_type     = self.config.get('order_type',       'limit')
        time_exit_hour = self.config.get('time_exit_hour',   20)

        entry_start_str = self.config.get('entry_time',     '14:00:00')
        entry_end_str   = self.config.get('entry_time_end', entry_start_str)
        entry_start     = pd.to_datetime(f"{date} {entry_start_str}")
        entry_end       = pd.to_datetime(f"{date} {entry_end_str}")

        day_data     = hourly_data[hourly_data['Date'] == date].copy()
        session_bars = day_data[day_data['Time'] >= entry_start]

        if len(session_bars) == 0:
            return None

        filled            = False
        entry_time_actual = None
        first_open        = session_bars.iloc[0]['Open']

        for idx, bar in session_bars.iterrows():
            high  = bar['High']
            low   = bar['Low']
            close = bar['Close']
            open_ = bar['Open']
            t     = bar['Time']

            # ── Before fill ───────────────────────────────────────────
            if not filled:
                if t > entry_end:
                    return None
                if t.hour >= time_exit_hour:
                    return None

                if order_type == 'market':
                    filled = True
                    entry_time_actual = t

                elif order_type == 'limit':
                    if direction == 'LONG':
                        if first_open <= entry_price:
                            return None
                        if low <= entry_price:
                            filled = True
                            entry_time_actual = t
                    else:  # SHORT
                        if first_open >= entry_price:
                            return None
                        if high >= entry_price:
                            filled = True
                            entry_time_actual = t

                elif order_type == 'limit_aggressive':
                    if direction == 'LONG':
                        if first_open <= entry_price or low <= entry_price:
                            filled = True
                            entry_time_actual = t
                    else:
                        if first_open >= entry_price or high >= entry_price:
                            filled = True
                            entry_time_actual = t

                elif order_type == 'stop':
                    if direction == 'LONG' and high >= entry_price:
                        filled = True
                        entry_time_actual = t
                    elif direction == 'SHORT' and low <= entry_price:
                        filled = True
                        entry_time_actual = t

                if not filled:
                    continue

            # ── Filled: same-candle direction guard ───────────────────
            # On the fill bar, only allow exits consistent with candle
            # direction AFTER the fill point.
            is_fill_bar    = (t == entry_time_actual)
            candle_is_green = close > open_   # price ended above open
            candle_is_red   = close < open_

            if direction == 'LONG':
                # Filled when price came DOWN to our level (low <= entry)
                # Red candle: price continued down after fill → SL possible, TP blocked
                # Green candle: price came down then recovered → TP possible
                sl_blocked = False
                tp_blocked = is_fill_bar and candle_is_red  # went down, can't reach TP above

                if not sl_blocked and low <= sl_price:
                    return {'exit_price': sl_price, 'exit_time': t,
                            'exit_reason': 'SL_HIT',
                            'entry_time_actual': entry_time_actual}
                if not tp_blocked and high >= tp_price:
                    return {'exit_price': tp_price, 'exit_time': t,
                            'exit_reason': 'TP_HIT',
                            'entry_time_actual': entry_time_actual}

            else:  # SHORT
                # Filled when price came UP to our level (high >= entry)
                # Green candle: price continued up after fill → SL possible, TP blocked
                # Red candle: price came up then fell → TP possible
                sl_blocked = False
                tp_blocked = is_fill_bar and candle_is_green  # went up, can't reach TP below

                if not sl_blocked and high >= sl_price:
                    return {'exit_price': sl_price, 'exit_time': t,
                            'exit_reason': 'SL_HIT',
                            'entry_time_actual': entry_time_actual}
                if not tp_blocked and low <= tp_price:
                    return {'exit_price': tp_price, 'exit_time': t,
                            'exit_reason': 'TP_HIT',
                            'entry_time_actual': entry_time_actual}

            if t.hour >= time_exit_hour:
                return {'exit_price': close, 'exit_time': t,
                        'exit_reason': 'TIME_EXIT',
                        'entry_time_actual': entry_time_actual}

        if not filled:
            return None

        last = session_bars.iloc[-1]
        return {'exit_price': last['Close'], 'exit_time': last['Time'],
                'exit_reason': 'EOD_EXIT',
                'entry_time_actual': entry_time_actual}

    def record_trade(self, trade_data):
        self.trades.append(trade_data)
        self.equity = trade_data['equity']
        self.equity_curve.append({
            'date':   trade_data['date'],
            'equity': trade_data['equity'],
        })

    def get_results(self):
        trades_df = pd.DataFrame(self.trades)       if self.trades       else pd.DataFrame()
        equity_df = pd.DataFrame(self.equity_curve) if self.equity_curve else pd.DataFrame()
        return trades_df, equity_df