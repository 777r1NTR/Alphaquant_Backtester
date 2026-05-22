"""
Strategy #5: First Hour Reversal
Fade extreme first-hour NY moves
ENHANCED: Multiple entry level options
"""

import pandas as pd
import numpy as np
from strategies.base_strategy import BaseStrategy

class Strategy5_FirstHour(BaseStrategy):
    """First hour reversal fade strategy"""
    
    def __init__(self, config):
        super().__init__("First Hour Reversal", config)
        
        # Strategy settings
        self.first_hour_threshold = config.get('first_hour_threshold', 25)
        self.atr_period = config.get('atr_period', 14)
        self.tp_multiplier = config.get('tp_multiplier', 1.5)
        
        # ENHANCED: Multiple entry options
        self.entry_level = config.get('entry_level', 'combined_center')
    
    def extract_sessions(self, data):
        """Extract sessions and first hour data"""
        sessions = []
        
        for date in data['Date'].unique():
            day_data = data[data['Date'] == date].copy()
            
            # Asia: 00:00-07:00
            asia = day_data[(day_data['Time'].dt.hour >= 0) & (day_data['Time'].dt.hour < 7)]
            # London: 07:00-12:00
            london = day_data[(day_data['Time'].dt.hour >= 7) & (day_data['Time'].dt.hour < 12)]
            # First hour of NY: 12:00-13:00
            first_hour = day_data[(day_data['Time'].dt.hour >= 12) & (day_data['Time'].dt.hour < 13)]
            
            if len(asia) == 0 or len(london) == 0 or len(first_hour) == 0:
                continue
            
            # Combined range
            asia_high = asia['High'].max()
            asia_low = asia['Low'].min()
            london_high = london['High'].max()
            london_low = london['Low'].min()
            
            combined_high = max(asia_high, london_high)
            combined_low = min(asia_low, london_low)
            combined_center = (combined_high + combined_low) / 2
            
            # First hour metrics
            first_hour_open = first_hour['Open'].iloc[0]
            first_hour_high = first_hour['High'].max()
            first_hour_low = first_hour['Low'].min()
            first_hour_close = first_hour['Close'].iloc[-1]
            first_hour_move = first_hour_close - first_hour_open
            first_hour_direction = 'UP' if first_hour_move > 0 else 'DOWN'
            
            # Rejection check
            closed_inside_combined = (
                first_hour_close >= combined_low and 
                first_hour_close <= combined_high
            )
            
            # Daily candle
            daily_open = day_data['Open'].iloc[0]
            daily_high = day_data['High'].max()
            daily_low = day_data['Low'].min()
            daily_close = day_data['Close'].iloc[-1]
            
            # Previous day data
            prev_date = data[data['Date'] < date]['Date'].max() if len(data[data['Date'] < date]) > 0 else None
            if prev_date is not None:
                prev_day = data[data['Date'] == prev_date]
                prev_high = prev_day['High'].max()
                prev_low = prev_day['Low'].min()
                prev_close = prev_day['Close'].iloc[-1]
                prev_open = prev_day['Open'].iloc[0]
            else:
                prev_high = prev_low = prev_close = prev_open = np.nan
            
            sessions.append({
                'Date': date,
                'combined_high': combined_high,
                'combined_low': combined_low,
                'combined_center': combined_center,
                'asia_high': asia_high,
                'asia_low': asia_low,
                'london_high': london_high,
                'london_low': london_low,
                'first_hour_open': first_hour_open,
                'first_hour_high': first_hour_high,
                'first_hour_low': first_hour_low,
                'first_hour_close': first_hour_close,
                'first_hour_move': first_hour_move,
                'first_hour_direction': first_hour_direction,
                'closed_inside_combined': closed_inside_combined,
                'daily_open': daily_open,
                'daily_high': daily_high,
                'daily_low': daily_low,
                'daily_close': daily_close,
                'prev_high': prev_high,
                'prev_low': prev_low,
                'prev_close': prev_close,
                'prev_open': prev_open
            })
        
        sessions_df = pd.DataFrame(sessions)
        
        # Calculate ATR
        high = sessions_df['daily_high']
        low = sessions_df['daily_low']
        close = sessions_df['daily_close']
        
        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        sessions_df['atr'] = tr.ewm(alpha=1/self.atr_period, adjust=False).mean()
        
        return sessions_df
    
    def setup_conditions(self, row):
        """Check if first hour extreme setup exists"""
        # First hour must be extreme
        if abs(row['first_hour_move']) < self.first_hour_threshold:
            return False
        
        # Optional: Require rejection (uncomment to enable)
        # if not row['closed_inside_combined']:
        #     return False
        
        return True
    
    def get_direction(self, row):
        """Fade the first hour move"""
        if row['first_hour_direction'] == 'UP':
            return 'SHORT'
        else:
            return 'LONG'
    
    def get_entry_price(self, row):
        """
        ENHANCED: Multiple entry level options
        
        Available levels:
        - combined_center: Midpoint of Asia+London range
        - first_hour_close: First hour close price
        - first_hour_high: First hour high (for shorts)
        - first_hour_low: First hour low (for longs)
        - asia_high: Asia session high
        - asia_low: Asia session low
        - london_high: London session high
        - london_low: London session low
        - prev_close: Yesterday's close
        - prev_high: Yesterday's high
        - prev_low: Yesterday's low
        - daily_open: Today's open
        """
        level_map = {
            'combined_center': row['combined_center'],
            'first_hour_close': row['first_hour_close'],
            'first_hour_high': row['first_hour_high'],
            'first_hour_low': row['first_hour_low'],
            'asia_high': row['asia_high'],
            'asia_low': row['asia_low'],
            'london_high': row['london_high'],
            'london_low': row['london_low'],
            'prev_close': row['prev_close'],
            'prev_high': row['prev_high'],
            'prev_low': row['prev_low'],
            'daily_open': row['daily_open']
        }
        
        return level_map.get(self.entry_level, row['combined_center'])
    
    def get_sl_tp(self, row, entry_price, direction):
        """Calculate SL and TP - Stop at first hour extreme"""
        if direction == 'LONG':
            sl_price = row['first_hour_low']
        else:
            sl_price = row['first_hour_high']
        
        sl_distance = abs(entry_price - sl_price)
        
        if sl_distance <= 0:
            return None, None
        
        if direction == 'LONG':
            tp_price = entry_price + (self.tp_multiplier * sl_distance)
        else:
            tp_price = entry_price - (self.tp_multiplier * sl_distance)
        
        return sl_price, tp_price
    
    def run(self, data):
        """Execute strategy"""
        print(f"\n🎯 Running {self.name}...")
        
        # Extract sessions
        print("   Extracting first hour data...")
        sessions_df = self.extract_sessions(data)

        
        
        print(f"   Found {len(sessions_df)} trading days")
        print(f"   Entry level: {self.entry_level}")
        print(f"   First hour threshold: {self.first_hour_threshold}pts")
        
        # Reset
        self.trades = []
        self.equity_curve = [{'date': 'Start', 'equity': self.equity}]
        
        for idx, row in sessions_df.iterrows():
            if not self.setup_conditions(row):
                continue
            
            direction = self.get_direction(row)
            entry_price = self.get_entry_price(row)
            
            if pd.isna(entry_price):
                continue
            
            sl_price, tp_price = self.get_sl_tp(row, entry_price, direction)
            
            if sl_price is None or tp_price is None:
                continue
            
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
                'first_hour_move': row['first_hour_move'],
                'first_hour_direction': row['first_hour_direction'],
                'closed_inside': row['closed_inside_combined'],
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