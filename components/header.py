from __future__ import annotations

import html

import streamlit as st


def render_header(name: str, timestamp: str) -> None:
    st.markdown(
        f'<header class="main-header"><div><h1>{html.escape(name)}</h1><span class="fno-badge">F&amp;O</span></div><small>LAST UPDATED&nbsp; <b>{html.escape(timestamp)}</b></small></header>',
        unsafe_allow_html=True,
    )
