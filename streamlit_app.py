"""Streamlit version of the E-Commerce Sales Analytics dashboard.

Run:  streamlit run streamlit_app.py

It reuses analytics.py (data + KPIs) and chatbot.py (Gemini / built-in analyst),
so the numbers and chatbot answers are identical to the FastAPI version.
"""
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import analytics
import chatbot
import plot3d

PALETTE = ["#55e2d1", "#7795ff", "#a58aff", "#ffb86b", "#f17f9b", "#76c8ff", "#b9d47b", "#e1a6ff"]
SUGGESTIONS = [
    "Which state has the highest sales?",
    "Which category is most profitable?",
    "Top 5 products by revenue",
    "Most used payment mode",
    "Monthly sales trend",
    "Compare Electronics vs Clothing",
    "Give me an overview",
]
WELCOME = "Hi! Ask me anything about the sales data: states, categories, products, payments, trends or comparisons."

st.set_page_config(page_title="E-Commerce Sales Analytics", page_icon="📊", layout="wide")


# --------------------------------------------------------------------------
# Setup
# --------------------------------------------------------------------------
def bridge_gemini_key() -> None:
    """Use GEMINI_API_KEY from Streamlit secrets (Community Cloud) or the environment."""
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:  # no secrets file: perfectly fine, the key is optional
        key = ""
    if key and not os.getenv("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = str(key)


@st.cache_data(show_spinner="Loading data…")
def get_data() -> pd.DataFrame:
    return analytics.load_data().copy()


def style(fig: go.Figure, height: int = 340) -> go.Figure:
    fig.update_layout(
        template="plotly_dark", height=height, margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=-0.15), font=dict(size=12),
    )
    return fig


def bar3d_figure(rows, cols, values, unit: str, color_by: str) -> go.Figure:
    """3D bar chart: one Mesh3d trace per colour group, with hover text on every bar."""
    meshes = plot3d.build_meshes(values, color_by)
    traces = []
    for mesh in meshes:
        group = mesh["group"]
        text = [
            f"<b>{rows[r]} · {cols[c]}</b><br>{unit}: {analytics.inr(values[r][c])}"
            for r, c in mesh["cell"]
        ]
        traces.append(go.Mesh3d(
            x=mesh["x"], y=mesh["y"], z=mesh["z"], i=mesh["i"], j=mesh["j"], k=mesh["k"],
            color=PALETTE[group % len(PALETTE)], flatshading=True, opacity=1.0,
            name=str(cols[group] if color_by == "col" else rows[group]), showlegend=True,
            text=text, hoverinfo="text",
            lighting=dict(ambient=0.55, diffuse=0.85, specular=0.1),
        ))
    n_rows, n_cols = len(rows), len(cols)
    longest = max(n_rows, n_cols)
    fig = go.Figure(traces)
    fig.update_layout(
        template="plotly_dark", height=560, margin=dict(l=0, r=0, t=10, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=0.02),
        scene=dict(
            xaxis=dict(title="", tickvals=[c + 0.5 for c in range(n_cols)], ticktext=[str(c) for c in cols], backgroundcolor="rgba(0,0,0,0)"),
            yaxis=dict(title="", tickvals=[r + 0.5 for r in range(n_rows)], ticktext=[str(r) for r in rows], backgroundcolor="rgba(0,0,0,0)"),
            zaxis=dict(title=unit, tickformat=".2s", backgroundcolor="rgba(0,0,0,0)"),
            aspectmode="manual",
            aspectratio=dict(x=1.6 * n_cols / longest, y=1.6 * n_rows / longest, z=0.8),
            camera=dict(eye=dict(x=1.6, y=-1.7, z=1.1)),
        ),
    )
    return fig


# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------
bridge_gemini_key()

try:
    full = get_data()
except (FileNotFoundError, ValueError) as exc:
    st.error(str(exc))
    st.stop()

st.title("📊 E-Commerce Sales Analytics")
st.caption("Explore revenue, profitability and customer buying patterns across products, customers and regions.")

with st.sidebar:
    st.header("Filters")
    years = st.multiselect("Year", sorted(full["Year"].unique()), default=sorted(full["Year"].unique()))
    states = st.multiselect("State", sorted(full["State"].unique()), default=sorted(full["State"].unique()))
    categories = st.multiselect("Category", sorted(full["Product_Category"].unique()), default=sorted(full["Product_Category"].unique()))
    st.divider()
    st.caption("Chatbot: " + ("Gemini" if chatbot.ai_enabled() else "built-in analyst (no API key needed)"))
    st.caption(f"{len(full):,} orders · {full['Order_Date'].min():%b %Y} – {full['Order_Date'].max():%b %Y}")

df = full[full["Year"].isin(years) & full["State"].isin(states) & full["Product_Category"].isin(categories)]
if df.empty:
    st.warning("No orders match these filters. Select at least one year, state and category.")
    st.stop()

data = analytics.dashboard_payload(df)
k = data["kpis"]

cols = st.columns(5)
cols[0].metric("Total sales", analytics.inr(k["sales"]))
cols[1].metric("Total profit", analytics.inr(k["profit"]), f"{k['margin']:.2f}% margin", delta_color="off")
cols[2].metric("Total orders", f"{k['orders']:,}")
cols[3].metric("Avg. discount", f"{k['avg_discount']:.2f}%")
cols[4].metric("Units sold", f"{k['quantity']:,}")

tab3d, tab2d, tabchat, tabdata = st.tabs(["🧊 3D explorer", "📈 Charts", "💬 Ask AI", "🗂 Data"])

# ---- 3D explorer ----
with tab3d:
    left, right = st.columns([2, 1])
    view = left.radio("View", ["State × Category", "Year × Month"], horizontal=True)
    metric = right.radio("Metric", ["Sales", "Profit"], horizontal=True)
    key = metric.lower()
    if view == "State × Category":
        cube = data["cube"]
        fig = bar3d_figure(cube["states"], cube["categories"], cube[key], metric, "col")
    else:
        cal = data["calendar"]
        fig = bar3d_figure([str(y) for y in cal["years"]], cal["months"], cal[key], metric, "row")
    st.plotly_chart(fig)
    st.caption("Drag to rotate · scroll to zoom · hover a bar for its value · click a legend item to hide a group.")

# ---- 2D charts ----
with tab2d:
    monthly = pd.DataFrame(data["monthly_sales"])
    st.subheader("Monthly sales trend")
    st.plotly_chart(style(px.line(monthly, x="Month", y="Sales_Amount", markers=True, color_discrete_sequence=[PALETTE[0]])))

    a, b = st.columns(2)
    with a:
        st.subheader("Sales by category")
        st.plotly_chart(style(px.pie(pd.DataFrame(data["sales_by_category"]), names="Product_Category", values="Sales_Amount", hole=0.55, color_discrete_sequence=PALETTE)))
    with b:
        st.subheader("Payment methods")
        st.plotly_chart(style(px.pie(pd.DataFrame(data["payment_modes"]), names="Payment_Mode", values="Orders", hole=0.55, color_discrete_sequence=PALETTE)))

    c, d = st.columns(2)
    with c:
        st.subheader("Sales by state")
        state_df = pd.DataFrame(data["sales_by_state"]).sort_values("Sales_Amount")
        st.plotly_chart(style(px.bar(state_df, x="Sales_Amount", y="State", orientation="h", color_discrete_sequence=[PALETTE[1]])))
    with d:
        st.subheader("Profit by category")
        st.plotly_chart(style(px.bar(pd.DataFrame(data["profit_by_category"]), x="Product_Category", y="Profit", color_discrete_sequence=[PALETTE[2]])))

    st.subheader("Top 10 products by sales")
    top_df = pd.DataFrame(data["top_products"]).sort_values("Sales_Amount")
    st.plotly_chart(style(px.bar(top_df, x="Sales_Amount", y="Product_Name", orientation="h", color_discrete_sequence=[PALETTE[3]]), 400))

# ---- Chatbot ----
with tabchat:
    if "messages" not in st.session_state:
        st.session_state.messages = [{"role": "assistant", "content": WELCOME, "meta": ""}]

    top = st.columns([6, 1])
    top[0].caption("Ask in plain English. The chatbot always uses the full dataset, not the sidebar filters.")
    if top[1].button("Clear", help="Clear the conversation"):
        st.session_state.messages = [{"role": "assistant", "content": WELCOME, "meta": ""}]
        st.rerun()

    chip_cols = st.columns(4)
    clicked = None
    for n, text in enumerate(SUGGESTIONS):
        if chip_cols[n % 4].button(text, key=f"chip{n}"):
            clicked = text

    question = st.chat_input("Ask about sales, profit, states, products…") or clicked
    if question:
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages[1:]][-6:]
        st.session_state.messages.append({"role": "user", "content": question, "meta": ""})
        with st.spinner("Thinking…"):
            result = chatbot.answer(full, question, history)
        label = "Gemini" if result["source"] == "gemini" else "Built-in analyst"
        meta = f"{label} · {result['notice']}" if result.get("notice") else label
        st.session_state.messages.append({"role": "assistant", "content": result["answer"], "meta": meta})

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            # two trailing spaces make single newlines render as line breaks in Markdown
            st.markdown(message["content"].replace("$", "\\$").replace("\n", "  \n"))
            if message["meta"]:
                st.caption(message["meta"])

# ---- Data ----
with tabdata:
    st.subheader("Cleaned data")
    st.caption(f"{len(df):,} rows after cleaning and filters (first 500 shown).")
    shown = df.drop(columns=["MonthNo", "Month"], errors="ignore").head(500)
    st.dataframe(shown, hide_index=True)
    st.download_button(
        "Download filtered data (CSV)",
        df.drop(columns=["MonthNo", "Month"], errors="ignore").to_csv(index=False).encode("utf-8"),
        file_name="ecommerce_sales_filtered.csv", mime="text/csv",
    )
