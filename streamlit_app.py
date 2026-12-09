"""Streamlit version of the E-Commerce Sales Analytics dashboard.

Run:  streamlit run streamlit_app.py

It reuses analytics.py (data + KPIs), chatbot.py (Gemini / built-in analyst),
rfm.py, discount.py and forecast.py (analysis modules),
so the dashboard and chatbot share one tested data layer.
"""
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import analytics
import chatbot
import discount
import forecast
import plot3d
import rfm

PALETTE = ["#55e2d1", "#7795ff", "#a58aff", "#ffb86b", "#f17f9b", "#76c8ff", "#b9d47b", "#e1a6ff"]
SUGGESTIONS = [
    "Which state has the highest sales?",
    "Who are my best customers?",
    "Are discounts worth it?",
    "Forecast next 6 months",
    "What should I do to improve sales?",
    "Top 5 products by revenue",
    "Compare Electronics vs Clothing",
    "Give me an overview",
]
WELCOME = "Hi! Ask me about the data you have filtered: states, products, customers (RFM), discounts, forecasts, trends or what to do next."

st.set_page_config(page_title="E-Commerce Sales Analytics", page_icon="📊", layout="wide", initial_sidebar_state="expanded")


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
st.caption("Explore revenue, profitability and customer buying patterns across products, customers and regions. "
           "The 💬 AI analyst in the sidebar answers for the filters you select.")

with st.sidebar:
    st.header("Filters")
    years = st.multiselect("Year", sorted(full["Year"].unique()), default=sorted(full["Year"].unique()))
    states = st.multiselect("State", sorted(full["State"].unique()), default=sorted(full["State"].unique()))
    categories = st.multiselect("Category", sorted(full["Product_Category"].unique()), default=sorted(full["Product_Category"].unique()))

df = full[full["Year"].isin(years) & full["State"].isin(states) & full["Product_Category"].isin(categories)]
if df.empty:
    st.warning("No orders match these filters. Select at least one year, state and category.")
    st.stop()



def filter_scope() -> str:
    """Human-readable description of the active sidebar filters (empty when nothing is filtered)."""
    parts = []
    if set(years) != set(full["Year"].unique()):
        parts.append("Year: " + ", ".join(str(y) for y in sorted(years)))
    if set(states) != set(full["State"].unique()):
        parts.append("State: " + ", ".join(sorted(states)))
    if set(categories) != set(full["Product_Category"].unique()):
        parts.append("Category: " + ", ".join(sorted(categories)))
    return " · ".join(parts)


# --------------------------------------------------------------------------
# Sidebar AI analyst: answers from the filtered data
# --------------------------------------------------------------------------
scope = filter_scope()
with st.sidebar:
    st.divider()
    st.header("💬 AI analyst")
    st.caption(f"Answering for: **{scope}**" if scope else "Answering for: **all data** (use the filters above to narrow it)")
    if "messages" not in st.session_state:
        st.session_state.messages = [{"role": "assistant", "content": WELCOME, "meta": ""}]
    clicked = None
    with st.expander("Suggested questions"):
        for n, text in enumerate(SUGGESTIONS):
            if st.button(text, key=f"chip{n}", use_container_width=True):
                clicked = text
    if st.button("Clear chat", key="clear_chat"):
        st.session_state.messages = [{"role": "assistant", "content": WELCOME, "meta": ""}]
        st.rerun()
    question = st.chat_input("Ask about sales, customers, discounts…") or clicked
    if question:
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages[1:]][-6:]
        st.session_state.messages.append({"role": "user", "content": question, "meta": ""})
        with st.spinner("Thinking…"):
            result = chatbot.answer(df, question, history, scope)
        label = "Gemini" if result["source"] == "gemini" else "Built-in analyst"
        meta = f"{label} · {result['notice']}" if result.get("notice") else label
        if scope:
            meta += f" · filters: {scope}"
        st.session_state.messages.append({"role": "assistant", "content": result["answer"], "meta": meta})
    with st.container(height=420):
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                # two trailing spaces make single newlines render as line breaks in Markdown
                st.markdown(message["content"].replace("$", "\\$").replace("\n", "  \n"))
                if message["meta"]:
                    st.caption(message["meta"])
    st.divider()
    st.caption("Chatbot: " + ("Gemini" if chatbot.ai_enabled() else "built-in analyst (no API key needed)"))
    st.caption(f"{len(df):,} of {len(full):,} orders · {full['Order_Date'].min():%b %Y} – {full['Order_Date'].max():%b %Y}")

data = analytics.dashboard_payload(df)
k = data["kpis"]

cols = st.columns(5)
cols[0].metric("Total sales", analytics.inr(k["sales"]))
cols[1].metric("Total profit", analytics.inr(k["profit"]), f"{k['margin']:.2f}% margin", delta_color="off")
cols[2].metric("Total orders", f"{k['orders']:,}")
cols[3].metric("Avg. discount", f"{k['avg_discount']:.2f}%")
cols[4].metric("Units sold", f"{k['quantity']:,}")

tab3d, tab2d, tabrfm, tabdisc, tabfc, tabdata = st.tabs(
    ["🧊 3D explorer", "📈 Charts", "👥 Customer segments", "🏷 Discount vs profit", "🔮 Forecast", "🗂 Data"])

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

# ---- RFM customer segmentation ----
with tabrfm:
    st.subheader("Customer segmentation (RFM analysis)")
    st.caption("Recency = days since last order · Frequency = number of orders · Monetary = total spend. "
               "Each is scored 1–5 and customers are grouped into segments. Uses the sidebar filters.")
    rfm_df = rfm.compute_rfm(df)
    seg = rfm.segment_summary(rfm_df)

    for line in rfm.insights(seg):
        st.markdown("• " + line)

    a, b = st.columns(2)
    with a:
        st.markdown("**Customers by segment**")
        st.plotly_chart(style(px.bar(seg, x="Customers", y="Segment", orientation="h", color="Segment",
                                     category_orders={"Segment": rfm.SEGMENT_ORDER[::-1]},
                                     color_discrete_sequence=PALETTE).update_layout(showlegend=False)))
    with b:
        st.markdown("**Revenue share by segment (%)**")
        st.plotly_chart(style(px.pie(seg, names="Segment", values="Revenue", hole=0.55,
                                     color_discrete_sequence=PALETTE)))

    st.markdown("**Recency vs spend (each dot is a customer)**")
    if len(rfm_df) > 1:
        step = max(1, min(500, len(rfm_df) // 10 or 1))
        n_dots = st.slider("Customers to plot", 1, len(rfm_df), min(2500, len(rfm_df)), step=step)
        sample = rfm_df.sample(n_dots, random_state=1)
    else:
        sample = rfm_df
    if not sample.empty:
        st.plotly_chart(style(px.scatter(sample, x="Recency", y="Monetary", color="Segment", size="Frequency",
                                         hover_data=["Customer_ID", "Frequency", "RFM_Score"],
                                         category_orders={"Segment": rfm.SEGMENT_ORDER},
                                         color_discrete_sequence=PALETTE, opacity=0.7), 420))
    else:
        st.info("No customers are available for the current filters.")

    st.markdown("**Segment summary and recommended action**")
    table = seg[["Segment", "Customers", "Customer_Share", "Revenue_Share", "Avg_Recency", "Avg_Frequency", "Avg_Spend", "Action"]]
    st.dataframe(table, hide_index=True, column_config={
        "Customer_Share": st.column_config.NumberColumn("Customers %", format="%.1f"),
        "Revenue_Share": st.column_config.NumberColumn("Revenue %", format="%.1f"),
        "Avg_Recency": st.column_config.NumberColumn("Avg days since order", format="%.0f"),
        "Avg_Frequency": st.column_config.NumberColumn("Avg orders", format="%.1f"),
        "Avg_Spend": st.column_config.NumberColumn("Avg spend (₹)", format="%.0f"),
    })
    st.download_button("Download customer RFM table (CSV)", rfm_df.to_csv(index=False).encode("utf-8"),
                       file_name="customer_rfm_segments.csv", mime="text/csv")

# ---- Discount vs profit ----
with tabdisc:
    st.subheader("Do discounts pay off?")
    st.caption("Orders are grouped by discount band. Uses the sidebar filters.")
    for line in discount.insights(df):
        st.markdown("• " + line)
    bands = discount.band_summary(df)
    a, b = st.columns(2)
    with a:
        st.markdown("**Profit margin by discount band (%)**")
        fig = px.bar(bands, x="Discount_Band", y="Margin", color_discrete_sequence=[PALETTE[0]], text_auto=".1f")
        fig.update_yaxes(range=[0, max(20, bands["Margin"].max() * 1.2)])
        st.plotly_chart(style(fig))
    with b:
        st.markdown("**Units per order by discount band**")
        fig = px.bar(bands, x="Discount_Band", y="Units_per_Order", color_discrete_sequence=[PALETTE[1]], text_auto=".2f")
        fig.update_yaxes(range=[0, bands["Units_per_Order"].max() * 1.25])
        st.plotly_chart(style(fig))
    st.markdown("**Margin (%) by category and discount band**")
    heat = discount.category_margin_matrix(df)
    st.plotly_chart(style(px.imshow(heat, text_auto=".1f", aspect="auto", color_continuous_scale="Tealgrn"), 320))
    st.dataframe(bands, hide_index=True, column_config={
        "Sales": st.column_config.NumberColumn(format="₹%.0f"), "Profit": st.column_config.NumberColumn(format="₹%.0f"),
        "Margin": st.column_config.NumberColumn("Margin %", format="%.2f"),
        "Units_per_Order": st.column_config.NumberColumn(format="%.2f"),
        "Avg_Order_Value": st.column_config.NumberColumn(format="₹%.0f"),
        "Order_Share": st.column_config.NumberColumn("Orders %", format="%.1f"),
    })

# ---- Forecast ----
with tabfc:
    st.subheader("Sales forecast")
    st.caption("Three simple models are back-tested on the last 6 known months; the most accurate one forecasts ahead. Uses the sidebar filters.")
    horizon = st.slider("Months to forecast", 3, 12, 6)
    series = forecast.monthly_series(df)
    if len(series) < 18:
        st.info("Select at least 18 months of data (more years in the sidebar) to build a forecast.")
    else:
        res = forecast.forecast(series, horizon)
        for line in forecast.insights(res):
            st.markdown("• " + line)
        hist = series.to_timestamp()
        fc = res["forecast"]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=hist.index, y=hist.values, name="Actual", line=dict(color=PALETTE[0])))
        fig.add_trace(go.Scatter(x=fc["Month"], y=fc["Upper"], line=dict(width=0), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=fc["Month"], y=fc["Lower"], fill="tonexty", fillcolor="rgba(119,149,255,0.2)",
                                 line=dict(width=0), name="95% range", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=fc["Month"], y=fc["Forecast"], name="Forecast", line=dict(color=PALETTE[1], dash="dash")))
        st.plotly_chart(style(fig, 420))
        st.markdown("**Model comparison (lower error is better)**")
        st.dataframe(res["scores"], hide_index=True,
                     column_config={"MAPE": st.column_config.NumberColumn("Avg. error %", format="%.2f")})
        out = fc.copy()
        out["Month"] = out["Month"].dt.strftime("%b %Y")
        st.download_button("Download forecast (CSV)", out.to_csv(index=False).encode("utf-8"),
                           file_name="sales_forecast.csv", mime="text/csv")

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
