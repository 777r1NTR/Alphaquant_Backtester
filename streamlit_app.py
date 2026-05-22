"""
Strategy Backtest Dashboard
Visual interface for running and analyzing backtests
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from framework.unified_loader import UnifiedLoader
from dashboard.metrics_panel import render_metrics_panel
from data_catalogue import (
    DATA_CATALOGUE,
    STRATEGY_TIMEFRAME,
    get_available_timeframes,
    get_available_sources,
)
from config import REGIMES, STRATEGIES, INITIAL_CAPITAL, RISK_PER_TRADE, DATA_DIR, RESULTS_DIR

st.set_page_config(
    page_title="Strategy Backtester",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.title("📈 Strategy Backtest Dashboard")
st.markdown("---")

# ============================================================================
# HELPERS
# ============================================================================

def build_strategy(strategy_num, config):
    if strategy_num == 1:
        from strategies.strategy_1_ema import Strategy1_EMA
        return Strategy1_EMA(config)
    elif strategy_num == 2:
        from strategies.strategy_2_expansion import Strategy2_Expansion
        return Strategy2_Expansion(config)
    elif strategy_num == 3:
        from strategies.strategy_3_asia_london import Strategy3_AsiaLondon
        return Strategy3_AsiaLondon(config)
    elif strategy_num == 5:
        from strategies.strategy_5_first_hour import Strategy5_FirstHour
        return Strategy5_FirstHour(config)
    elif strategy_num == 6:
        from strategies.strategy_6_hour_reversal import Strategy6_HourReversal
        return Strategy6_HourReversal(config)
    elif strategy_num == 7:
        from strategies.strategy_7_london import Strategy7_London
        return Strategy7_London(config)
    elif strategy_num == 8:
        from strategies.strategy_8_orb import Strategy8_ORB
        return Strategy8_ORB(config)
    else:
        raise ValueError(
            f"Strategy #{strategy_num} has no implementation in build_strategy(). "
            f"Add an elif branch."
        )

# ============================================================================
# SIDEBAR
# ============================================================================

with st.sidebar:
    st.header("⚙️ Configuration")

    instrument = st.selectbox(
        "📊 Instrument",
        options=list(DATA_CATALOGUE.keys()),
        index=0
    )

    available_strategies = {k: v['name'] for k, v in STRATEGIES.items() if v['enabled']}
    strategy_num = st.selectbox(
        "🎯 Strategy",
        options=list(available_strategies.keys()),
        format_func=lambda x: f"#{x}: {available_strategies[x]}"
    )
    strategy_name = available_strategies[strategy_num]

    required_tf    = STRATEGY_TIMEFRAME.get(strategy_num, '1H')
    available_tfs  = get_available_timeframes(instrument)

    if required_tf not in available_tfs:
        st.error(
            f"⚠️ Strategy #{strategy_num} requires {required_tf} data "
            f"but {instrument} only has: {available_tfs}"
        )
        st.stop()

    st.caption(f"⏱ Timeframe: **{required_tf}** (required by strategy)")

    available_sources = get_available_sources(instrument, required_tf)
    if len(available_sources) > 1:
        source = st.selectbox(
            "📂 Data Source",
            options=available_sources,
            format_func=lambda s: {
                'dukascopy': 'Dukascopy (longer history)',
                'new':       'New source (multi-timeframe)'
            }.get(s, s)
        )
    else:
        source = available_sources[0]
        label  = {'dukascopy': 'Dukascopy', 'new': 'New source'}.get(source, source)
        st.caption(f"📂 Data source: **{label}**")

    st.markdown("---")

    date_mode = st.radio("📅 Date Range", ["Pre-defined Regime", "Custom Dates"], index=0)

    if date_mode == "Pre-defined Regime":
        regime = st.selectbox("Select Regime", list(REGIMES.keys()), index=0)
        start_date, end_date = REGIMES[regime]
    else:
        col1, col2 = st.columns(2)
        with col1:
            start_date = st.date_input("Start", value=pd.to_datetime("2021-01-01"))
        with col2:
            end_date = st.date_input("End", value=pd.to_datetime("2025-12-31"))
        start_date = start_date.strftime("%Y-%m-%d")
        end_date   = end_date.strftime("%Y-%m-%d")
        regime     = "custom"

    st.markdown("---")

    with st.expander("🔧 Strategy Parameters", expanded=False):
        st.caption("Edit these to test different configurations")

        risk_pct = st.slider("Risk per trade (%)", 0.5, 3.0, float(RISK_PER_TRADE * 100), 0.25) / 100

        if strategy_num == 1:
            ema_period   = st.number_input("EMA Period", 20, 200, 50, 10)
            atr_period   = st.number_input("ATR Period", 5, 30, 14, 1)
            atr_mult     = st.slider("ATR Multiplier (SL)", 0.1, 2.0, 0.5, 0.1)
            tp_mult      = st.slider("TP Multiplier", 0.5, 5.0, 1.5, 0.5)

            all_levels = [
                'prev_daily_close', 'prev_daily_open', 'prev_day_high', 'prev_day_low',
                'daily_open', 'ema', 'combined_center',
                'asia_high', 'asia_low', 'london_high', 'london_low',
            ]
            entry_level = st.selectbox("Entry Level", all_levels)

            st.caption("Entry Window (UTC)")
            col_a, col_b = st.columns(2)
            with col_a:
                entry_start = st.selectbox("From", ['13:00:00','14:00:00','15:00:00','16:00:00'], index=1)
            with col_b:
                entry_end   = st.selectbox("To",   ['14:00:00','15:00:00','16:00:00','17:00:00','18:00:00'], index=1)

            buffer_pct = st.slider("Entry Buffer (%)", 0.0, 1.0, 0.0, 0.05,
                help="Widen fill zone. 0.1% on 1834 = fills between 1832–1836.") / 100

            config = {
                'ema_period': ema_period, 'atr_period': atr_period,
                'atr_multiplier': atr_mult, 'tp_multiplier': tp_mult,
                'entry_level': entry_level,
                'entry_time': entry_start, 'entry_time_end': entry_end,
                'entry_buffer_pct': buffer_pct,
            }

        elif strategy_num == 6:
            decisive_mult = st.slider("Decisive Day Multiplier", 1.0, 2.0, 1.25, 0.05)
            atr_period    = st.number_input("ATR Period", 5, 30, 14, 1)
            atr_mult      = st.slider("ATR Multiplier (SL)", 0.5, 2.0, 1.0, 0.1)
            tp_mult       = st.slider("TP Multiplier", 1.0, 5.0, 2.0, 0.5)
            config = {'decisive_range_multiplier': decisive_mult, 'atr_period': atr_period,
                      'atr_multiplier_sl': atr_mult, 'tp_multiplier': tp_mult}

        elif strategy_num == 8:
            or_bars     = st.selectbox("OR Duration", [2, 4, 6], index=1,
                                        format_func=lambda x: f"{x} bars ({x*15} min)")
            buffer_pct  = st.slider("Entry Buffer (% of OR range)", 0.0, 0.25, 0.10, 0.01)
            atr_mult    = st.slider("ATR Multiplier (SL)", 0.1, 1.5, 0.5, 0.05)
            tp_mult     = st.slider("TP Multiplier", 0.5, 5.0, 2.0, 0.5)
            allow_long  = st.checkbox("Allow Long",  value=True)
            allow_short = st.checkbox("Allow Short", value=True)
            st.caption("Filters")
            f_dow = st.checkbox("Day-of-Week (Tue–Thu)", value=False)
            f_vol = st.checkbox("Volatility (ATR > 20th pct)", value=False)
            f_gap = st.checkbox("Gap filter", value=False)
            config = {'or_bars': or_bars, 'entry_buffer_pct': buffer_pct,
                      'atr_multiplier': atr_mult, 'tp_multiplier': tp_mult,
                      'allow_long': allow_long, 'allow_short': allow_short,
                      'filter_day_of_week': f_dow, 'filter_volatility': f_vol, 'filter_gap': f_gap}

        else:
            atr_mult = st.slider("ATR Multiplier (SL)", 0.1, 2.0, 0.5, 0.1)
            tp_mult  = st.slider("TP Multiplier", 0.5, 5.0, 1.5, 0.5)
            config   = {'atr_multiplier': atr_mult, 'tp_multiplier': tp_mult}

    st.markdown("---")
    run_button = st.button("🚀 Run Backtest", type="primary", use_container_width=True)

# ============================================================================
# RUN
# ============================================================================

if run_button:
    with st.spinner(f"Loading {instrument} {required_tf} [{source}]..."):
        try:
            loader = UnifiedLoader(DATA_DIR)

            # Strategies that calculate indicators internally need full history
            # so EMA/ATR have proper warmup before the regime window starts.
            NEEDS_FULL_HISTORY = [1, 2, 3, 5, 6, 7]
            needs_full = strategy_num in NEEDS_FULL_HISTORY

            data = loader.load_for_strategy(
                strategy_num=strategy_num,
                instrument=instrument,
                source=source,
                start_date=start_date,
                end_date=end_date,
                full_history=needs_full,
            )
            if len(data) == 0:
                st.error("❌ No data in selected range!")
                st.stop()

            config['initial_capital'] = INITIAL_CAPITAL
            config['risk_per_trade']  = risk_pct
            config['regime_start']    = start_date
            config['regime_end']      = end_date
            if required_tf == '1H':
                config.setdefault('entry_time',     '14:00:00')
                config.setdefault('time_exit_hour', 20)

            strategy = build_strategy(strategy_num, config)

        except Exception as e:
            st.error(f"❌ Data error: {e}")
            import traceback
            st.code(traceback.format_exc(), language='python')
            st.stop()

    with st.spinner(f"Running {strategy_name}..."):
        try:
            trades_df, equity_df = strategy.run(data)
            st.session_state.update({
                'trades':        trades_df,
                'equity':        equity_df,
                'raw_data':      data,
                'strategy_name': strategy_name,
                'instrument':    instrument,
                'timeframe':     required_tf,
                'source':        source,
                'date_range':    f"{start_date} to {end_date}",
            })
        except Exception as e:
            st.error(f"❌ Strategy error: {e}")
            import traceback
            st.code(traceback.format_exc(), language='python')
            st.stop()

# ============================================================================
# RESULTS
# ============================================================================

if 'trades' in st.session_state and len(st.session_state['trades']) > 0:

    trades_df = st.session_state['trades']
    equity_df = st.session_state['equity']

    src_label = {'dukascopy': 'Dukascopy', 'new': 'New source'}.get(
        st.session_state.get('source', ''), ''
    )

    st.header(f"📊 {st.session_state['strategy_name']}")
    st.caption(
        f"{st.session_state['instrument']} | "
        f"{st.session_state.get('timeframe','?')} | "
        f"{src_label} | "
        f"{st.session_state['date_range']}"
    )

    wins   = trades_df[trades_df['pnl_dollars'] > 0]
    losses = trades_df[trades_df['pnl_dollars'] < 0]

    win_rate     = len(wins) / len(trades_df) * 100
    avg_rr       = trades_df['r_achieved'].mean()
    total_return = ((equity_df['equity'].iloc[-1] - INITIAL_CAPITAL) / INITIAL_CAPITAL * 100)
    final_equity = equity_df['equity'].iloc[-1]

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1: st.metric("Total Trades", len(trades_df))
    with c2: st.metric("Win Rate",     f"{win_rate:.1f}%")
    with c3: st.metric("Avg R:R",      f"{avg_rr:.2f}")
    with c4: st.metric("Total Return", f"{total_return:+.1f}%")
    with c5: st.metric("Final Equity", f"${final_equity:,.0f}")

    st.markdown("---")
    render_metrics_panel(trades_df, equity_df, INITIAL_CAPITAL)


    # Equity curve
    st.subheader("📈 Equity Curve")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05,
                        row_heights=[0.7, 0.3], subplot_titles=("Equity", "Drawdown"))

    fig.add_trace(go.Scatter(x=list(range(len(equity_df))), y=equity_df['equity'],
        name='Equity', line=dict(color='#10b981', width=2),
        fill='tonexty', fillcolor='rgba(16,185,129,0.1)'), row=1, col=1)
    fig.add_trace(go.Scatter(x=[0, len(equity_df)-1], y=[INITIAL_CAPITAL]*2,
        name='Starting Capital', line=dict(color='gray', width=1, dash='dash')), row=1, col=1)

    win_dates  = set(wins['date'].astype(str))
    loss_dates = set(losses['date'].astype(str))
    win_idx    = [i for i, d in enumerate(equity_df['date'].astype(str)) if d in win_dates]
    loss_idx   = [i for i, d in enumerate(equity_df['date'].astype(str)) if d in loss_dates]

    if win_idx:
        fig.add_trace(go.Scatter(x=win_idx, y=equity_df.iloc[win_idx]['equity'],
            mode='markers', name='Wins', marker=dict(color='#10b981', size=6, symbol='triangle-up')), row=1, col=1)
    if loss_idx:
        fig.add_trace(go.Scatter(x=loss_idx, y=equity_df.iloc[loss_idx]['equity'],
            mode='markers', name='Losses', marker=dict(color='#ef4444', size=6, symbol='triangle-down')), row=1, col=1)

    equity_df['Peak']     = equity_df['equity'].cummax()
    equity_df['Drawdown'] = (equity_df['equity'] - equity_df['Peak']) / equity_df['Peak'] * 100
    fig.add_trace(go.Scatter(x=list(range(len(equity_df))), y=equity_df['Drawdown'],
        name='Drawdown', line=dict(color='#ef4444', width=1),
        fill='tozeroy', fillcolor='rgba(239,68,68,0.2)'), row=2, col=1)

    fig.update_layout(height=600, hovermode='x unified', template='plotly_dark')
    st.plotly_chart(fig, use_container_width=True)
    st.markdown("---")

    # Trade viewer
    st.subheader("📅 Trade Viewer")
    trade_index = st.selectbox("Select Trade", range(len(trades_df)),
        format_func=lambda i: (
            f"#{i+1} | {trades_df.iloc[i]['date']} | "
            f"{trades_df.iloc[i]['direction']} | "
            f"{trades_df.iloc[i]['exit_reason']} | "
            f"${trades_df.iloc[i]['pnl_dollars']:.2f}"
        ))

    if trade_index is not None:
        trade = trades_df.iloc[trade_index]
        c1, c2, c3 = st.columns(3)
        with c1:
            st.metric("Direction",   trade['direction'])
            st.metric("Entry",       f"{trade['entry_price']:.2f}")
            st.metric("Exit",        f"{trade['exit_price']:.2f}")
        with c2:
            st.metric("Stop Loss",   f"{trade['sl_price']:.2f}")
            st.metric("Take Profit", f"{trade['tp_price']:.2f}")
            st.metric("Exit Reason", trade['exit_reason'])
        with c3:
            st.metric("P&L ($)",     f"${trade['pnl_dollars']:.2f}")
            st.metric("R Achieved",  f"{trade['r_achieved']:.2f}R")
            if 'atr' in trade.index:
                st.metric("ATR",     f"{trade['atr']:.1f}")

        raw      = st.session_state['raw_data']
        time_col = 'Time' if 'Time' in raw.columns else 'UTC'
        try:
            trade_date = pd.to_datetime(trade['date']).date()
            all_dates  = sorted(raw['Date'].unique())
            idx        = list(all_dates).index(trade_date)
            ctx_dates  = all_dates[max(0, idx-2): idx+2]
            ctx        = raw[raw['Date'].isin(ctx_dates)]

            fig_ctx = go.Figure()
            fig_ctx.add_trace(go.Candlestick(
                x=ctx[time_col], open=ctx['Open'], high=ctx['High'],
                low=ctx['Low'], close=ctx['Close'], name='Price'))
            td = ctx[ctx['Date'] == trade_date]
            if len(td) > 0:
                fig_ctx.add_vrect(x0=td[time_col].min(), x1=td[time_col].max(),
                    fillcolor="rgba(16,185,129,0.1)", line_width=0,
                    annotation_text="Trade Day", annotation_position="top left")
            fig_ctx.add_hline(y=trade['entry_price'], line_color='#3b82f6', line_dash='dash', annotation_text='Entry')
            fig_ctx.add_hline(y=trade['sl_price'],    line_color='#ef4444', line_dash='dot',  annotation_text='SL')
            fig_ctx.add_hline(y=trade['tp_price'],    line_color='#10b981', line_dash='dot',  annotation_text='TP')

            # Entry arrow
            entry_t = trade.get('entry_time_actual') or trade.get('entry_time')
            if entry_t and pd.notna(entry_t):
                fig_ctx.add_annotation(
                    x=pd.to_datetime(entry_t),
                    y=trade['entry_price'],
                    text='▲ ENTRY' if trade['direction'] == 'LONG' else '▼ ENTRY',
                    showarrow=True,
                    arrowhead=2,
                    arrowcolor='#3b82f6',
                    font=dict(color='#3b82f6', size=11),
                    ax=0, ay=30 if trade['direction'] == 'SHORT' else -30,
                )

            # Exit arrow
            exit_t = trade.get('exit_time')
            if exit_t and pd.notna(exit_t):
                exit_color = '#10b981' if trade['pnl_dollars'] > 0 else '#ef4444'
                exit_label = f"✕ {trade['exit_reason']}"
                fig_ctx.add_annotation(
                    x=pd.to_datetime(exit_t),
                    y=trade['exit_price'],
                    text=exit_label,
                    showarrow=True,
                    arrowhead=2,
                    arrowcolor=exit_color,
                    font=dict(color=exit_color, size=11),
                    ax=0, ay=-30 if trade['direction'] == 'LONG' else 30,
                )

            fig_ctx.update_layout(height=500, template='plotly_dark',
                xaxis_rangeslider_visible=False,
                title=f"{st.session_state['instrument']} | Trade #{trade_index+1} | {trade['direction']} | {trade['exit_reason']} | {trade['r_achieved']:.2f}R")
            st.plotly_chart(fig_ctx, use_container_width=True)
        except (ValueError, IndexError):
            st.info("Chart context not available for this trade.")

    st.markdown("---")

    # Trades table
    st.subheader("📋 All Trades")
    fmt = {col: f for col, f in [
        ('entry_price','${:.2f}'), ('sl_price','${:.2f}'), ('tp_price','${:.2f}'),
        ('exit_price','${:.2f}'),  ('pnl_dollars','${:.2f}'), ('r_achieved','{:.2f}R'),
        ('equity','${:,.2f}'),
    ] if col in trades_df.columns}

    st.dataframe(trades_df.style.format(fmt), use_container_width=True, height=400)
    st.download_button("💾 Download Trades CSV", data=trades_df.to_csv(index=False),
        file_name=f"{st.session_state['instrument']}_{strategy_name}_trades.csv", mime='text/csv')

elif 'trades' in st.session_state and len(st.session_state['trades']) == 0:
    st.warning("⚠️ Strategy ran but produced zero trades in the selected range.")
else:
    st.info("👈 Configure settings in the sidebar and click 'Run Backtest' to start")