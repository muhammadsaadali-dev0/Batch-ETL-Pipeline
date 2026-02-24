{{ config(materialized='view') }}

/*
  stg_sales_cleaned
  -----------------
  Thin view over staging.sales_cleaned that adds convenient aliases
  and ensures type consistency for downstream mart models.
*/

SELECT
    source_id,
    event_date,
    store_id,
    product_id,
    category,
    region,
    quantity,
    unit_price,
    discount_pct,
    gross_revenue,
    net_revenue,
    customer_id,
    processed_at
FROM {{ source('staging', 'sales_cleaned') }}
