"""
Metrics Panel
=============
Renders the full performance statistics section in Streamlit.
Import and call render_metrics_panel(trades_df, equity_df, initial_capital)
from streamlit_app.py after the basic summary row.
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from framework.metrics_engine import calculate_metrics, profit_factor_label


def render_metrics_panel(trades_df, equity_df, initial_capital=10000):
    """Render full metrics panel. Call this after your existing 5-col summary."""

    m = calculate_metrics(trades_df, equity_df, initial_capital)
    if not m:
        return

    st.markdown("---")

    # ── SECTION 1: Core Performance ───────────────────────────────────
    st.subheader("📐 Core Performance")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Expectancy (R)",  f"{m['expectancy_r']:+.4f}R",
                  help="Expected R per trade. Must be > 0 for a viable strategy.")
        st.metric("Expectancy ($)",  f"${m['expectancy_usd']:+.2f}",
                  help="Expected dollar profit per trade at current risk setting.")
    with c2:
        st.metric("Profit Factor",   profit_factor_label(m['profit_factor']),
                  help="Gross profit / gross loss. >1.5 is solid, >2.0 is strong.")
        st.metric("Total R",         f"{m['total_r']:+.2f}R")
    with c3:
        st.metric("Avg Win (R)",     f"{m['avg_win_r']:+.3f}R")
        st.metric("Avg Loss (R)",    f"{m['avg_loss_r']:+.3f}R")
    with c4:
        st.metric("Std Dev (R)",     f"{m['std_r']:.3f}R",
                  help="Consistency of returns. Lower = more predictable.")
        st.metric("Return / MaxDD",  f"{m['return_over_dd']:.2f}x",
                  help="Total return divided by max drawdown. Higher = better risk-adjusted.")

    st.markdown("---")

    # ── SECTION 2: Drawdown ───────────────────────────────────────────
    st.subheader("📉 Drawdown")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Max Drawdown",    f"{m['max_dd_pct']:.2f}%")
        st.metric("Max DD ($)",      f"${m['max_dd_usd']:,.2f}")
    with c2:
        st.metric("Avg Drawdown",    f"{m['avg_dd_pct']:.2f}%")
        st.metric("Gross Profit",    f"${m['gross_profit']:,.2f}")
    with c3:
        st.metric("Gross Loss",      f"${m['gross_loss']:,.2f}")
        st.metric("Total P&L",       f"${m['total_pnl']:+,.2f}")
    with c4:
        st.metric("Longest DD (trades)", m['max_recovery_trades'],
                  help="Most consecutive trades spent in drawdown before new equity high.")
        st.metric("Largest Win",     f"${m['largest_win']:,.2f}")

    st.markdown("---")

    # ── SECTION 3: Trade Distribution ────────────────────────────────
    st.subheader("📊 Trade Distribution")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Max Consec. Wins",   m['max_consec_wins'])
        st.metric("Avg Win Streak",     f"{m['avg_win_streak']:.1f}")
    with c2:
        st.metric("Max Consec. Losses", m['max_consec_losses'])
        st.metric("Avg Loss Streak",    f"{m['avg_loss_streak']:.1f}")
    with c3:
        st.metric("Trades / Month",     f"{m['trades_per_month']:.1f}")
        st.metric("Trades / Year",      f"{m['trades_per_year']:.1f}")
    with c4:
        st.metric("Largest Loss",       f"${m['largest_loss']:,.2f}")
        st.metric("Std Dev ($)",        f"${m['std_usd']:,.2f}",
                  help="Standard deviation of dollar P&L. High value = outlier-dependent.")

    st.markdown("---")

    # ── SECTION 4: Year-by-Year ───────────────────────────────────────
    st.subheader("📅 Year-by-Year Breakdown")

    if m['yearly']:
        yearly_df = pd.DataFrame(m['yearly'])
        yearly_df.columns = ['Year', 'Trades', 'Win Rate %', 'Avg R', 'Total R', 'P&L ($)', 'Profit Factor']

        # Colour the P&L column
        def colour_pnl(val):
            color = '#10b981' if val > 0 else '#ef4444' if val < 0 else 'gray'
            return f'color: {color}'

        st.dataframe(
            yearly_df.style
                .applymap(colour_pnl, subset=['P&L ($)', 'Total R'])
                .format({
                    'Win Rate %':   '{:.1f}%',
                    'Avg R':        '{:+.3f}R',
                    'Total R':      '{:+.2f}R',
                    'P&L ($)':      '${:+,.2f}',
                    'Profit Factor': '{:.2f}',
                }),
            use_container_width=True,
            hide_index=True,
        )

        # Quick bar chart of yearly P&L
        fig = go.Figure(go.Bar(
            x=[str(r['year']) for r in m['yearly']],
            y=[r['pnl_dollars'] for r in m['yearly']],
            marker_color=['#10b981' if r['pnl_dollars'] >= 0 else '#ef4444'
                          for r in m['yearly']],
            text=[f"${r['pnl_dollars']:+,.0f}" for r in m['yearly']],
            textposition='outside',
        ))
        fig.update_layout(
            title='Annual P&L',
            height=300,
            template='plotly_dark',
            showlegend=False,
            yaxis_title='P&L ($)',
        )
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("---")

    # ── SECTION 5: Exit & Direction breakdown ────────────────────────
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("🚪 Exit Reasons")
        exit_rows = []
        for reason, stats in m['exit_breakdown'].items():
            exit_rows.append({
                'Exit':     reason,
                'Count':    stats['count'],
                '%':        f"{stats['pct']:.1f}%",
                'Win Rate': f"{stats['win_rate']:.1f}%",
                'Avg R':    f"{stats['avg_r']:+.3f}R",
            })
        if exit_rows:
            st.dataframe(pd.DataFrame(exit_rows), use_container_width=True, hide_index=True)

    with col_right:
        st.subheader("↕️ Direction")
        dir_rows = []
        for direction, stats in m['direction_breakdown'].items():
            dir_rows.append({
                'Direction': direction,
                'Count':     stats['count'],
                'Win Rate':  f"{stats['win_rate']:.1f}%",
                'Avg R':     f"{stats['avg_r']:+.3f}R",
                'Total R':   f"{stats['total_r']:+.2f}R",
            })
        if dir_rows:
            st.dataframe(pd.DataFrame(dir_rows), use_container_width=True, hide_index=True)