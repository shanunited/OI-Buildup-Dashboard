from __future__ import annotations

import streamlit as st


RANGES = {"3 Strikes": 3, "5 Strikes": 5, "7 Strikes": 7}
REFRESH_RATES = {"Off": None, "1 minute": 60, "3 minutes": 180, "5 minutes": 300}
CHART_SAMPLING = {"5 min": 5, "15 min": 15, "30 min": 30}


def render_brand() -> None:
    st.markdown('<div class="sidebar-brand"><strong>OI ANALYTICS</strong><span>Options Dashboard</span></div>', unsafe_allow_html=True)


def render_footer() -> None:
    st.markdown('<div class="sidebar-footer">QUICK ACCESS<br><span>NIFTY 50&nbsp;&nbsp; BANK NIFTY&nbsp;&nbsp; SENSEX</span></div>', unsafe_allow_html=True)
