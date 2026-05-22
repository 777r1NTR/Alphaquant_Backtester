"""
Backtest Command Center
Run strategies with regime or manual date splits
"""

import argparse
import sys
import os

# Add framework to path
sys.path.insert(0, os.path.dirname(__file__))

from framework.data_loader import DataLoader
from config import *

def main():
    parser = argparse.ArgumentParser(description='Run Strategy Backtests')
    
    # Instrument selection
    parser.add_argument('--instrument', type=str, required=True,
                       help=f'Instrument to test. Options: {list(INSTRUMENTS.keys())}')
    
    # Date range selection (choose ONE)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--regime', type=str,
                      help=f'Pre-defined regime. Options: {list(REGIMES.keys())}')
    group.add_argument('--dates', type=str, nargs=2, metavar=('START', 'END'),
                      help='Manual date range: YYYY-MM-DD YYYY-MM-DD')
    
    # Strategy selection
    parser.add_argument('--strategy', type=int, choices=[1,2,3,5,6,7],
                       help='Single strategy to test (1, 2, 3, 5, 6, or 7). Omit to test all.')
    
    # Parse arguments
    args = parser.parse_args()
    
    # Validate instrument
    if args.instrument not in INSTRUMENTS:
        print(f"❌ Invalid instrument: {args.instrument}")
        print(f"   Available: {list(INSTRUMENTS.keys())}")
        sys.exit(1)
    
    # Print header
    print("=" * 80)
    print("STRATEGY BACKTEST")
    print("=" * 80)
    
    print(f"\n📊 Instrument: {args.instrument}")
    print(f"   File: {INSTRUMENTS[args.instrument]}")
    
    # Determine date range
    if args.regime:
        if args.regime not in REGIMES:
            print(f"❌ Invalid regime: {args.regime}")
            print(f"   Available: {list(REGIMES.keys())}")
            sys.exit(1)
        
        start_date, end_date = REGIMES[args.regime]
        range_name = args.regime
        print(f"\n📅 Regime: {args.regime}")
    else:
        start_date, end_date = args.dates
        range_name = f"{start_date}_to_{end_date}"
        print(f"\n📅 Custom Range: {start_date} to {end_date}")
    
    print(f"   Start: {start_date}")
    print(f"   End: {end_date}")
    
    # Determine which strategies to run
    if args.strategy:
        strategies_to_run = [args.strategy]
        print(f"\n🎯 Strategy: #{args.strategy} - {STRATEGIES[args.strategy]['name']}")
    else:
        # Run all enabled strategies in priority order
        strategies_to_run = sorted(
            [s for s in STRATEGIES.keys() if STRATEGIES[s]['enabled']],
            key=lambda s: STRATEGIES[s]['priority']
        )
        print(f"\n🎯 Strategies: {', '.join([f'#{s}' for s in strategies_to_run])}")
    
    # Load data
    print("\n" + "=" * 80)
    print("LOADING DATA")
    print("=" * 80)
    
    loader = DataLoader(DATA_DIR)
    
    try:
        df = loader.load_instrument(INSTRUMENTS[args.instrument])
    except FileNotFoundError as e:
        print(f"\n❌ {e}")
        print(f"\n💡 Make sure CSV file is in: {DATA_DIR}/")
        sys.exit(1)
    
    # Split by date range
    if args.regime:
        data = loader.get_regime_data(df, args.regime, REGIMES)
    else:
        data = loader.split_by_date_range(df, start_date, end_date)
    
    if len(data) == 0:
        print("\n❌ No data in selected range!")
        sys.exit(1)
    
    # Run backtests
    print("\n" + "=" * 80)
    print("RUNNING BACKTESTS")
    print("=" * 80)
    
    for strat_num in strategies_to_run:
        strat_info = STRATEGIES[strat_num]
        
        print(f"\n{'=' * 80}")
        print(f"STRATEGY #{strat_num}: {strat_info['name']}")
        print(f"{'=' * 80}")
        
        # Import strategy
        # Import and configure strategy
        if strat_num == 1:
            from strategies.strategy_1_ema import Strategy1_EMA
            strategy = Strategy1_EMA({
                'initial_capital': INITIAL_CAPITAL,
                'risk_per_trade': RISK_PER_TRADE,
                'ema_period': 50,
                'atr_period': 14,
                'atr_multiplier': 0.5,
                'tp_multiplier': 1.5,
                'entry_level': 'prev_daily_close',
                'entry_time': '14:00:00',
                'time_exit_hour': 20
            })
        
        elif strat_num == 2:
            from strategies.strategy_2_expansion import Strategy2_Expansion
            strategy = Strategy2_Expansion({
                'initial_capital': INITIAL_CAPITAL,
                'risk_per_trade': RISK_PER_TRADE,
                'expansion_threshold': 1.0,
                'exhaustion_threshold': 0.5,
                'atr_period': 14,
                'atr_multiplier': 0.5,
                'tp_multiplier': 1.5,
                'entry_level': 'current_price',
                'entry_check_hour': 15,
                'time_exit_hour': 20
            })
        
        elif strat_num == 7:
            from strategies.strategy_7_london import Strategy7_London
            strategy = Strategy7_London({
                'initial_capital': INITIAL_CAPITAL,
                'risk_per_trade': RISK_PER_TRADE,
                'asia_range_min': 10,
                'asia_range_max': 60,
                'london_breakout_min': 10,
                'tp_multiplier': 2,
                'entry_level': 'asia_high',
                'use_asia_target': True,
                'entry_time': '15:00:00',
                'time_exit_hour': 20
            })

        elif strat_num == 3:
            from strategies.strategy_3_asia_london import Strategy3_AsiaLondon
            strategy = Strategy3_AsiaLondon({
                'initial_capital': INITIAL_CAPITAL,
                'risk_per_trade': RISK_PER_TRADE,
                'asia_min_move': 150,
                'london_min_move': 100,
                'atr_period': 14,
                'atr_multiplier': 0.5,
                'tp_multiplier': 1.5,
                'entry_level': 'combined_center',  # CHANGE THIS TO TEST DIFFERENT LEVELS
                'entry_time': '14:00:00',
                'time_exit_hour': 20
            })
        
        elif strat_num == 5:
            from strategies.strategy_5_first_hour import Strategy5_FirstHour
            strategy = Strategy5_FirstHour({
                'initial_capital': INITIAL_CAPITAL,
                'risk_per_trade': RISK_PER_TRADE,
                'first_hour_threshold': 150,
                'atr_period': 14,
                'tp_multiplier': 1.5,
                'entry_level': 'combined_center',  # CHANGE THIS TO TEST DIFFERENT LEVELS
                'entry_time': '15:00:00',
                'time_exit_hour': 20
            })
        elif strat_num == 6:
            from strategies.strategy_6_hour_reversal import Strategy6_HourReversal
            strategy = Strategy6_HourReversal({
                'initial_capital': INITIAL_CAPITAL,
                'risk_per_trade': RISK_PER_TRADE,
                'decisive_range_multiplier': 1.35,  # Prev day range > 1.25× ATR
                'atr_period': 14,
                'atr_multiplier_sl': 0.75,  # SL = 1.0× ATR of 15:00 candles
                'tp_multiplier': 1.5,      # TP = 2× SL
                'signal_hour': 14,         # Watch 14:00 direction
                'entry_hour': 15,          # Enter at 15:00
                'exit_hour': 16            # Exit at 16:00 close
            })
        elif strat_num == 8:
            from strategies.strategy_8_orb import Strategy8_ORB
            from framework.data_loader_15m import DataLoader15m

            # Load 15-min + daily data (separate pipeline from Dukascopy hourly)
            loader_15m = DataLoader15m(DATA_DIR)
            orb_data = loader_15m.load_and_prepare(
                m15_filename='USA30IDXUSD_M15',
                d1_filename='USA30IDXUSD_D1',
                atr_period=14,
                start_date=start_date,
                end_date=end_date,
            )

            strategy = Strategy8_ORB({
                **STRATEGY_8_CONFIG,
                'initial_capital': INITIAL_CAPITAL,
                'risk_per_trade':  RISK_PER_TRADE,
            })

        trades_df, equity_df = strategy.run(orb_data)
        
        # Run strategy
        trades_df, equity_df = strategy.run(data)
        
        # Display results
        if len(trades_df) > 0:
            wins = trades_df[trades_df['pnl_dollars'] > 0]
            losses = trades_df[trades_df['pnl_dollars'] < 0]
            
            win_rate = len(wins) / len(trades_df) * 100
            avg_rr = trades_df['r_achieved'].mean()
            total_return = ((equity_df['equity'].iloc[-1] - INITIAL_CAPITAL) / INITIAL_CAPITAL * 100)
            
            print(f"\n📊 RESULTS:")
            print(f"   Total Trades: {len(trades_df)}")
            print(f"   Wins: {len(wins)} ({win_rate:.1f}%)")
            print(f"   Losses: {len(losses)}")
            print(f"   Avg R:R: {avg_rr:.2f}")
            print(f"   Total Return: {total_return:+.1f}%")
            print(f"   Final Equity: ${equity_df['equity'].iloc[-1]:,.2f}")
            
            # Save results
            os.makedirs(RESULTS_DIR, exist_ok=True)
            
            trades_file = f"{RESULTS_DIR}/{args.instrument}_{range_name}_strat{strat_num}_trades.csv"
            trades_df.to_csv(trades_file, index=False)
            print(f"\n💾 Trades saved: {trades_file}")
        else:
            print(f"\n⚠️  No trades executed")# TODO: Import and run strategy
        # For now, placeholder
        print(f"\n⏳ Running strategy #{strat_num}...")
        print(f"   [Strategy execution will be implemented next]")
        print(f"   Data ready: {len(data):,} bars")
    
    print("\n" + "=" * 80)
    print("✅ BACKTEST COMPLETE")
    print("=" * 80)

if __name__ == '__main__':
    main()