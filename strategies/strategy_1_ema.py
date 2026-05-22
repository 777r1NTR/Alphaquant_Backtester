"""
Strategy #1: EMA Momentum

Logic:
    LONG:  open > EMA(50) AND yesterday was GREEN → limit buy at entry_level
    SHORT: open < EMA(50) AND yesterday was RED   → limit sell at entry_level

    EMA calculated on FULL dataset before regime filtering.
    Entry via limit order — only fills if price retraces to level.
"""

import pandas as pd
import numpy as np
from strategies.base_strategy import BaseStrategy
from framework.indicators import add_daily_indicators


class Strategy1_EMA(BaseStrategy):

    def __init__(self, config):
        super().__init__("EMA Momentum", config)

        self.ema_period     = config.get('ema_period',     50)
        self.atr_period     = config.get('atr_period',     14)
        self.atr_multiplier = config.get('atr_multiplier', 0.5)
        self.tp_multiplier  = config.get('tp_multiplier',  1.5)
        self.entry_level    = config.get('entry_level',    'prev_daily_close')

        config.setdefault('entry_time',       '14:00:00')
        config.setdefault('entry_time_end',   '16:00:00')
        config.setdefault('entry_buffer_pct', 0.0)
        config.setdefault('order_type',       'limit')

    def setup_conditions(self, row):
        if pd.isna(row.get('atr')) or pd.isna(row.get('prev_is_green')):
            return False
        if row['bias'] == 'BULLISH' and row['prev_is_green']:
            return True
        if row['bias'] == 'BEARISH' and row['prev_is_red']:
            return True
        return False

    def get_direction(self, row):
        return 'LONG' if row['bias'] == 'BULLISH' else 'SHORT'

    def get_entry_price(self, row):
        options = {
            'prev_daily_close': row.get('prev_close'),
            'prev_daily_open':  row.get('prev_open'),
            'prev_day_high':    row.get('prev_high'),
            'prev_day_low':     row.get('prev_low'),
            'daily_open':       row.get('Open'),
            'ema':              row.get('ema'),
            'combined_center':  (row.get('prev_close', 0) + row.get('prev_open', 0)) / 2,
            'asia_high':        row.get('asia_high'),
            'asia_low':         row.get('asia_low'),
            'london_high':      row.get('london_high'),
            'london_low':       row.get('london_low'),
        }
        price = options.get(self.entry_level)
        if price is None or (isinstance(price, float) and np.isnan(price)):
            return row.get('prev_close', row['Open'])
        return float(price)

    def get_sl_tp(self, row, entry_price, direction):
        atr = row['atr']
        if direction == 'LONG':
            sl = entry_price - (atr * self.atr_multiplier)
            tp = entry_price + (abs(entry_price - sl) * self.tp_multiplier)
        else:
            sl = entry_price + (atr * self.atr_multiplier)
            tp = entry_price - (abs(sl - entry_price) * self.tp_multiplier)
        return sl, tp

    def run(self, data):
        """
        data: full hourly DataFrame (unfiltered).
              Indicators calculated here on full history.
              Regime filtering applied after.
        """
        print(f"\n🎯 Running {self.name}...")

        # ── Calculate indicators on FULL data ─────────────────────────
        # This ensures EMA has proper warmup from day 1 of the dataset,
        # not from the start of the selected regime.
        daily_full = add_daily_indicators(
            data,
            ema_period=self.ema_period,
            atr_period=self.atr_period,
        )

        # ── Apply regime filter ───────────────────────────────────────
        # Use regime_start/end from config if available (passed by Streamlit).
        # Otherwise fall back to data date range.
        regime_start = self.config.get('regime_start')
        regime_end   = self.config.get('regime_end')

        if regime_start and regime_end:
            start = pd.to_datetime(regime_start).date()
            end   = pd.to_datetime(regime_end).date()
        else:
            start = data['Date'].min()
            end   = data['Date'].max()

        daily = daily_full[
            (daily_full['Date'] >= start) &
            (daily_full['Date'] <= end)
        ].copy().reset_index(drop=True)

        print(f"   Full history: {len(daily_full)} days | "
              f"Regime: {len(daily)} days | "
              f"Level: {self.entry_level} | "
              f"Window: {self.config['entry_time']}–{self.config['entry_time_end']} | "
              f"EMA({self.ema_period}) ATR({self.atr_period})")

        self.trades       = []
        self.equity_curve = [{'date': 'Start', 'equity': self.equity}]

        for _, row in daily.iterrows():
            if not self.setup_conditions(row):
                continue

            direction   = self.get_direction(row)
            entry_price = self.get_entry_price(row)

            if entry_price is None or pd.isna(entry_price) or pd.isna(row['atr']):
                continue

            sl_price, tp_price = self.get_sl_tp(row, entry_price, direction)

            result = self.simulate_trade(
                row['Date'], entry_price, sl_price, tp_price,
                direction, data
            )

            if not result:
                continue

            pnl_points  = (result['exit_price'] - entry_price) if direction == 'LONG' \
                          else (entry_price - result['exit_price'])
            sl_dist     = abs(entry_price - sl_price)
            risk_amt    = self.equity * self.risk_per_trade
            pos_size    = risk_amt / sl_dist if sl_dist > 0 else 0
            pnl_dollars = pnl_points * pos_size
            r_achieved  = pnl_points / sl_dist if sl_dist > 0 else 0

            self.equity += pnl_dollars

            self.record_trade({
                'date':              row['Date'],
                'direction':         direction,
                'entry_level_used':  self.entry_level,
                'entry_price':       entry_price,
                'sl_price':          sl_price,
                'tp_price':          tp_price,
                'exit_price':        result['exit_price'],
                'exit_time':         result['exit_time'],
                'exit_reason':       result['exit_reason'],
                'entry_time_actual': result.get('entry_time_actual'),
                'pnl_points':        pnl_points,
                'pnl_dollars':       pnl_dollars,
                'r_achieved':        r_achieved,
                'equity':            self.equity,
            })

        print(f"   ✅ {len(self.trades)} trades executed")
        return self.get_results()