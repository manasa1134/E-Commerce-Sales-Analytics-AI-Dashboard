-- E-Commerce Sales Analysis
-- Expected table: ecommerce_sales
-- Rename source columns to match these names if required by your SQL database.

-- 1. Core KPIs
SELECT
    SUM(Sales_Amount) AS total_sales,
    SUM(Profit) AS total_profit,
    COUNT(DISTINCT Order_ID) AS total_orders,
    AVG(Discount) AS average_discount,
    SUM(Quantity) AS total_quantity_sold
FROM ecommerce_sales;

-- 2. Sales by state
SELECT State, SUM(Sales_Amount) AS total_sales
FROM ecommerce_sales
GROUP BY State
ORDER BY total_sales DESC;

-- 3. Sales by product category
SELECT Product_Category, SUM(Sales_Amount) AS total_sales
FROM ecommerce_sales
GROUP BY Product_Category
ORDER BY total_sales DESC;

-- 4. Top 10 products by sales
SELECT Product_Name, SUM(Sales_Amount) AS total_sales
FROM ecommerce_sales
GROUP BY Product_Name
ORDER BY total_sales DESC
LIMIT 10;

-- 5. Most popular payment mode
SELECT Payment_Mode, COUNT(DISTINCT Order_ID) AS order_count
FROM ecommerce_sales
GROUP BY Payment_Mode
ORDER BY order_count DESC;

-- 6. Profit by product category
SELECT Product_Category, SUM(Profit) AS total_profit
FROM ecommerce_sales
GROUP BY Product_Category
ORDER BY total_profit DESC;

-- 7. Monthly sales trend (syntax for PostgreSQL)
SELECT DATE_TRUNC('month', Order_Date) AS sales_month,
       SUM(Sales_Amount) AS total_sales
FROM ecommerce_sales
GROUP BY DATE_TRUNC('month', Order_Date)
ORDER BY sales_month;
