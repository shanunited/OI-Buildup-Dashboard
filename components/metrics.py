from __future__ import annotations

import streamlit as st

from utils.helpers import decimal, indian_number


def render_metrics(values: dict[str, float | None]) -> None:
    first = st.columns(4)
    first[0].metric("Total Call OI", indian_number(values["call_oi"]))
    first[1].metric("Total Put OI", indian_number(values["put_oi"]))
    first[2].metric("Total Call Change OI", indian_number(values["call_change_oi"]))
    first[3].metric("Total Put Change OI", indian_number(values["put_change_oi"]))
    second = st.columns(3)
    second[0].metric("PCR (OI)", decimal(values["pcr_oi"]))
    second[1].metric("PCR (Change OI)", decimal(values["pcr_change_oi"]))
    second[2].caption("PCR uses only the strikes visible in the selected range.")


def render_interpretation(values: dict[str, float | None]) -> None:
    st.subheader("OI concentration summary")
    left, right = st.columns(2)
    left.info(
        f"Potential Call OI concentration: **{indian_number(values['max_call_oi_strike'])}**\n\n"
        f"Potential Call OI addition: **{indian_number(values['max_call_change_strike'])}**"
    )
    right.info(
        f"Potential Put OI concentration: **{indian_number(values['max_put_oi_strike'])}**\n\n"
        f"Potential Put OI addition: **{indian_number(values['max_put_change_strike'])}**"
    )
    st.caption(
        "OI concentrations are contextual signals, not guaranteed support or resistance. "
        "Negative Change OI indicates unwinding."
    )
