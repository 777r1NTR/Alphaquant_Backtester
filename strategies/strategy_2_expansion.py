"""
Strategy #2: Expansion-Contraction Reversal
Fade 2-day expansions after exhaustion
"""

import pandas as pd
import numpy as np
from strategies.base_strategy import BaseStrategy

class Strategy2_Expansion(BaseStrategy):
    """Expansion-contraction fade strategy"""
    
    def __init__(self, config):
        super().__init__("Expansion Fade", config)
        
        # Strategy settings
        self.expansion_threshold = config.get('expansion_threshold', 1.0)
        self.exhaustion_threshold = config.get('exhaustion_threshold', 0.5)
        self.atr_period = config.get('atr_period', 14)
        self.atr_multiplier = config.get('atr_multiplier', 0.5)
        self.tp_multiplier = config.get('tp_multiplier', 1.5)
        self.entry_level = config.get('entry_level', 'current_price')
        self.entry_check_hour = config.get('entry_check_hour', 15)
    
    def calculate_metrics(self, data):
        """Calculate daily metrics and expansion/exhaustion"""
        
        # Daily candles
        daily = data.groupby('Date').agg({
            'Open': 'first',
            'High': 'max',
            'Low': 'min',
            'Close': 'last'
        }).reset_index()
        
        daily['range'] = daily['High'] - daily['Low']
        daily['direction'] = np.where(daily['Close'] > daily['Open'], 'UP', 'DOWN')
        
        # ATR
        high = daily['High']
        low = daily['Low']
        close = daily['Close']
        
        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        daily['atr'] = tr.ewm(alpha=1/self.atr_period, adjust=False).mean()
        
        # Previous day
        daily['prev_range'] = daily['range'].shift(1)
        daily['prev_atr'] = daily['atr'].shift(1)
        daily['prev_direction'] = daily['direction'].shift(1)
        
        # Expansion check
        daily['was_expansion'] = daily['prev_range'] >= (daily['prev_atr'] * self.expansion_threshold)
        
        # Get price at check hour and range by then
        daily['price_at_check'] = daily['Date'].apply(
            lambda d: self._get_price_at_hour(data, d, self.entry_check_hour)
        )
        daily['range_by_check'] = daily['Date'].apply(
            lambda d: self._get_range_by_hour(data, d, self.entry_check_hour)
        )
        
        # Today's direction at check hour
        daily['today_direction'] = np.where(
            daily['price_at_check'] > daily['Open'], 'UP', 'DOWN'
        )
        
        # Exhaustion check
        daily['is_exhausted'] = daily['range_by_check'] >= (daily['atr'] * self.exhaustion_threshold)
        
        # Continuation check
        daily['is_continuation'] = daily['prev_direction'] == daily['today_direction']
        
        return daily
    
    def _get_price_at_hour(self, data, date, hour):
        """Get price at specific hour"""
        mask = (data['Date'] == date) & (data['Time'].dt.hour == hour)
        if mask.sum() > 0:
            return data[mask]['Close'].iloc[0]
        return np.nan
    
    def _get_range_by_hour(self, data, date, hour):
        """Get range up to specific hour"""
        mask = (data['Date'] == date) & (data['Time'].dt.hour <= hour)
        if mask.sum() > 0:
            subset = data[mask]
            return subset['High'].max() - subset['Low'].min()
        return 0
    
    def setup_conditions(self, row):
        """Check if expansion-exhaustion setup exists"""
        if pd.isna(row['prev_atr']):
            return False
        
        # Yesterday was expansion
        if not row['was_expansion']:
            return False
        
        # Today exhausted by check hour
        if not row['is_exhausted']:
            return False
        
        # Today continuing yesterday's direction
        if not row['is_continuation']:
            return False
        
        return True
    
    def get_direction(self, row):
        """Fade the continuation"""
        if row['prev_direction'] == 'UP':
            return 'SHORT'
        else:
            return 'LONG'
    
    def get_entry_price(self, row):
        """Entry price"""
        level_map = {
            'current_price': row['price_at_check'],
            'daily_open': row['Open']
        }
        return level_map.get(self.entry_level, row['price_at_check'])
    
    def get_sl_tp(self, row, entry_price, direction):
        """Calculate SL and TP"""
        atr = row['atr']
        
        if direction == 'LONG':
            sl_price = entry_price - (atr * self.atr_multiplier)
            sl_distance = entry_price - sl_price
            tp_price = entry_price + (self.tp_multiplier * sl_distance)
        else:
            sl_price = entry_price + (atr * self.atr_multiplier)
            sl_distance = sl_price - entry_price
            tp_price = entry_price - (self.tp_multiplier * sl_distance)
        
        return sl_price, tp_price
    
    def run(self, data):
        """Execute strategy"""
        print(f"\n🎯 Running {self.name}...")
        
        # Calculate metrics
        print("   Calculating expansion/exhaustion metrics...")
        daily_data = self.calculate_metrics(data)
        
# ── Regime filter ──────────────────────────────────────────────────
        regime_start = self.config.get('regime_start')
        regime_end   = self.config.get('regime_end')
        if regime_start and regime_end:
            start = pd.to_datetime(regime_start).date()
            end   = pd.to_datetime(regime_end).date()
            daily_data = daily_data[
                (daily_data['Date'] >= start) &
                (daily_data['Date'] <= end)
            ].copy().reset_index(drop=True)

        print(f"   Found {len(daily_data)} trading days")
        print(f"   Expansion threshold: {self.expansion_threshold}× ATR")
        print(f"   Exhaustion threshold: {self.exhaustion_threshold}× ATR by {self.entry_check_hour}:00")
        
        # Reset
        self.trades = []
        self.equity_curve = [{'date': 'Start', 'equity': self.equity}]
        
        for idx, row in daily_data.iterrows():
            if not self.setup_conditions(row):
                continue
            
            direction = self.get_direction(row)
            entry_price = self.get_entry_price(row)
            
            if pd.isna(entry_price) or pd.isna(row['atr']):
                continue
            
            sl_price, tp_price = self.get_sl_tp(row, entry_price, direction)
            
            # Simulate
            result = self.simulate_trade(
                row['Date'], 
                entry_price, 
                sl_price, 
                tp_price, 
                direction, 
                data
            )
            
            if not result:
                continue
            
            # P&L
            if direction == 'LONG':
                pnl_points = result['exit_price'] - entry_price
            else:
                pnl_points = entry_price - result['exit_price']
            
            sl_distance = abs(entry_price - sl_price)
            risk_amount = self.equity * self.risk_per_trade
            position_size = risk_amount / sl_distance
            pnl_dollars = pnl_points * position_size
            
            self.equity += pnl_dollars
            r_achieved = pnl_points / sl_distance
            
            self.record_trade({
                'date': row['Date'],
                'direction': direction,
                'prev_range': row['prev_range'],
                'expansion_ratio': row['prev_range'] / row['prev_atr'],
                'range_by_check': row['range_by_check'],
                'exhaustion_ratio': row['range_by_check'] / row['atr'],
                'entry_price': entry_price,
                'sl_price': sl_price,
                'tp_price': tp_price,
                'exit_price': result['exit_price'],
                'exit_time': result['exit_time'],
                'exit_reason': result['exit_reason'],
                'pnl_points': pnl_points,
                'pnl_dollars': pnl_dollars,
                'r_achieved': r_achieved,
                'equity': self.equity
            })
        
        print(f"   ✅ Complete! {len(self.trades)} trades executed")
        
        return self.get_results()