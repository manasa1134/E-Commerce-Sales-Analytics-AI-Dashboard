# E-Commerce Sales Analytics & AI Dashboard

A portfolio-ready analytics project built with **Python, Pandas, SQL, FastAPI, Streamlit, Plotly, HTML, CSS and JavaScript**. It analyzes 15,000 mentor-provided e-commerce orders (2023–2024), presents interactive dashboards, and includes a data-grounded sales analyst chatbot with optional Gemini integration.

[![Project tests](https://github.com/manasa1134/E-Commerce-Sales-Analytics-AI-Dashboard/actions/workflows/tests.yml/badge.svg)](https://github.com/manasa1134/E-Commerce-Sales-Analytics-AI-Dashboard/actions/workflows/tests.yml)

> **Live Streamlit dashboard:** [Open E-Commerce Sales Analytics](https://e-commerce-sales-analytics-ai-dashboard-dgovhftbc4x3wgo5udztsp.streamlit.app/) (deployment URL shared for this project; live availability still needs a browser check).

![3D explorer: sales by state and category](docs/3d-state-category.png)

## Project objective

Analyze 15,000 e-commerce orders (2023-2024), calculate business KPIs, identify sales and profit patterns, and present the findings in an interactive dashboard.

## Features

- **KPI cards**: total sales, total profit (with margin), orders, average discount, units sold
- **3D explorer** (pure canvas, no extra libraries): drag to rotate, scroll to zoom, hover any bar for its value and share
  - *State x Category* and *Year x Month* views, each switchable between **Sales** and **Profit**
- **2D charts** (Chart.js): monthly trend, sales by category/state, payment modes, profit by category, top 10 products
- **AI analyst chatbot**: ask questions in plain English; in the Streamlit app it lives in the sidebar and answers using the currently selected Year, State and Category filters.
  - With `GEMINI_API_KEY` set, answers come from Gemini, grounded in a compact summary of the real data
  - Without a key (or if Gemini fails), a built-in analyst answers directly from the dataset
- **RFM customer segmentation**: Champions, Loyal Customers, Potential Loyalists, New Customers, Need Attention, At Risk and Lost, with suggested actions.
- **Discount vs profit**: discount-band margin, units-per-order comparison and estimated discount value.
- **Sales forecasting**: recent-average, linear-trend and seasonal baselines, back-tested on the last six months.
- **Data cleaning**: duplicates removed, dates and numeric columns coerced, missing values handled.
- **SQL**: the same analyses as queries in [`sql/ecommerce_analysis.sql`](sql/ecommerce_analysis.sql)

| Year x Month (3D) | Chatbot |
|---|---|
| ![Year x Month](docs/3d-year-month.png) | ![Chatbot](docs/chatbot.png) |

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Open <http://127.0.0.1:8000>. The dataset ships with the repo (`data/ecommerce_sales.xlsx`).

## Streamlit version

The Streamlit app is the recommended public deployment entry point. It includes sidebar filters (year, state, category), a Plotly 3D explorer, charts, RFM segmentation, discount analysis, baseline forecasting, a sidebar chatbot that uses the filtered data, and CSV downloads. It reuses the shared analytics and chatbot modules.

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

**Deploy free on Streamlit Community Cloud:** share.streamlit.io -> *New app* -> select this repo, branch `main`, main file `streamlit_app.py` -> *Deploy*. For Gemini (optional), open the app's *Settings -> Secrets* and add `GEMINI_API_KEY = "your-key"`. The built-in analyst works without a Gemini key.

### Optional: Gemini

```bash
cp .env.example .env        # then put your key in GEMINI_API_KEY
```

Never commit a real key (`.env` is git-ignored). Everything works without it.

## Things to ask the chatbot

- *Which state has the highest sales?* / *Which category is most profitable?*
- *Top 5 products by revenue* / *Bottom 3 products by profit*
- *Most used payment mode*
- *Monthly sales trend*
- *Compare Electronics vs Clothing* / *Delhi vs Mumbai*
- *Sales in Delhi for 2024* / *profit in February 2023* / *how many orders in Karnataka*
- *Give me an overview*

## Business questions answered

| Question | Answer (from the data) |
|---|---|
| Highest-sales state | Rajasthan (₹72.3 L) |
| Most profitable category | Electronics (₹15.5 L profit) |
| Top product by revenue | Tablet (₹22.1 L) |
| Most used payment mode | Cash on Delivery (3,059 orders) |
| Monthly trend | Steady, ~₹20.6 L per month; best month Mar 2023 |

Totals: sales ₹4,93,84,840 | profit ₹73,77,771 | 15,000 orders | 15.01% average discount. The differences between states, categories and payment modes are small (a few percent), so the dashboard says "results are close" instead of over-claiming.

## API

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Dashboard page |
| GET | `/api/health` | Status and whether Gemini is enabled |
| GET | `/api/dashboard` | KPIs, chart data and the 3D grids |
| POST | `/api/chat` | `{"question": "...", "history": [...]}` -> `{"answer", "source", "notice"?}` |
| POST | `/api/insights` | Kept for compatibility with the first version |

Interactive docs are available at `/docs` while the server runs.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | empty | Enables Gemini answers |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `DATA_FILE` | `data/ecommerce_sales.xlsx` | Dataset path (`.xlsx` or `.csv`) |
| `DATA_SHEET` | auto | Sheet name; by default the first sheet containing all required columns |

The workbook also holds pivot-table sheets, so the loader looks for the sheet that has the 12 required columns instead of reading the first sheet.

## Project structure

```
app.py            FastAPI routes
streamlit_app.py  Streamlit version of the dashboard + chatbot
analytics.py      loading, cleaning, KPIs, dashboard payload (pure pandas)
chatbot.py        built-in analyst + optional Gemini
plot3d.py         3D bar geometry for the Streamlit chart
static/           index.html, app.js, chart3d.js (3D engine), chat.js, styles
data/             ecommerce_sales.xlsx (15,000 rows) and the project brief
sql/              analysis queries
tests/            pytest suite
docs/             screenshots
```

## Tests

Run the test suite locally (includes data cleaning, chatbot filtering, discount/forecast edge cases and 3D geometry):

```bash
pip install -r requirements-dev.txt
pytest -q
```

GitHub Actions runs the test suite automatically on pushes to `main` and pull requests. The latest run checked during this update passed.

## Dataset

12 columns: `Order_ID, Order_Date, Customer_ID, Product_Category, Product_Name, State, City, Payment_Mode, Quantity, Sales_Amount, Discount, Profit`. Source: mentor-provided project dataset (see `data/ecommerce.docx` for the brief).

## License

MIT, see [LICENSE](LICENSE).
