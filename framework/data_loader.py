"""
Data Loader with Regime & Manual Date Splitting
"""

import pandas as pd
import os
from datetime import datetime

class DataLoader:
    """Load CSV data and split by date ranges"""
    
    def __init__(self, data_dir):
        self.data_dir = data_dir
    
    def load_instrument(self, filename):
        """Load CSV file and prepare data"""
        filepath = os.path.join(self.data_dir, filename)
        
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")
        
        # Load CSV
        df = pd.read_csv(filepath)
        
        # Parse datetime - handle different formats
        df['UTC'] = pd.to_datetime(df['UTC'], utc=True, errors='coerce')
        
        # Remove timezone info for consistency
        df['UTC'] = df['UTC'].dt.tz_localize(None)
        
        # Sort by date
        df = df.sort_values('UTC').reset_index(drop=True)
        
        # Add date-only column for daily grouping
        df['Date'] = df['UTC'].dt.date
        
        print(f"✅ Loaded {filename}")
        print(f"   Rows: {len(df):,}")
        print(f"   Range: {df['UTC'].min()} to {df['UTC'].max()}")
        
        return df
    
    def split_by_date_range(self, df, start_date, end_date):
        """
        Split dataframe by date range
        
        Args:
            df: DataFrame with 'UTC' column
            start_date: str 'YYYY-MM-DD'
            end_date: str 'YYYY-MM-DD'
        
        Returns:
            Filtered DataFrame
        """
        start = pd.to_datetime(start_date)
        end = pd.to_datetime(end_date)
        
        mask = (df['UTC'] >= start) & (df['UTC'] <= end)
        filtered = df[mask].copy().reset_index(drop=True)
        
        print(f"\n📅 Date Split: {start_date} to {end_date}")
        print(f"   Bars: {len(filtered):,}")
        
        if len(filtered) == 0:
            print(f"   ⚠️  WARNING: No data in this range!")
        else:
            print(f"   Actual range: {filtered['UTC'].min()} to {filtered['UTC'].max()}")
        
        return filtered
    
    def get_regime_data(self, df, regime_name, regimes_dict):
        """
        Get data for a pre-defined regime
        
        Args:
            df: Full DataFrame
            regime_name: Name from REGIMES dict
            regimes_dict: Dictionary of regime definitions
        
        Returns:
            Filtered DataFrame
        """
        if regime_name not in regimes_dict:
            raise ValueError(f"Regime '{regime_name}' not found. Available: {list(regimes_dict.keys())}")
        
        start_date, end_date = regimes_dict[regime_name]
        return self.split_by_date_range(df, start_date, end_date)