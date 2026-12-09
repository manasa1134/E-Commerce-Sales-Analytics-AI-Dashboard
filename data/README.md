# Dataset folder

- `ecommerce_sales.xlsx`: the project workbook. Sheet `ecommerce_sales_dataset_15000_r` holds the 15,000 order rows; the other sheets (`Sales_by_State`, `Analysis`, ...) are Excel pivot summaries. The app picks the sheet that contains all required columns, so the sheet order does not matter.
- `ecommerce.docx`: the project brief.

To use your own data, point `DATA_FILE` at an `.xlsx` or `.csv` with these columns:
`Order_ID, Order_Date, Customer_ID, Product_Category, Product_Name, State, City, Payment_Mode, Quantity, Sales_Amount, Discount, Profit`.
Use `DATA_SHEET` to force a specific sheet.

If the file is missing or a column is absent, `/api/dashboard` returns a clear 503 message.
