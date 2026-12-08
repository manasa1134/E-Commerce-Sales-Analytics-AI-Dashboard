# E-Commerce Sales Analytics Dashboard

An interactive e-commerce sales analysis project built with **Python, FastAPI, Pandas, SQL, HTML, CSS and JavaScript**.

## Project objective
Analyze 15,000 e-commerce sales records, calculate business KPIs, identify sales and profit patterns, and present findings in an interactive dashboard.

## Dataset
Place the mentor-provided Excel workbook at `data/ecommerce_sales.xlsx`.

Expected columns:
`Order_ID, Order_Date, Customer_ID, Product_Category, Product_Name, State, City, Payment_Mode, Quantity, Sales_Amount, Discount, Profit`.

## Features
- KPI cards: total sales, total profit, order count, average discount and quantity sold
- Sales by state and product category
- Top 10 products by sales
- Payment mode distribution
- Profit by product category
- Monthly sales trend
- Optional Gemini-powered business insights (dashboard works without an API key)
- Responsive HTML/CSS/JavaScript frontend

## Run locally
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```
Open http://127.0.0.1:8000

## Optional Gemini setup
Set the environment variable `GEMINI_API_KEY`. Never commit your real API key.
See `.env.example`.

## SQL
See `sql/ecommerce_analysis.sql` for the analysis queries.

## Project status
Source files are being added. Dataset placement and live deployment still need to be verified.
