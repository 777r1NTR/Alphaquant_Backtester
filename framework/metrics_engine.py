"""
Metrics Engine
==============
Calculates all performance statistics for a completed backtest.

Usage:
    from framework.metrics import calculate_metrics
    stats = calculate_metrics(trades_df, equity_df, initial_capital=10000)
"""

import pandas as pd
import numpy as np


def calculate_metrics(trades_df, equity_df, initial_capital=10000):
    """
    Calculate comprehensive backtest metrics.

    Args:
        trades_df       : DataFrame of trades (must have r_achieved, pnl_dollars, date)
        equity_df       : DataFrame of equity curve (must have equity, date)
        initial_capital : Starting capital

    Returns:
        dict of all metrics, grouped by category
    """
    if len(trades_df) == 0:
        return {}

    t   = trades_df.copy()
    eq  = equity_df.copy()
    eq['equity'] = pd.to_numeric(eq['equity'], errors='coerce')

    wins   = t[t['pnl_dollars'] > 0]
    losses = t[t['pnl_dollars'] < 0]
    n      = len(t)

    # ── Core rates ────────────────────────────────────────────────────
    win_rate  = len(wins) / n
    loss_rate = len(losses) / n

    # ── R stats ───────────────────────────────────────────────────────
    avg_win_r  = wins['r_achieved'].mean()   if len(wins)   > 0 else 0.0
    avg_loss_r = losses['r_achieved'].mean() if len(losses) > 0 else 0.0
    avg_r      = t['r_achieved'].mean()
    std_r      = t['r_achieved'].std()
    total_r    = t['r_achieved'].sum()

    # ── Expectancy ────────────────────────────────────────────────────
    # E = (win_rate × avg_win_r) + (loss_rate × avg_loss_r)
    expectancy_r = (win_rate * avg_win_r) + (loss_rate * avg_loss_r)

    # Dollar expectancy per trade
    avg_win_usd  = wins['pnl_dollars'].mean()   if len(wins)   > 0 else 0.0
    avg_loss_usd = losses['pnl_dollars'].mean() if len(losses) > 0 else 0.0
    expectancy_usd = (win_rate * avg_win_usd) + (loss_rate * avg_loss_usd)

    # ── Profit factor ─────────────────────────────────────────────────
    gross_profit = wins['pnl_dollars'].sum()   if len(wins)   > 0 else 0.0
    gross_loss   = abs(losses['pnl_dollars'].sum()) if len(losses) > 0 else 0.0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

    # ── Dollar stats ──────────────────────────────────────────────────
    largest_win  = wins['pnl_dollars'].max()   if len(wins)   > 0 else 0.0
    largest_loss = losses['pnl_dollars'].min() if len(losses) > 0 else 0.0
    std_usd      = t['pnl_dollars'].std()
    total_pnl    = t['pnl_dollars'].sum()

    # ── Equity & return ───────────────────────────────────────────────
    final_equity = eq['equity'].iloc[-1]
    total_return = (final_equity - initial_capital) / initial_capital * 100

    # ── Drawdown ──────────────────────────────────────────────────────
    eq['peak']     = eq['equity'].cummax()
    eq['dd_abs']   = eq['equity'] - eq['peak']
    eq['dd_pct']   = eq['dd_abs'] / eq['peak'] * 100

    max_dd_pct = eq['dd_pct'].min()
    max_dd_usd = eq['dd_abs'].min()

    # Average drawdown (only drawdown periods, not flat)
    dd_periods = eq[eq['dd_pct'] < 0]['dd_pct']
    avg_dd_pct = dd_periods.mean() if len(dd_periods) > 0 else 0.0

    # Max recovery period (bars in drawdown before new equity high)
    in_dd       = eq['dd_pct'] < 0
    dd_streaks  = []
    count       = 0
    for val in in_dd:
        if val:
            count += 1
        else:
            if count > 0:
                dd_streaks.append(count)
            count = 0
    if count > 0:
        dd_streaks.append(count)
    max_recovery_trades = max(dd_streaks) if dd_streaks else 0

    # Return / Max Drawdown ratio
    rmd_ratio = total_return / abs(max_dd_pct) if max_dd_pct != 0 else float('inf')

    # ── Consecutive wins/losses ───────────────────────────────────────
    t['is_win'] = t['pnl_dollars'] > 0
    streaks     = _calculate_streaks(t['is_win'].tolist())

    max_consec_wins   = streaks['max_wins']
    max_consec_losses = streaks['max_losses']
    avg_win_streak    = streaks['avg_wins']
    avg_loss_streak   = streaks['avg_losses']

    # ── Trade frequency ───────────────────────────────────────────────
    t['date_dt'] = pd.to_datetime(t['date'])
    date_range_days = (t['date_dt'].max() - t['date_dt'].min()).days + 1
    months_active   = date_range_days / 30.44
    years_active    = date_range_days / 365.25

    trades_per_month = n / months_active if months_active > 0 else 0
    trades_per_year  = n / years_active  if years_active  > 0 else 0

    # ── Year-by-year breakdown ────────────────────────────────────────
    t['year'] = t['date_dt'].dt.year
    yearly    = []
    for year, grp in t.groupby('year'):
        y_wins = grp[grp['pnl_dollars'] > 0]
        y_losses = grp[grp['pnl_dollars'] < 0]
        y_wr  = len(y_wins) / len(grp) * 100
        y_avg = grp['r_achieved'].mean()
        y_tot = grp['r_achieved'].sum()
        y_pnl = grp['pnl_dollars'].sum()
        y_pf  = (y_wins['pnl_dollars'].sum() / abs(y_losses['pnl_dollars'].sum())
                 if len(y_losses) > 0 and y_losses['pnl_dollars'].sum() != 0
                 else float('inf'))
        yearly.append({
            'year':          int(year),
            'trades':        len(grp),
            'win_rate':      round(y_wr, 1),
            'avg_r':         round(y_avg, 3),
            'total_r':       round(y_tot, 2),
            'pnl_dollars':   round(y_pnl, 2),
            'profit_factor': round(y_pf, 2),
        })

    # ── Exit reason breakdown ─────────────────────────────────────────
    exit_breakdown = {}
    for reason, grp in t.groupby('exit_reason'):
        grp_wins = grp[grp['pnl_dollars'] > 0]
        exit_breakdown[reason] = {
            'count':    len(grp),
            'pct':      round(len(grp) / n * 100, 1),
            'win_rate': round(len(grp_wins) / len(grp) * 100, 1) if len(grp) > 0 else 0,
            'avg_r':    round(grp['r_achieved'].mean(), 3),
        }

    # ── Direction breakdown ───────────────────────────────────────────
    direction_breakdown = {}
    for direction, grp in t.groupby('direction'):
        grp_wins = grp[grp['pnl_dollars'] > 0]
        direction_breakdown[direction] = {
            'count':    len(grp),
            'win_rate': round(len(grp_wins) / len(grp) * 100, 1),
            'avg_r':    round(grp['r_achieved'].mean(), 3),
            'total_r':  round(grp['r_achieved'].sum(), 2),
        }

    # ── Assemble result ───────────────────────────────────────────────
    return {
        # Summary
        'n_trades':          n,
        'n_wins':            len(wins),
        'n_losses':          len(losses),
        'win_rate':          round(win_rate * 100, 2),

        # Expectancy
        'expectancy_r':      round(expectancy_r, 4),
        'expectancy_usd':    round(expectancy_usd, 2),

        # R stats
        'avg_r':             round(avg_r, 3),
        'avg_win_r':         round(avg_win_r, 3),
        'avg_loss_r':        round(avg_loss_r, 3),
        'std_r':             round(std_r, 3),
        'total_r':           round(total_r, 2),

        # Profit factor
        'profit_factor':     round(profit_factor, 3),
        'gross_profit':      round(gross_profit, 2),
        'gross_loss':        round(gross_loss, 2),

        # Dollar stats
        'total_pnl':         round(total_pnl, 2),
        'avg_win_usd':       round(avg_win_usd, 2),
        'avg_loss_usd':      round(avg_loss_usd, 2),
        'largest_win':       round(largest_win, 2),
        'largest_loss':      round(largest_loss, 2),
        'std_usd':           round(std_usd, 2),

        # Equity
        'initial_capital':   initial_capital,
        'final_equity':      round(final_equity, 2),
        'total_return_pct':  round(total_return, 2),

        # Drawdown
        'max_dd_pct':        round(max_dd_pct, 2),
        'max_dd_usd':        round(max_dd_usd, 2),
        'avg_dd_pct':        round(avg_dd_pct, 2),
        'max_recovery_trades': max_recovery_trades,
        'return_over_dd':    round(rmd_ratio, 2),

        # Streaks
        'max_consec_wins':   max_consec_wins,
        'max_consec_losses': max_consec_losses,
        'avg_win_streak':    round(avg_win_streak, 1),
        'avg_loss_streak':   round(avg_loss_streak, 1),

        # Frequency
        'trades_per_month':  round(trades_per_month, 1),
        'trades_per_year':   round(trades_per_year, 1),
        'date_range_days':   date_range_days,

        # Breakdowns (for tables)
        'yearly':            yearly,
        'exit_breakdown':    exit_breakdown,
        'direction_breakdown': direction_breakdown,
    }


def _calculate_streaks(win_list):
    """Calculate win/loss streak statistics from a list of booleans."""
    win_streaks  = []
    loss_streaks = []
    cur_w = cur_l = 0

    for is_win in win_list:
        if is_win:
            if cur_l > 0:
                loss_streaks.append(cur_l)
                cur_l = 0
            cur_w += 1
        else:
            if cur_w > 0:
                win_streaks.append(cur_w)
                cur_w = 0
            cur_l += 1

    if cur_w > 0: win_streaks.append(cur_w)
    if cur_l > 0: loss_streaks.append(cur_l)

    return {
        'max_wins':   max(win_streaks)          if win_streaks  else 0,
        'max_losses': max(loss_streaks)         if loss_streaks else 0,
        'avg_wins':   np.mean(win_streaks)      if win_streaks  else 0.0,
        'avg_losses': np.mean(loss_streaks)     if loss_streaks else 0.0,
    }


def profit_factor_label(pf):
    if pf == float('inf'): return "∞ (no losses)"
    if pf >= 2.0:   return f"{pf:.2f} 🟢 Strong"
    if pf >= 1.5:   return f"{pf:.2f} 🟡 Solid"
    if pf >= 1.3:   return f"{pf:.2f} 🟡 Tradeable"
    if pf >= 1.0:   return f"{pf:.2f} 🔴 Weak"
    return f"{pf:.2f} 🔴 Losing"