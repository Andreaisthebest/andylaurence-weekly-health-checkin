"""
Weekly Health Dashboard (v3)
"""

from __future__ import annotations

from typing import Optional, Tuple

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

CLIENT_ID = st.secrets["CLIENT_ID"]
CLIENT_SECRET = st.secrets["CLIENT_SECRET"]
SHEETS_REFRESH_TOKEN = st.secrets["SHEETS_REFRESH_TOKEN"]

DATA_SPREADSHEET_ID = "1nN5zg7MSF77pplDeMJdSmHkYzhEj8EIUBJpVxeux-Jk"
DATA_SHEET_NAME = "Form Responses 1"
COACHING_SPREADSHEET_ID = "17oj7S6M8o0QP45pbmfVWqoDm81BdXG15Y6hwWDdemig"
COACHING_SHEET_NAME = "Form Responses 1"

TOKEN_URL = "https://oauth2.googleapis.com/token"
SHEETS_BASE = "https://sheets.googleapis.com/v4"

COLS = {
    "timestamp": 0, "strength": 1, "cardio": 2, "active_minutes": 3,
    "active_daily_avg": 4, "weekly_steps": 5, "steps_daily_avg": 6,
    "weekly_cal_burn": 7, "daily_cal_in": 8, "daily_cal_out": 9,
    "cal_diff": 10, "protein": 11, "avg_weight": 12, "weight_diff": 13,
    "blood_pressure": 14, "vitamins": 15, "water": 16, "fasts": 17,
    "hormonal": 18, "weekly_cal_in": 19, "cal_analysis": 20,
    "date_range": 21, "daily_carbs": 22, "daily_fat": 23,
}

GOALS = {
    "weekly_steps": (50000, True),
    "weekly_active": (150, True),
    "daily_cal_in": (1800, False),
    "daily_cal_out": (1800, True),
    "weekly_cal_burn": (13000, True),
    "cal_diff": (0, True),
    "protein": (80, False),
    "strength": (4, True),
    "cardio": (2, True),
    "fasts": (5, True),
}


def get_sheets_token() -> str:
    resp = requests.post(
        TOKEN_URL,
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "refresh_token": SHEETS_REFRESH_TOKEN,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


@st.cache_data(ttl=30)
def load_sheet_data() -> pd.DataFrame:
    token = get_sheets_token()
    url = f"{SHEETS_BASE}/spreadsheets/{DATA_SPREADSHEET_ID}/values/{DATA_SHEET_NAME}?majorDimension=ROWS"
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    values = resp.json().get("values", [])
    if not values:
        return pd.DataFrame()

    max_cols = max(len(r) for r in values)
    padded = [r + [""] * (max_cols - len(r)) for r in values]
    header = padded[0]
    data = padded[1:]
    df = pd.DataFrame(data, columns=header[:max_cols] if header else range(max_cols))

    def col(idx: int) -> pd.Series:
        if idx < df.shape[1]:
            return df.iloc[:, idx]
        return pd.Series([None] * len(df))

    out = pd.DataFrame()
    out["timestamp"] = col(COLS["timestamp"])
    out["date_range"] = col(COLS["date_range"]) if COLS["date_range"] < df.shape[1] else ""
    out["strength"] = pd.to_numeric(col(COLS["strength"]), errors="coerce")
    out["cardio"] = pd.to_numeric(col(COLS["cardio"]), errors="coerce")
    out["active_minutes"] = pd.to_numeric(col(COLS["active_minutes"]), errors="coerce")
    out["weekly_steps"] = pd.to_numeric(col(COLS["weekly_steps"]), errors="coerce")
    out["steps_daily_avg"] = pd.to_numeric(col(COLS["steps_daily_avg"]), errors="coerce")
    out["weekly_cal_burn"] = pd.to_numeric(col(COLS["weekly_cal_burn"]), errors="coerce")
    out["daily_cal_in"] = pd.to_numeric(col(COLS["daily_cal_in"]), errors="coerce")
    out["daily_cal_out"] = pd.to_numeric(col(COLS["daily_cal_out"]), errors="coerce")
    out["cal_diff"] = pd.to_numeric(col(COLS["cal_diff"]), errors="coerce")
    protein_raw = col(COLS["protein"]).astype(str).str.extract(r"([\d.]+)", expand=False)
    out["protein"] = pd.to_numeric(protein_raw, errors="coerce")
    out["avg_weight"] = pd.to_numeric(col(COLS["avg_weight"]), errors="coerce")
    out["vitamins"] = pd.to_numeric(col(COLS["vitamins"]), errors="coerce")
    out["water"] = pd.to_numeric(col(COLS["water"]), errors="coerce")
    out["fasts"] = pd.to_numeric(col(COLS["fasts"]), errors="coerce")
    out["hormonal"] = col(COLS["hormonal"])
    out["weekly_cal_in"] = pd.to_numeric(col(COLS["weekly_cal_in"]), errors="coerce")
    out["daily_carbs"] = pd.to_numeric(col(COLS["daily_carbs"]), errors="coerce") if COLS["daily_carbs"] < df.shape[1] else None
    out["daily_fat"] = pd.to_numeric(col(COLS["daily_fat"]), errors="coerce") if COLS["daily_fat"] < df.shape[1] else None

    out["ts"] = pd.to_datetime(out["timestamp"], errors="coerce")
    # Keep Sheet order: last row in the spreadsheet = most recent week
    out["_sheet_order"] = range(len(out))
    out = out.sort_values("_sheet_order").drop(columns=["_sheet_order"]).reset_index(drop=True)
    return out


def format_date_range(raw: str) -> str:
    if not raw or not isinstance(raw, str):
        return ""
    raw = raw.strip()
    for sep in [" to ", " – ", " - ", "–", "-"]:
        if sep in raw:
            parts = [p.strip() for p in raw.split(sep) if p.strip()]
            if len(parts) == 2:
                formatted = []
                for p in parts:
                    try:
                        d = pd.to_datetime(p)
                        formatted.append(d.strftime("%m/%d/%Y"))
                    except Exception:
                        formatted.append(p)
                return f"{formatted[0]} – {formatted[1]}"
    return raw


def save_coaching_answers(date_range, highlight, worked, didnt, learned, next_focus):
    token = get_sheets_token()
    # First column = week date range, then the five answers
    row = [date_range, highlight, worked, didnt, learned, next_focus]
    url = f"{SHEETS_BASE}/spreadsheets/{COACHING_SPREADSHEET_ID}/values/{COACHING_SHEET_NAME}:append"
    params = {"valueInputOption": "USER_ENTERED", "insertDataOption": "INSERT_ROWS"}
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    body = {"values": [row]}
    resp = requests.post(url, headers=headers, params=params, json=body, timeout=30)
    if resp.status_code >= 400:
        raise RuntimeError(f"Could not save coaching answers: {resp.text}")


def met_goal(value, goal: float, higher_is_better: bool) -> Optional[bool]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return (value >= goal) if higher_is_better else (value <= goal)


def goal_card(title, value, goal, unit="", higher_is_better=True):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        st.markdown(
            f'<div style="background:linear-gradient(135deg,#667eea22,#764ba222);border-radius:16px;padding:18px 16px;margin-bottom:8px;border:1px solid #667eea44;">'
            f'<div style="font-size:0.85rem;color:#aaa;margin-bottom:4px;">{title}</div>'
            f'<div style="font-size:1.6rem;font-weight:700;color:#888;">—</div>'
            f'<div style="font-size:0.8rem;color:#666;">Goal {"≥" if higher_is_better else "≤"}{goal:g}{unit}</div></div>',
            unsafe_allow_html=True,
        )
        return

    met = met_goal(value, goal, higher_is_better)
    if higher_is_better:
        pct = min((value / goal) * 100, 150) if goal else 0
    else:
        pct = min((goal / value) * 100, 150) if value else 100

    if met:
        bg, status = "linear-gradient(135deg,#11998e,#38ef7d)", "On track"
    elif pct >= 80:
        bg, status = "linear-gradient(135deg,#f2994a,#f2c94c)", "Close"
    else:
        bg, status = "linear-gradient(135deg,#eb3349,#f45c43)", "Behind"

    delta = value - goal
    delta_str = f"+{delta:,.0f}" if delta >= 0 else f"{delta:,.0f}"
    goal_label = f"{'≥' if higher_is_better else '≤'}{goal:g}{unit}"

    st.markdown(
        f'<div style="background:{bg};border-radius:16px;padding:18px 16px;margin-bottom:8px;color:white;box-shadow:0 4px 15px rgba(0,0,0,0.15);">'
        f'<div style="font-size:0.85rem;opacity:0.9;margin-bottom:4px;">{title}</div>'
        f'<div style="font-size:1.7rem;font-weight:700;line-height:1.1;">{value:,.0f}<span style="font-size:1rem;opacity:0.85;">{unit}</span></div>'
        f'<div style="font-size:0.8rem;margin-top:6px;opacity:0.95;">Goal {goal_label} · {delta_str}{unit} · {status}</div>'
        f'<div style="background:rgba(255,255,255,0.25);border-radius:8px;height:6px;margin-top:10px;">'
        f'<div style="background:white;border-radius:8px;height:6px;width:{min(pct,100):.0f}%;"></div></div></div>',
        unsafe_allow_html=True,
    )


def compute_score(latest) -> Tuple[int, int]:
    checks = [
        ("weekly_steps", latest.get("weekly_steps")),
        ("weekly_active", latest.get("active_minutes")),
        ("daily_cal_in", latest.get("daily_cal_in")),
        ("daily_cal_out", latest.get("daily_cal_out")),
        ("weekly_cal_burn", latest.get("weekly_cal_burn")),
        ("cal_diff", latest.get("cal_diff")),
        ("protein", latest.get("protein")),
        ("strength", latest.get("strength")),
        ("cardio", latest.get("cardio")),
        ("fasts", latest.get("fasts")),
    ]
    hits = 0
    total = 0
    for key, val in checks:
        goal, higher = GOALS[key]
        result = met_goal(val, goal, higher)
        if result is not None:
            total += 1
            if result:
                hits += 1
    return hits, total if total else 10


def build_motivational_advice(latest, score_hits, score_total) -> str:
    steps = latest.get("weekly_steps")
    active = latest.get("active_minutes")
    cal_diff = latest.get("cal_diff")
    protein = latest.get("protein")

    wins = []
    focus = []

    if steps is not None and not pd.isna(steps):
        if steps >= GOALS["weekly_steps"][0]:
            wins.append("your step count")
        else:
            focus.append("steps")
    if active is not None and not pd.isna(active):
        if active >= GOALS["weekly_active"][0]:
            wins.append("your active minutes")
        else:
            focus.append("heart-rate training")
    if cal_diff is not None and not pd.isna(cal_diff):
        if cal_diff >= 0:
            wins.append("a positive calorie balance")
        else:
            focus.append("calorie balance")
    if protein is not None and not pd.isna(protein):
        if protein <= GOALS["protein"][0]:
            wins.append("keeping protein in range")
        else:
            focus.append("protein")

    ratio = score_hits / score_total if score_total else 0

    if ratio >= 0.8:
        opener = f"You scored **{score_hits}/{score_total}** this week — that's excellent work."
    elif ratio >= 0.5:
        opener = f"You scored **{score_hits}/{score_total}** this week. Solid foundation with clear room to level up."
    else:
        opener = f"You scored **{score_hits}/{score_total}** this week. Every week is a fresh start — and you already know what to focus on."

    if wins and focus:
        mid = f" Celebrate {wins[0]}. Then put clean energy into improving {focus[0]} next week."
    elif wins:
        mid = f" Keep protecting {wins[0]} — consistency is the real superpower."
    elif focus:
        mid = f" Zoom in on {focus[0]} next week. Small daily actions compound fast."
    else:
        mid = " Show up again next week. Progress loves consistency."

    closer = " You've got this — one focused week at a time."
    return opener + mid + closer


def timeline_chart(recent, y_col, title, goal=None, color="#667eea", bar=False):
    labels = recent["label"]
    values = recent[y_col]
    fig = go.Figure()
    if bar:
        fig.add_trace(go.Bar(x=labels, y=values, name=title, marker_color=color, marker_line_width=0))
    else:
        fig.add_trace(go.Scatter(
            x=labels, y=values, name=title, mode="lines+markers",
            line=dict(color=color, width=3), marker=dict(size=8, color=color),
            fill="tozeroy", fillcolor="rgba(102,126,234,0.12)",
        ))
    if goal is not None:
        fig.add_hline(y=goal, line_dash="dash", line_color="#e74c3c", line_width=2,
                      annotation_text=f"Goal {goal:g}", annotation_position="top left",
                      annotation_font_color="#e74c3c")
    fig.update_layout(
        height=320, margin=dict(l=10, r=10, t=40, b=10),
        title=dict(text=title, font=dict(size=16)),
        xaxis_title="", yaxis_title="",
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified", showlegend=False,
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(showgrid=True, gridcolor="rgba(0,0,0,0.06)")
    st.plotly_chart(fig, use_container_width=True)


def main():
    st.set_page_config(page_title="Weekly Health Dashboard", page_icon="💪", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1rem; padding-bottom: 2rem; }
        h1 { font-weight: 800 !important; }

        /* Mobile layout */
        @media (max-width: 768px) {
          .block-container {
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
            padding-top: 0.75rem !important;
          }
          h1 { font-size: 1.5rem !important; line-height: 1.25 !important; }
          h3 { font-size: 1.05rem !important; }
          p, label, .stMarkdown { font-size: 0.95rem !important; }

          /* Stack columns so goal cards are full width */
          [data-testid="stHorizontalBlock"] {
            flex-direction: column !important;
            gap: 0.5rem !important;
          }
          [data-testid="column"] {
            width: 100% !important;
            flex: 1 1 100% !important;
            min-width: 100% !important;
          }

          /* Slightly tighter cards */
          div[style*="border-radius:16px"] {
            margin-bottom: 0.4rem !important;
          }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("# 💪 Weekly Health Dashboard")
    st.caption("Live from your Google Sheet · Updated by the Monday automation")

    with st.spinner("Loading data..."):
        try:
            df = load_sheet_data()
        except Exception as e:
            st.error(f"Could not load sheet: {e}")
            st.stop()

    if st.button("Refresh data"):
        st.cache_data.clear()
        st.rerun()

    if df.empty:
        st.warning("No data found in the sheet yet.")
        st.stop()

    latest = df.iloc[-1]
    st.write("DEBUG latest timestamp:", latest.get("timestamp"))
    st.write("DEBUG latest date_range:", latest.get("date_range"))
    period_raw = latest.get("date_range") or ""
    period = format_date_range(str(period_raw)) if period_raw else str(latest.get("timestamp", ""))

    score_hits, score_total = compute_score(latest)

    st.markdown(f"### Latest week · {period}")

    st.markdown(
        f'<div style="display:inline-block;background:linear-gradient(135deg,#667eea,#764ba2);color:white;'
        f'border-radius:999px;padding:8px 20px;font-weight:700;font-size:1.1rem;margin-bottom:12px;">'
        f'Week score: {score_hits} / {score_total}</div>',
        unsafe_allow_html=True,
    )

    r1 = st.columns(5)
    with r1[0]:
        goal_card("Weekly Steps", latest.get("weekly_steps"), GOALS["weekly_steps"][0], "", GOALS["weekly_steps"][1])
    with r1[1]:
        goal_card("Active Zone Min", latest.get("active_minutes"), GOALS["weekly_active"][0], " min", GOALS["weekly_active"][1])
    with r1[2]:
        goal_card("Daily Cal In", latest.get("daily_cal_in"), GOALS["daily_cal_in"][0], " kcal", GOALS["daily_cal_in"][1])
    with r1[3]:
        goal_card("Daily Cal Out", latest.get("daily_cal_out"), GOALS["daily_cal_out"][0], " kcal", GOALS["daily_cal_out"][1])
    with r1[4]:
        goal_card("Weekly Cal Out", latest.get("weekly_cal_burn"), GOALS["weekly_cal_burn"][0], " kcal", GOALS["weekly_cal_burn"][1])

    r2 = st.columns(5)
    with r2[0]:
        goal_card("Protein / day", latest.get("protein"), GOALS["protein"][0], " g", GOALS["protein"][1])
    with r2[1]:
        goal_card("Strength", latest.get("strength"), GOALS["strength"][0], " sessions", GOALS["strength"][1])
    with r2[2]:
        goal_card("Cardio", latest.get("cardio"), GOALS["cardio"][0], " sessions", GOALS["cardio"][1])
    with r2[3]:
        goal_card("16h+ Fasts", latest.get("fasts"), GOALS["fasts"][0], "", GOALS["fasts"][1])
    with r2[4]:
        goal_card("Cal Diff (Out − In)", latest.get("cal_diff"), GOALS["cal_diff"][0], " kcal", GOALS["cal_diff"][1])

    st.markdown("### ✨ Performance summary")
    summary = build_motivational_advice(latest, score_hits, score_total)
    st.markdown(
        f'<div style="background:linear-gradient(135deg,#667eea15,#764ba215);border-left:4px solid #667eea;'
        f'border-radius:12px;padding:18px 22px;margin-bottom:12px;font-size:1.05rem;line-height:1.55;">'
        f'{summary}</div>',
        unsafe_allow_html=True,
    )

    st.markdown("### 📈 Trends over recent weeks")
    recent = df.tail(16).copy()
    recent["label"] = recent["date_range"].astype(str).map(
        lambda x: format_date_range(x) if x and x != "nan" else ""
    )
    recent.loc[recent["label"] == "", "label"] = recent["timestamp"].astype(str)

    c1, c2 = st.columns(2)
    with c1:
        timeline_chart(recent, "weekly_steps", "Weekly Steps", GOALS["weekly_steps"][0], color="#667eea")
    with c2:
        timeline_chart(recent, "active_minutes", "Active Zone Minutes", GOALS["weekly_active"][0], color="#f093fb", bar=True)

    c3, c4 = st.columns(2)
    with c3:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=recent["label"], y=recent["daily_cal_in"], name="Cal In", mode="lines+markers",
                                 line=dict(color="#43e97b", width=3), marker=dict(size=7)))
        fig.add_trace(go.Scatter(x=recent["label"], y=recent["daily_cal_out"], name="Cal Out", mode="lines+markers",
                                 line=dict(color="#fa709a", width=3), marker=dict(size=7)))
        fig.add_hline(y=GOALS["daily_cal_in"][0], line_dash="dash", line_color="#e74c3c",
                      annotation_text="In goal ≤1800", annotation_font_color="#e74c3c")
        fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10), title="Daily Calories In vs Out",
                          plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", hovermode="x unified",
                          legend=dict(orientation="h", y=1.12))
        fig.update_xaxes(showgrid=False)
        fig.update_yaxes(showgrid=True, gridcolor="rgba(0,0,0,0.06)")
        st.plotly_chart(fig, use_container_width=True)
    with c4:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=recent["label"], y=recent["weekly_cal_burn"],
            name="Weekly Calories Out", mode="lines+markers",
            line=dict(color="#4facfe", width=3),
            marker=dict(size=8, color="#4facfe"),
            fill="tozeroy", fillcolor="rgba(79,172,254,0.12)",
        ))
        fig.add_hline(
            y=GOALS["weekly_cal_burn"][0], line_dash="dash", line_color="#e74c3c",
            line_width=2, annotation_text="Goal 13000", annotation_position="top left",
            annotation_font_color="#e74c3c",
        )
        fig.update_layout(
            height=320, margin=dict(l=10, r=10, t=40, b=10),
            title=dict(text="Weekly Calories Out", font=dict(size=16)),
            xaxis_title="", yaxis_title="",
            yaxis=dict(range=[11000, 17000]),
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            hovermode="x unified", showlegend=False,
        )
        fig.update_xaxes(showgrid=False)
        fig.update_yaxes(showgrid=True, gridcolor="rgba(0,0,0,0.06)")
        st.plotly_chart(fig, use_container_width=True)
    c5, c6 = st.columns(2)
    with c5:
        timeline_chart(recent, "protein", "Daily Protein (g)", GOALS["protein"][0], color="#a18cd1")
    with c6:
        fig = go.Figure()
        fig.add_trace(go.Bar(x=recent["label"], y=recent["strength"], name="Strength", marker_color="#667eea"))
        fig.add_trace(go.Bar(x=recent["label"], y=recent["cardio"], name="Cardio", marker_color="#f093fb"))
        fig.add_hline(y=GOALS["strength"][0], line_dash="dash", line_color="#667eea", annotation_text="Strength goal")
        fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10), title="Strength & Cardio Sessions",
                          barmode="group", plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                          legend=dict(orientation="h", y=1.12))
        fig.update_xaxes(showgrid=False)
        fig.update_yaxes(showgrid=True, gridcolor="rgba(0,0,0,0.06)")
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("### 🎯 Weekly coaching")
    st.write("Reflect on the week. Answers are saved to your coaching spreadsheet.")

    # Track whether this session already submitted
    if "coaching_submitted" not in st.session_state:
        st.session_state.coaching_submitted = False

    if st.session_state.coaching_submitted:
        st.success("Your coaching answers were saved.")
        if st.button("Write another reflection"):
            st.session_state.coaching_submitted = False
            st.rerun()
    else:
        with st.form("coaching_form", clear_on_submit=True):
            highlight = st.text_area("Highlight of the week", height=70)
            worked = st.text_area("What worked well?", height=70)
            didnt = st.text_area("What didn't work well?", height=70)
            learned = st.text_area("What did I learn?", height=70)
            next_focus = st.text_area("What are my goals / focus next week?", height=70)
            submitted = st.form_submit_button("Save answers & get advice", type="primary")

        if submitted:
            try:
                save_coaching_answers(
                    str(period),
                    highlight.strip(),
                    worked.strip(),
                    didnt.strip(),
                    learned.strip(),
                    next_focus.strip(),
                )
                st.session_state.coaching_submitted = True
                st.session_state.coaching_advice = build_motivational_advice(
                    latest, score_hits, score_total
                )
                st.rerun()
            except Exception as e:
                st.warning(f"Could not save to coaching sheet: {e}")

    # Show advice after a successful save
    if st.session_state.get("coaching_advice"):
        st.markdown("#### Advice")
        st.markdown(
            f'<div style="background:linear-gradient(135deg,#11998e15,#38ef7d15);border-left:4px solid #11998e;'
            f'border-radius:12px;padding:16px 20px;font-size:1.05rem;line-height:1.55;">'
            f'{st.session_state.coaching_advice}</div>',
            unsafe_allow_html=True,
        )
        st.caption("Motivational guidance based on your numbers — not medical advice.")


    with st.expander("Full history (last 20 weeks)"):
        show_cols = ["timestamp", "date_range", "weekly_steps", "active_minutes",
                     "daily_cal_in", "daily_cal_out", "weekly_cal_burn", "cal_diff", "protein",
                     "strength", "cardio", "fasts"]
        available = [c for c in show_cols if c in df.columns]
        st.dataframe(df[available].tail(20), use_container_width=True)


if __name__ == "__main__":
    main()
