{{ config(
    materialized='incremental',
    unique_key=['report_date', 'store_id', 'category', 'region'],
    on_schema_change='sync_all_columns'
) }}

/*
  mart_daily_revenue
  ------------------
  Daily revenue summary by store / category / region.
  Used directly by BI dashboards.
*/

SELECT
    event_date                                    AS report_date,
    store_id,
    category,
    region,
    COUNT(*)                                      AS total_orders,
    SUM(quantity)                                 AS total_quantity,
    SUM(gross_revenue)                            AS gross_revenue,
    SUM(net_revenue)                              AS net_revenue,
    ROUND(AVG(gross_revenue), 2)                  AS avg_order_value,
    ROUND(SUM(net_revenue) / NULLIF(SUM(gross_revenue), 0) * 100, 2)
                                                  AS effective_margin_pct,
    CURRENT_TIMESTAMP                             AS updated_at

FROM {{ ref('stg_sales_cleaned') }}

{% if is_incremental() %}
    WHERE event_date > (SELECT MAX(report_date) FROM {{ this }})
{% endif %}

GROUP BY 1, 2, 3, 4
