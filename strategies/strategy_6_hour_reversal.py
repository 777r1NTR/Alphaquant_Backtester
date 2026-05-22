"""
Strategy #6: 14:00-15:00 Hour Reversal
"The Goldmine" - Fade 14:00 direction at 15:00 after decisive days
"""

import pandas as pd
import numpy as np
from strategies.base_strategy import BaseStrategy

class Strategy6_HourReversal(BaseStrategy):
    """14:00-15:00 hour reversal strategy"""
    
    def __init__(self, config):
        super().__init__("14:00-15:00 Reversal", config)
        
        # Strategy settings
        self.decisive_range_multiplier = config.get('decisive_range_multiplier', 1.25)
        self.atr_period = config.get('atr_period', 14)
        self.atr_multiplier_sl = config.get('atr_multiplier_sl', 1.0)  # SL based on 15:00 ATR
        self.tp_multiplier = config.get('tp_multiplier', 2.0)  # 2× SL
        
        # Hour-specific settings
        self.signal_hour = config.get('signal_hour', 14)  # 14:00
        self.entry_hour = config.get('entry_hour', 15)    # 15:00
        self.exit_hour = config.get('exit_hour', 16)      # 16:00
    
    def calculate_hourly_atr(self, data, hour):
        """
        Calculate ATR for specific hour across all days
        This gives us volatility profile of 15:00 candles
        """
        hour_data = data[data['Time'].dt.hour == hour].copy()
        
        if len(hour_data) < self.atr_period:
            return pd.Series([np.nan] * len(hour_data))
        
        high = hour_data['High']
        low = hour_data['Low']
        close = hour_data['Close']
        
        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        atr = tr.ewm(alpha=1/self.atr_period, adjust=False).mean()
        
        return atr
    
    def extract_daily_metrics(self, data):
        """Extract daily and hourly metrics"""
        daily_data = []
        
        for date in data['Date'].unique():
            day_data = data[data['Date'] == date].copy()
            
            # Combined range (Asia + London)
            pre_ny = day_data[day_data['Time'].dt.hour < 12]
            if len(pre_ny) == 0:
                continue
            
            combined_high = pre_ny['High'].max()
            combined_low = pre_ny['Low'].min()
            combined_range = combined_high - combined_low
            
            # Daily candle
            daily_open = day_data['Open'].iloc[0]
            daily_high = day_data['High'].max()
            daily_low = day_data['Low'].min()
            daily_close = day_data['Close'].iloc[-1]
            daily_range = daily_high - daily_low
            
            # Breakout check: Did price close outside combined range?
            broke_out = (daily_close > combined_high) or (daily_close < combined_low)
            
            # 14:00 candle (signal hour)
            hour_14 = day_data[day_data['Time'].dt.hour == self.signal_hour]
            if len(hour_14) == 0:
                continue
            
            h14_open = hour_14['Open'].iloc[0]
            h14_high = hour_14['High'].iloc[0]
            h14_low = hour_14['Low'].iloc[0]
            h14_close = hour_14['Close'].iloc[0]
            h14_direction = 'UP' if h14_close > h14_open else 'DOWN'
            h14_move = h14_close - h14_open
            
            # 15:00 candle (entry hour)
            hour_15 = day_data[day_data['Time'].dt.hour == self.entry_hour]
            if len(hour_15) == 0:
                continue
            
            h15_open = hour_15['Open'].iloc[0]
            h15_high = hour_15['High'].iloc[0]
            h15_low = hour_15['Low'].iloc[0]
            h15_close = hour_15['Close'].iloc[0]
            
            # 16:00 close (exit)
            hour_16 = day_data[day_data['Time'].dt.hour == self.exit_hour]
            h16_close = hour_16['Close'].iloc[0] if len(hour_16) > 0 else np.nan
            
            daily_data.append({
                'Date': date,
                'combined_high': combined_high,
                'combined_low': combined_low,
                'combined_range': combined_range,
                'daily_open': daily_open,
                'daily_high': daily_high,
                'daily_low': daily_low,
                'daily_close': daily_close,
                'daily_range': daily_range,
                'broke_out': broke_out,
                'h14_open': h14_open,
                'h14_high': h14_high,
                'h14_low': h14_low,
                'h14_close': h14_close,
                'h14_direction': h14_direction,
                'h14_move': h14_move,
                'h15_open': h15_open,
                'h15_high': h15_high,
                'h15_low': h15_low,
                'h15_close': h15_close,
                'h16_close': h16_close
            })
        
        df = pd.DataFrame(daily_data)
        
        # Calculate daily ATR
        high = df['daily_high']
        low = df['daily_low']
        close = df['daily_close']
        
        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        df['atr_daily'] = tr.ewm(alpha=1/self.atr_period, adjust=False).mean()
        
        # Calculate 15:00 hour-specific ATR
        df['atr_15h'] = self.calculate_hourly_atr(data, self.entry_hour).values[:len(df)]
        
        # Previous day metrics
        df['prev_range'] = df['daily_range'].shift(1)
        df['prev_atr'] = df['atr_daily'].shift(1)
        df['prev_broke_out'] = df['broke_out'].shift(1)
        
        # Decisive day check
        df['prev_was_decisive'] = (df['prev_range'] >= (df['prev_atr'] * self.decisive_range_multiplier)) & df['prev_broke_out']
        
        return df
    
    def setup_conditions(self, row):
        """
        Check if setup exists
        
        Signal: Previous day was decisive (range > 1.25× ATR AND broke out of combined range)
        """
        if pd.isna(row['prev_was_decisive']):
            return False
        
        # Previous day must be decisive
        if not row['prev_was_decisive']:
            return False
        
        return True
    
    def get_direction(self, row):
        """
        Fade 14:00 direction
        If 14:00 went UP → Go SHORT at 15:00
        If 14:00 went DOWN → Go LONG at 15:00
        """
        if row['h14_direction'] == 'UP':
            return 'SHORT'
        else:
            return 'LONG'
    
    def get_entry_price(self, row):
        """Entry at 15:00 open"""
        return row['h15_open']
    
    def get_sl_tp(self, row, entry_price, direction):
        """
        SL: ATR of 15:00 hour candles
        TP: 2× SL distance
        """
        # Use 15:00 hour-specific ATR
        atr_15 = row['atr_15h']
        
        # Fallback to daily ATR if hour ATR not available
        if pd.isna(atr_15) or atr_15 == 0:
            atr_15 = row['atr_daily']
        
        if pd.isna(atr_15) or atr_15 == 0:
            return None, None
        
        if direction == 'LONG':
            sl_price = entry_price - (atr_15 * self.atr_multiplier_sl)
            sl_distance = entry_price - sl_price
            tp_price = entry_price + (self.tp_multiplier * sl_distance)
        else:  # SHORT
            sl_price = entry_price + (atr_15 * self.atr_multiplier_sl)
            sl_distance = sl_price - entry_price
            tp_price = entry_price - (self.tp_multiplier * sl_distance)
        
        return sl_price, tp_price
    
    def simulate_hour_trade(self, row, entry_price, sl_price, tp_price, direction):
        """
        Simulate trade execution from 15:00 to 16:00
        Uses 15:00 candle high/low for SL/TP checks, exits at 16:00 close
        """
        # Check 15:00 candle for SL/TP hits
        h15_high = row['h15_high']
        h15_low = row['h15_low']
        
        if direction == 'LONG':
            # Check SL
            if h15_low <= sl_price:
                return {
                    'exit_price': sl_price,
                    'exit_reason': 'SL_HIT'
                }
            # Check TP
            if h15_high >= tp_price:
                return {
                    'exit_price': tp_price,
                    'exit_reason': 'TP_HIT'
                }
        else:  # SHORT
            # Check SL
            if h15_high >= sl_price:
                return {
                    'exit_price': sl_price,
                    'exit_reason': 'SL_HIT'
                }
            # Check TP
            if h15_low <= tp_price:
                return {
                    'exit_price': tp_price,
                    'exit_reason': 'TP_HIT'
                }
        
        # If still in trade, exit at 16:00 close
        if pd.isna(row['h16_close']):
            # No 16:00 data, exit at 15:00 close
            return {
                'exit_price': row['h15_close'],
                'exit_reason': 'TIME_EXIT'
            }
        
        return {
            'exit_price': row['h16_close'],
            'exit_reason': 'TIME_EXIT'
        }
    
    def run(self, data):
        """Execute strategy"""
        print(f"\n🎯 Running {self.name}...")
        print(f"   'The Goldmine' - Exploiting {self.signal_hour}:00-{self.entry_hour}:00 reversal")
        
        # Extract metrics
        print("   Extracting daily and hourly metrics...")
        daily_data = self.extract_daily_metrics(data)
        
        print(f"   Found {len(daily_data)} trading days")
        print(f"   Signal hour: {self.signal_hour}:00")
        print(f"   Entry hour: {self.entry_hour}:00")
        print(f"   Exit hour: {self.exit_hour}:00")
        print(f"   Decisive day threshold: {self.decisive_range_multiplier}× ATR + breakout")
        
        # Reset
        self.trades = []
        self.equity_curve = [{'date': 'Start', 'equity': self.equity}]
        
        for idx, row in daily_data.iterrows():
            if not self.setup_conditions(row):
                continue
            
            direction = self.get_direction(row)
            entry_price = self.get_entry_price(row)
            
            if pd.isna(entry_price):
                continue
            
            sl_price, tp_price = self.get_sl_tp(row, entry_price, direction)
            
            if sl_price is None or tp_price is None:
                continue
            
            # Simulate (hour-specific execution)
            result = self.simulate_hour_trade(row, entry_price, sl_price, tp_price, direction)
            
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
                'prev_atr': row['prev_atr'],
                'decisive_ratio': row['prev_range'] / row['prev_atr'] if row['prev_atr'] > 0 else 0,
                'h14_direction': row['h14_direction'],
                'h14_move': row['h14_move'],
                'entry_price': entry_price,
                'sl_price': sl_price,
                'tp_price': tp_price,
                'exit_price': result['exit_price'],
                'exit_time': f"{self.exit_hour}:00",
                'exit_reason': result['exit_reason'],
                'pnl_points': pnl_points,
                'pnl_dollars': pnl_dollars,
                'r_achieved': r_achieved,
                'equity': self.equity
            })
        
        print(f"   ✅ Complete! {len(self.trades)} trades executed")
        
        return self.get_results()