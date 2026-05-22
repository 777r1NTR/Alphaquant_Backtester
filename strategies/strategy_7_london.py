"""
Strategy #7: London Breakout Fade
Fade aggressive London breakouts when NY doesn't confirm
"""

import pandas as pd
import numpy as np
from strategies.base_strategy import BaseStrategy


class Strategy7_London(BaseStrategy):

    def __init__(self, config):
        super().__init__("London Breakout Fade", config)

        self.asia_range_min      = config.get('asia_range_min',      75)
        self.asia_range_max      = config.get('asia_range_max',      450)
        self.london_breakout_min = config.get('london_breakout_min', 35)
        self.tp_multiplier       = config.get('tp_multiplier',       1.5)
        self.entry_level         = config.get('entry_level',         'asia_high')
        self.use_asia_target     = config.get('use_asia_target',     True)

        config.setdefault('order_type',     'limit')
        config.setdefault('entry_time',     '15:00:00')
        config.setdefault('time_exit_hour', 20)

    def extract_sessions(self, data):
        sessions = []

        for date in data['Date'].unique():
            day_data = data[data['Date'] == date].copy()

            asia   = day_data[day_data['Time'].dt.hour.between(0,  6)]
            london = day_data[day_data['Time'].dt.hour.between(7, 11)]

            if len(asia) == 0 or len(london) == 0:
                continue

            asia_high   = asia['High'].max()
            asia_low    = asia['Low'].min()
            asia_range  = asia_high - asia_low
            london_high = london['High'].max()
            london_low  = london['Low'].min()
            london_breakout = london_high - asia_high

            ny_first_2h = day_data[
                day_data['Time'].dt.hour.between(12, 13)
            ]
            ny_confirmed = (
                len(ny_first_2h) > 0 and
                ny_first_2h['High'].max() > london_high
            )

            sessions.append({
                'Date':             date,
                'asia_high':        asia_high,
                'asia_low':         asia_low,
                'asia_range':       asia_range,
                'london_high':      london_high,
                'london_low':       london_low,
                'london_breakout':  london_breakout,
                'ny_confirmed':     ny_confirmed,
            })

        return pd.DataFrame(sessions)

    def setup_conditions(self, row):
        if not (self.asia_range_min <= row['asia_range'] <= self.asia_range_max):
            return False
        if row['london_breakout'] < self.london_breakout_min:
            return False
        if row['ny_confirmed']:
            return False
        return True

    def get_direction(self, row):
        return 'SHORT'

    def get_entry_price(self, row):
        options = {
            'asia_high':       row['asia_high'],
            'london_high':     row['london_high'],
            'combined_center': (row['asia_high'] + row['asia_low']) / 2,
        }
        return options.get(self.entry_level, row['asia_high'])

    def get_sl_tp(self, row, entry_price, direction):
        sl_price    = row['london_high']
        sl_distance = sl_price - entry_price

        if sl_distance <= 0:
            return None, None

        tp_price = row['asia_low'] if self.use_asia_target \
                   else entry_price - (self.tp_multiplier * sl_distance)

        return sl_price, tp_price

    def run(self, data):
        print(f"\n🎯 Running {self.name}...")

        sessions_df = self.extract_sessions(data)

        # ── Regime filter ──────────────────────────────────────────────
        # Apply after building sessions so indicators have full history
        regime_start = self.config.get('regime_start')
        regime_end   = self.config.get('regime_end')
        if regime_start and regime_end:
            start = pd.to_datetime(regime_start).date()
            end   = pd.to_datetime(regime_end).date()
            sessions_df = sessions_df[
                (sessions_df['Date'] >= start) &
                (sessions_df['Date'] <= end)
            ].copy().reset_index(drop=True)

        print(f"   {len(sessions_df)} trading days in regime | "
              f"Asia range: {self.asia_range_min}–{self.asia_range_max} | "
              f"London breakout min: {self.london_breakout_min}")

        self.trades       = []
        self.equity_curve = [{'date': 'Start', 'equity': self.equity}]

        for _, row in sessions_df.iterrows():
            if not self.setup_conditions(row):
                continue

            direction   = self.get_direction(row)
            entry_price = self.get_entry_price(row)

            if pd.isna(entry_price):
                continue

            sl_price, tp_price = self.get_sl_tp(row, entry_price, direction)
            if sl_price is None or tp_price is None:
                continue

            result = self.simulate_trade(
                row['Date'], entry_price, sl_price, tp_price,
                direction, data
            )

            if not result:
                continue

            pnl_points    = entry_price - result['exit_price']
            sl_distance   = sl_price - entry_price
            risk_amount   = self.equity * self.risk_per_trade
            position_size = risk_amount / sl_distance if sl_distance > 0 else 0
            pnl_dollars   = pnl_points * position_size
            r_achieved    = pnl_points / sl_distance if sl_distance > 0 else 0

            self.equity += pnl_dollars

            self.record_trade({
                'date':             row['Date'],
                'direction':        direction,
                'asia_range':       row['asia_range'],
                'london_breakout':  row['london_breakout'],
                'entry_price':      entry_price,
                'sl_price':         sl_price,
                'tp_price':         tp_price,
                'exit_price':       result['exit_price'],
                'exit_time':        result['exit_time'],
                'exit_reason':      result['exit_reason'],
                'entry_time_actual': result.get('entry_time_actual'),
                'pnl_points':       pnl_points,
                'pnl_dollars':      pnl_dollars,
                'r_achieved':       r_achieved,
                'equity':           self.equity,
            })

        print(f"   ✅ {len(self.trades)} trades executed")
        return self.get_results()