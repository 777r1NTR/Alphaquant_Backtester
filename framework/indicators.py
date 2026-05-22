"""
Indicators Module
=================
All indicator calculations live here.
MUST be called on FULL unfiltered data so EMA/ATR have proper history.
Date filtering happens AFTER indicators are attached.

Usage:
    from framework.indicators import add_daily_indicators
    daily = add_daily_indicators(hourly_df, ema_period=50, atr_period=14)
    # then filter daily to your regime
"""

import pandas as pd
import numpy as np


def fix_sunday_bars(df):
    """Reassign Sunday bars to Monday so they group into the correct trading day."""
    df = df.copy()
    df['_wd'] = df['Time'].dt.weekday
    mask = df['_wd'] == 6
    if mask.any():
        df.loc[mask, 'Date'] = (
            df.loc[mask, 'Time'] + pd.Timedelta(days=1)
        ).dt.date
    df.drop(columns=['_wd'], inplace=True)
    return df


def add_daily_indicators(hourly_df, ema_period=50, atr_period=14):
    """
    Build daily candles with EMA, ATR, session levels, and prev-day info.

    All indicators are shifted 1 day forward (no lookahead):
        On trading day N, EMA/ATR values are from day N-1 close.

    Session definitions (UTC):
        Asia   : 00:00 – 06:59
        London : 07:00 – 11:59

    Returns:
        daily DataFrame with columns:
            Date, Open, High, Low, Close, Volume
            ema, atr, bias
            prev_close, prev_open, prev_high, prev_low
            prev_is_green, prev_is_red
            asia_high, asia_low, london_high, london_low
    """
    df = fix_sunday_bars(hourly_df)

    # Session levels
    df['_hour'] = df['Time'].dt.hour
    asia   = df[df['_hour'].between(0,  6)]
    london = df[df['_hour'].between(7, 11)]

    asia_hl = asia.groupby('Date').agg(
        asia_high=('High', 'max'), asia_low=('Low', 'min'))
    london_hl = london.groupby('Date').agg(
        london_high=('High', 'max'), london_low=('Low', 'min'))
    df.drop(columns=['_hour'], inplace=True)

    # Daily OHLCV
    daily = df.groupby('Date').agg(
        Open=('Open', 'first'), High=('High', 'max'),
        Low=('Low', 'min'),     Close=('Close', 'last'),
        Volume=('Volume', 'sum'),
    ).reset_index().sort_values('Date').reset_index(drop=True)

    daily = daily.join(asia_hl,   on='Date')
    daily = daily.join(london_hl, on='Date')

    # EMA — calculated on full history, shifted 1 day (no lookahead)
    ema_raw      = daily['Close'].ewm(
        span=ema_period, min_periods=ema_period, adjust=False
    ).mean()
    daily['ema'] = ema_raw.shift(1)

    # ATR — calculated on full history, shifted 1 day (no lookahead)
    prev_close = daily['Close'].shift(1)
    tr = pd.concat([
        daily['High'] - daily['Low'],
        (daily['High'] - prev_close).abs(),
        (daily['Low']  - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr_raw      = tr.ewm(
        alpha=1 / atr_period, min_periods=atr_period, adjust=False
    ).mean()
    daily['atr'] = atr_raw.shift(1)

    # Bias: today's open vs yesterday's EMA (all knowable at session start)
    daily['bias'] = np.where(
        daily['Open'] > daily['ema'], 'BULLISH', 'BEARISH'
    )

    # Previous day values (all shift by 1 — known at today's open)
    daily['prev_close']    = daily['Close'].shift(1)
    daily['prev_open']     = daily['Open'].shift(1)
    daily['prev_high']     = daily['High'].shift(1)
    daily['prev_low']      = daily['Low'].shift(1)
    daily['prev_is_green'] = daily['prev_close'] > daily['prev_open']
    daily['prev_is_red']   = daily['prev_close'] < daily['prev_open']

    return daily