"""
Standalone runner for Strategy #8 ORB
======================================
Use this to test the strategy BEFORE integrating into run_backtest.py.

Usage:
    python run_orb.py
    python run_orb.py --start 2021-01-01 --end 2022-12-31
    python run_orb.py --start 2021-01-01 --end 2023-12-31 --tp 1.5
    python run_orb.py --filter-dow        (enable day-of-week filter)
    python run_orb.py --filter-vol        (enable volatility filter)
    python run_orb.py --filter-gap        (enable gap filter)
"""

import argparse
import sys
import os
import pandas as pd
import numpy as np

# Adjust path so we can import framework and strategies
sys.path.insert(0, os.path.dirname(__file__))

from framework.data_loader_15m import DataLoader15m
from strategies.strategy_8_orb import Strategy8_ORB, DEFAULT_CONFIG

# ── Data directory ────────────────────────────────────────────────────
DATA_DIR    = 'data/'
RESULTS_DIR = 'results/'

M15_FILE = 'USA30IDXUSD_M15'
D1_FILE  = 'USA30IDXUSD_D1'


def print_results(trades_df, equity_df, config):
    """Print a clean summary of backtest results."""

    print("\n" + "=" * 70)
    print("  STRATEGY #8 ORB — RESULTS SUMMARY")
    print("=" * 70)

    if len(trades_df) == 0:
        print("  ⚠️  No trades executed.")
        return

    total    = len(trades_df)
    wins     = trades_df[trades_df['r_achieved'] > 0]
    losses   = trades_df[trades_df['r_achieved'] < 0]
    breakevn = trades_df[trades_df['r_achieved'] == 0]

    win_rate  = len(wins) / total * 100
    avg_r_win = wins['r_achieved'].mean() if len(wins) > 0 else 0
    avg_r_los = losses['r_achieved'].mean() if len(losses) > 0 else 0
    avg_r     = trades_df['r_achieved'].mean()
    total_r   = trades_df['r_achieved'].sum()

    initial   = config['initial_capital']
    final_eq  = equity_df['equity'].iloc[-1] if len(equity_df) > 0 else initial
    total_ret = (final_eq - initial) / initial * 100

    # Max drawdown
    eq_series = equity_df['equity']
    roll_max  = eq_series.cummax()
    drawdowns = (eq_series - roll_max) / roll_max * 100
    max_dd    = drawdowns.min()

    # Exit breakdown
    exit_counts = trades_df['exit_reason'].value_counts()

    # Direction breakdown
    dir_counts = trades_df['direction'].value_counts()

    print(f"\n  📊 TRADE STATISTICS")
    print(f"  {'─' * 40}")
    print(f"  Total Trades   : {total}")
    print(f"  Wins           : {len(wins)} ({win_rate:.1f}%)")
    print(f"  Losses         : {len(losses)} ({100 - win_rate - len(breakevn)/total*100:.1f}%)")
    print(f"  Breakeven      : {len(breakevn)}")

    print(f"\n  📈 R STATISTICS")
    print(f"  {'─' * 40}")
    print(f"  Avg R (all)    : {avg_r:+.3f}R")
    print(f"  Avg R (wins)   : {avg_r_win:+.3f}R")
    print(f"  Avg R (losses) : {avg_r_los:+.3f}R")
    print(f"  Total R        : {total_r:+.2f}R")
    print(f"  Expectancy     : {avg_r:.4f}R per trade")

    print(f"\n  💰 EQUITY")
    print(f"  {'─' * 40}")
    print(f"  Initial Capital: ${initial:,.2f}")
    print(f"  Final Capital  : ${final_eq:,.2f}")
    print(f"  Total Return   : {total_ret:+.2f}%")
    print(f"  Max Drawdown   : {max_dd:.2f}%")

    print(f"\n  🚪 EXIT REASONS")
    print(f"  {'─' * 40}")
    for reason, count in exit_counts.items():
        pct = count / total * 100
        print(f"  {reason:<16}: {count:>4} ({pct:.1f}%)")

    print(f"\n  ↕️  DIRECTION")
    print(f"  {'─' * 40}")
    for direction, count in dir_counts.items():
        pct = count / total * 100
        d_trades = trades_df[trades_df['direction'] == direction]
        d_wr = len(d_trades[d_trades['r_achieved'] > 0]) / count * 100
        d_avg_r = d_trades['r_achieved'].mean()
        print(f"  {direction:<8}: {count:>4} trades | WR: {d_wr:.1f}% | Avg R: {d_avg_r:+.3f}")

    # Year-by-year breakdown
    if 'date' in trades_df.columns:
        trades_df['year'] = pd.to_datetime(trades_df['date']).dt.year
        print(f"\n  📅 YEAR-BY-YEAR")
        print(f"  {'─' * 60}")
        print(f"  {'Year':<6} {'Trades':>7} {'WR%':>7} {'Avg R':>8} {'Total R':>9}")
        print(f"  {'─' * 60}")
        for year, grp in trades_df.groupby('year'):
            y_wr  = len(grp[grp['r_achieved'] > 0]) / len(grp) * 100
            y_avg = grp['r_achieved'].mean()
            y_tot = grp['r_achieved'].sum()
            print(f"  {year:<6} {len(grp):>7} {y_wr:>7.1f} {y_avg:>+8.3f} {y_tot:>+9.2f}")

    print("\n" + "=" * 70)


def main():
    parser = argparse.ArgumentParser(description='Run Strategy #8 ORB backtest')
    parser.add_argument('--start',       default='2021-01-01', help='Start date YYYY-MM-DD')
    parser.add_argument('--end',         default='2025-12-31', help='End date YYYY-MM-DD')
    parser.add_argument('--tp',          type=float, default=2.0, help='Take profit multiplier (R)')
    parser.add_argument('--sl',          type=float, default=0.5, help='ATR multiplier for stop')
    parser.add_argument('--buffer',      type=float, default=0.10, help='Entry buffer (% of OR range)')
    parser.add_argument('--or-bars',     type=int,   default=4, help='OR bars (4 = 60min)')
    parser.add_argument('--risk',        type=float, default=0.01, help='Risk per trade (0.01 = 1%%)')
    parser.add_argument('--capital',     type=float, default=10000, help='Initial capital')
    parser.add_argument('--no-long',     action='store_true', help='Disable long trades')
    parser.add_argument('--no-short',    action='store_true', help='Disable short trades')

    # Filters
    parser.add_argument('--filter-dow', action='store_true', help='Enable day-of-week filter (Tue-Thu)')
    parser.add_argument('--filter-vol', action='store_true', help='Enable volatility filter (ATR > 20th pct)')
    parser.add_argument('--filter-gap', action='store_true', help='Enable gap filter (skip large gaps)')

    # Output
    parser.add_argument('--save', action='store_true', help='Save trades and equity to CSV')

    args = parser.parse_args()

    print("=" * 70)
    print("  STRATEGY #8: STATISTICAL ORB — BACKTEST")
    print("=" * 70)
    print(f"\n  Date range : {args.start} → {args.end}")
    print(f"  OR duration: {args.or_bars} bars ({args.or_bars * 15} min)")
    print(f"  Buffer     : {args.buffer * 100:.1f}% of OR range")
    print(f"  Stop       : {args.sl}× ATR(14)")
    print(f"  Target     : {args.tp}R")
    print(f"  Risk/trade : {args.risk * 100:.1f}%")
    print(f"  Capital    : ${args.capital:,.0f}")

    active_filters = []
    if args.filter_dow: active_filters.append('Day-of-Week')
    if args.filter_vol: active_filters.append('Volatility')
    if args.filter_gap: active_filters.append('Gap')
    print(f"  Filters    : {', '.join(active_filters) if active_filters else 'None (baseline)'}")

    # ── Load data ─────────────────────────────────────────────────────
    print("\n" + "─" * 70)
    loader = DataLoader15m(DATA_DIR)
    m15_data = loader.load_and_prepare(
        m15_filename=M15_FILE,
        d1_filename=D1_FILE,
        atr_period=14,
        start_date=args.start,
        end_date=args.end,
    )

    # ── Configure strategy ────────────────────────────────────────────
    config = {
        **DEFAULT_CONFIG,
        'initial_capital':  args.capital,
        'risk_per_trade':   args.risk,
        'or_bars':          args.or_bars,
        'entry_buffer_pct': args.buffer,
        'atr_multiplier':   args.sl,
        'tp_multiplier':    args.tp,
        'allow_long':       not args.no_long,
        'allow_short':      not args.no_short,
        'filter_day_of_week': args.filter_dow,
        'filter_volatility':  args.filter_vol,
        'filter_gap':         args.filter_gap,
    }

    # ── Run strategy ──────────────────────────────────────────────────
    print("\n" + "─" * 70)
    strategy = Strategy8_ORB(config)
    trades_df, equity_df = strategy.run(m15_data)

    # ── Print results ─────────────────────────────────────────────────
    print_results(trades_df, equity_df, config)

    # ── Save results ──────────────────────────────────────────────────
    if args.save and len(trades_df) > 0:
        os.makedirs(RESULTS_DIR, exist_ok=True)
        filter_tag = '_'.join(active_filters).lower() or 'baseline'
        tag = f"ORB_{args.start}_{args.end}_{filter_tag}"

        trades_file = f"{RESULTS_DIR}/{tag}_trades.csv"
        equity_file = f"{RESULTS_DIR}/{tag}_equity.csv"

        trades_df.to_csv(trades_file, index=False)
        equity_df.to_csv(equity_file, index=False)

        print(f"\n  💾 Saved: {trades_file}")
        print(f"  💾 Saved: {equity_file}")


if __name__ == '__main__':
    main()