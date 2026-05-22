"""
Strategy #3: Asia-London Fade
Fade the weaker session when they conflict
ENHANCED: Multiple entry level options
"""

import pandas as pd
import numpy as np
from strategies.base_strategy import BaseStrategy

class Strategy3_AsiaLondon(BaseStrategy):
    """Asia-London conflict fade strategy"""
    
    def __init__(self, config):
        super().__init__("Asia-London Fade", config)
        
        # Strategy settings
        self.asia_min_move = config.get('asia_min_move', 20)
        self.london_min_move = config.get('london_min_move', 15)
        self.atr_period = config.get('atr_period', 14)
        self.atr_multiplier = config.get('atr_multiplier', 0.5)
        self.tp_multiplier = config.get('tp_multiplier', 1.5)
        
        # ENHANCED: Multiple entry options
        self.entry_level = config.get('entry_level', 'combined_center')
    
    def extract_sessions(self, data):
        """Extract Asia and London sessions with directional moves"""
        sessions = []
        
        for date in data['Date'].unique():
            day_data = data[data['Date'] == date].copy()
            
            # Asia: 00:00-07:00
            asia = day_data[(day_data['Time'].dt.hour >= 0) & (day_data['Time'].dt.hour < 7)]
            # London: 07:00-12:00
            london = day_data[(day_data['Time'].dt.hour >= 7) & (day_data['Time'].dt.hour < 12)]
            
            if len(asia) == 0 or len(london) == 0:
                continue
            
            # Asia metrics
            asia_open = asia['Open'].iloc[0]
            asia_close = asia['Close'].iloc[-1]
            asia_high = asia['High'].max()
            asia_low = asia['Low'].min()
            asia_move = asia_close - asia_open
            asia_direction = 'UP' if asia_move > 0 else 'DOWN'
            
            # London metrics
            london_open = london['Open'].iloc[0]
            london_close = london['Close'].iloc[-1]
            london_high = london['High'].max()
            london_low = london['Low'].min()
            london_move = london_close - london_open
            london_direction = 'UP' if london_move > 0 else 'DOWN'
            
            # Combined range
            combined_high = max(asia_high, london_high)
            combined_low = min(asia_low, london_low)
            combined_center = (combined_high + combined_low) / 2
            
            # Conflict detection
            is_conflict = (
                (asia_direction == 'UP' and london_direction == 'DOWN') or
                (asia_direction == 'DOWN' and london_direction == 'UP')
            )
            
            # Daily candle
            daily_open = day_data['Open'].iloc[0]
            daily_close = day_data['Close'].iloc[-1]
            daily_high = day_data['High'].max()
            daily_low = day_data['Low'].min()
            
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
                'asia_open': asia_open,
                'asia_close': asia_close,
                'asia_high': asia_high,
                'asia_low': asia_low,
                'asia_move': asia_move,
                'asia_direction': asia_direction,
                'london_open': london_open,
                'london_close': london_close,
                'london_high': london_high,
                'london_low': london_low,
                'london_move': london_move,
                'london_direction': london_direction,
                'is_conflict': is_conflict,
                'combined_high': combined_high,
                'combined_low': combined_low,
                'combined_center': combined_center,
                'daily_open': daily_open,
                'daily_close': daily_close,
                'daily_high': daily_high,
                'daily_low': daily_low,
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
        """Check if Asia-London conflict setup exists"""
        # Asia significant move
        if abs(row['asia_move']) < self.asia_min_move:
            return False
        
        # London significant move
        if abs(row['london_move']) < self.london_min_move:
            return False
        
        # Sessions conflict
        if not row['is_conflict']:
            return False
        
        return True
    
    def get_direction(self, row):
        """Fade London, trade with Asia's bias"""
        if row['asia_direction'] == 'UP':
            return 'LONG'
        else:
            return 'SHORT'
    
    def get_entry_price(self, row):
        """
        ENHANCED: Multiple entry level options
        
        Available levels:
        - combined_center: Midpoint of Asia+London range
        - asia_close: Asia session close
        - london_close: London session close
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
            'asia_close': row['asia_close'],
            'london_close': row['london_close'],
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
        """Calculate SL and TP"""
        atr = row['atr']
        
        if pd.isna(atr):
            return None, None
        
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
        
        # Extract sessions
        print("   Extracting Asia/London sessions...")
        sessions_df = self.extract_sessions(data)
        
        print(f"   Found {len(sessions_df)} trading days")
        print(f"   Entry level: {self.entry_level}")
        print(f"   Asia min move: {self.asia_min_move}pts")
        print(f"   London min move: {self.london_min_move}pts")
        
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
                'asia_move': row['asia_move'],
                'asia_direction': row['asia_direction'],
                'london_move': row['london_move'],
                'london_direction': row['london_direction'],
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