import json
from pathlib import Path
import math
from typing import Dict, Any
from datetime import time

import streamlit as st
import plotly.graph_objects as go

from scheduler import (
    build_corridor_from_dict,
    Corridor,
    Train,
    optimize_overtake,
    free_run_schedule,
    min_to_str,
)


st.set_page_config(page_title="Rail Overtake Planner", layout="wide")
st.title("Rail Overtake Planner – Shatabdi vs Passenger")
st.caption("Plan station holds to let high-priority trains pass with minimal delays")


@st.cache_data
def load_corridor() -> Corridor:
    data_path = Path(__file__).parent / "data_corridor.json"
    data: Dict[str, Any] = json.loads(data_path.read_text(encoding="utf-8"))
    return build_corridor_from_dict(data.get("name", "Corridor"), data)


def station_options(corr: Corridor):
    return [f"{i:02d} | {s.code} – {s.name} ({s.km:.0f} km)" for i, s in enumerate(corr.stations)]


def get_station_index_from_label(label: str) -> int:
    return int(label.split("|")[0].strip())


def plot_timetable(corr: Corridor, sch_h, sch_l, title: str):
    # Build time-distance lines using real kms from corridor
    def to_xy(schedule, color, name):
        xs = []
        ys = []
        texts = []
        # Traverse station entries
        for i in range(1, len(schedule.entries)):
            prev = schedule.entries[i - 1]
            cur = schedule.entries[i]
            km0 = corr.stations[prev.station_index].km
            km1 = corr.stations[cur.station_index].km
            t0 = prev.departure_min
            t1 = cur.arrival_min
            xs += [t0, t1]
            ys += [km0, km1]
            texts += [f"{prev.station_code}->{cur.station_code}", f"{prev.station_code}->{cur.station_code}"]
            # Hold at station (flat)
            if cur.departure_min - cur.arrival_min > 1e-6:
                xs += [cur.arrival_min, cur.departure_min]
                ys += [km1, km1]
                texts += [f"Hold @ {cur.station_code}", f"Hold @ {cur.station_code}"]
        return xs, ys, texts

    fig = go.Figure()
    xs, ys, texts = to_xy(sch_l, "#2ca02c", sch_l.train.name)
    fig.add_trace(
        go.Scatter(x=xs, y=ys, mode="lines", name=sch_l.train.name, line=dict(color="#2ca02c", width=3), text=texts, hoverinfo="text+x+y")
    )
    xs, ys, texts = to_xy(sch_h, "#d62728", sch_h.train.name)
    fig.add_trace(
        go.Scatter(x=xs, y=ys, mode="lines", name=sch_h.train.name, line=dict(color="#d62728", width=3), text=texts, hoverinfo="text+x+y")
    )

    # Format axes
    fig.update_layout(
        title=title,
        xaxis_title="Time (minutes since midnight)",
        yaxis_title="Distance (km)",
        height=600,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=60, b=40),
    )
    # Station markers and labels
    for s in corr.stations:
        fig.add_hline(y=s.km, line=dict(color="#cccccc", dash="dot"))
    return fig


def main():
    corr = load_corridor()

    left, right = st.columns([1, 1])
    with left:
        st.subheader("Corridor")
        st.write(f"{corr.name}")
        st.dataframe(
            {
                "#": list(range(len(corr.stations))),
                "Code": [s.code for s in corr.stations],
                "Name": [s.name for s in corr.stations],
                "KM": [s.km for s in corr.stations],
                "Loop": ["Yes" if s.has_loop else "No" for s in corr.stations],
            },
            use_container_width=True,
            hide_index=True,
        )

    with right:
        st.subheader("Controls")
        st.markdown("Set two trains: High priority (Shatabdi) and Low priority (Passenger)")

        # Train starts
        start_low_label = st.selectbox(
            "Low train start station",
            station_options(corr),
            index=1,  # GZB
        )
        start_high_label = st.selectbox(
            "High train start station",
            station_options(corr),
            index=0,  # DLI
        )
        sidx_low = get_station_index_from_label(start_low_label)
        sidx_high = get_station_index_from_label(start_high_label)

        # Times
        t_low = st.time_input("Low train start time", value=time(7, 50), key="tlow")
        t_high = st.time_input("High train start time", value=time(8, 0), key="thigh")
        t_low_min = (t_low.hour * 60 + t_low.minute)
        t_high_min = (t_high.hour * 60 + t_high.minute)

        # Speeds
        v_low = st.slider("Low train speed (km/h)", min_value=40, max_value=90, value=60, step=5)
        v_high = st.slider("High train speed (km/h)", min_value=70, max_value=140, value=110, step=5)

        # Safety buffers
        headway = st.slider("Headway buffer for pass (min)", min_value=2, max_value=15, value=5, step=1)
        clear_time = st.slider("Additional pass clearance (min)", min_value=0, max_value=10, value=0, step=1)

        # Names
        name_high = st.text_input("High-priority train name", value="Shatabdi")
        name_low = st.text_input("Low-priority train name", value="Passenger XYZ")

    # Build trains
    train_high = Train(
        name_high, "high", speed_kmph=float(v_high), start_station_index=int(sidx_high), start_time_min=int(t_high_min)
    )
    train_low = Train(
        name_low, "low", speed_kmph=float(v_low), start_station_index=int(sidx_low), start_time_min=int(t_low_min)
    )

    # Optimize
    plan = optimize_overtake(corr, train_high, train_low, headway_min=float(headway), pass_clear_min=float(clear_time))

    st.subheader("Suggested Action")
    if plan.feasible and plan.hold_station_index is not None:
        s = corr.stations[plan.hold_station_index]
        st.success(
            f"Hold low-priority train at {s.code} – {s.name}. Low delay: {plan.low_delay_min:.1f} min. High delay: {plan.high_delay_min:.1f} min."
        )
    elif plan.feasible:
        st.info(plan.reason)
    else:
        st.error(plan.reason)

    # Free-run comparison
    free_h = free_run_schedule(corr, train_high)
    free_l = free_run_schedule(corr, train_low)

    # Plots
    st.subheader("Time–Distance Diagram")
    fig1 = plot_timetable(corr, plan.schedule_high, plan.schedule_low, title="Optimized Schedules")
    st.plotly_chart(fig1, use_container_width=True)

    with st.expander("Compare with Free-Run (no holds)"):
        fig2 = plot_timetable(corr, free_h, free_l, title="Free-Run Schedules")
        st.plotly_chart(fig2, use_container_width=True)

    # Tables
    def schedule_table(corr: Corridor, sch):
        return {
            "Station": [f"{e.station_code} – {e.station_name}" for e in sch.entries],
            "KM": [corr.stations[e.station_index].km for e in sch.entries],
            "Arr": [min_to_str(e.arrival_min) for e in sch.entries],
            "Dep": [min_to_str(e.departure_min) for e in sch.entries],
        }

    st.subheader("Schedules")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**{plan.schedule_low.train.name} (Low)**")
        st.dataframe(schedule_table(corr, plan.schedule_low), use_container_width=True, hide_index=True)
    with c2:
        st.markdown(f"**{plan.schedule_high.train.name} (High)**")
        st.dataframe(schedule_table(corr, plan.schedule_high), use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
