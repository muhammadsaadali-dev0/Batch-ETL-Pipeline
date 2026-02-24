"""
Load – writes cleaned records into the PostgreSQL data warehouse and
materialises aggregate mart tables.
"""
from __future__ import annotations

import json
from datetime import date

from src.transformers.sales_transformer import CleanedSaleRecord
from src.utils.db import execute_values, get_cursor
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SalesLoader:
    """Handles all warehouse writes for the sales ETL pipeline."""

    # ── Raw layer ────────────────────────────────────────────────────────────

    def load_raw(
        self,
        records: list[CleanedSaleRecord],
        pipeline_run_id: int | None = None,
    ) -> int:
        if not records:
            logger.warning("No records to load into raw layer")
            return 0

        columns = [
            "source_id", "event_date", "store_id", "product_id", "category",
            "quantity", "unit_price", "discount_pct", "customer_id", "region",
            "raw_payload", "pipeline_run_id",
        ]
        rows = [
            (
                r.source_id, r.event_date, r.store_id, r.product_id,
                r.category, r.quantity, r.unit_price, r.discount_pct,
                r.customer_id, r.region,
                json.dumps({"source_id": r.source_id}),  # lightweight payload
                pipeline_run_id,
            )
            for r in records
        ]
        inserted = execute_values("raw.sales_events", columns, rows)
        logger.info("Loaded into raw.sales_events", extra={"rows": inserted})
        return inserted

    # ── Staging layer ─────────────────────────────────────────────────────────

    def load_staging(self, records: list[CleanedSaleRecord]) -> int:
        if not records:
            return 0

        columns = [
            "source_id", "event_date", "store_id", "product_id", "category",
            "quantity", "unit_price", "discount_pct", "gross_revenue",
            "net_revenue", "customer_id", "region",
        ]
        rows = [
            (
                r.source_id, r.event_date, r.store_id, r.product_id,
                r.category, r.quantity, r.unit_price, r.discount_pct,
                r.gross_revenue, r.net_revenue, r.customer_id, r.region,
            )
            for r in records
        ]
        inserted = execute_values("staging.sales_cleaned", columns, rows)
        logger.info("Loaded into staging.sales_cleaned", extra={"rows": inserted})
        return inserted

    # ── Mart layer (aggregations) ─────────────────────────────────────────────

    def materialise_daily_summary(self, report_date: date) -> None:
        """
        Upsert the daily_sales_summary mart for *report_date* from staging data.
        """
        sql = """
        INSERT INTO marts.daily_sales_summary
            (report_date, store_id, category, region,
             total_orders, total_quantity, gross_revenue, net_revenue, avg_order_value)
        SELECT
            event_date,
            store_id,
            category,
            region,
            COUNT(*)::INTEGER            AS total_orders,
            SUM(quantity)::INTEGER       AS total_quantity,
            SUM(gross_revenue)           AS gross_revenue,
            SUM(net_revenue)             AS net_revenue,
            AVG(gross_revenue)           AS avg_order_value
        FROM   staging.sales_cleaned
        WHERE  event_date = %(report_date)s
        GROUP  BY event_date, store_id, category, region
        ON CONFLICT (report_date, store_id, category, region) DO UPDATE
            SET total_orders    = EXCLUDED.total_orders,
                total_quantity  = EXCLUDED.total_quantity,
                gross_revenue   = EXCLUDED.gross_revenue,
                net_revenue     = EXCLUDED.net_revenue,
                avg_order_value = EXCLUDED.avg_order_value,
                updated_at      = NOW();
        """
        with get_cursor() as cur:
            cur.execute(sql, {"report_date": report_date})
        logger.info("Materialised daily_sales_summary", extra={"report_date": str(report_date)})

    def materialise_product_performance(self, report_date: date) -> None:
        sql = """
        INSERT INTO marts.product_performance
            (report_date, product_id, category, total_units_sold, gross_revenue, net_revenue)
        SELECT
            event_date,
            product_id,
            category,
            SUM(quantity)::INTEGER  AS total_units_sold,
            SUM(gross_revenue)      AS gross_revenue,
            SUM(net_revenue)        AS net_revenue
        FROM   staging.sales_cleaned
        WHERE  event_date = %(report_date)s
        GROUP  BY event_date, product_id, category
        ON CONFLICT (report_date, product_id) DO UPDATE
            SET total_units_sold = EXCLUDED.total_units_sold,
                gross_revenue    = EXCLUDED.gross_revenue,
                net_revenue      = EXCLUDED.net_revenue,
                updated_at       = NOW();
        """
        with get_cursor() as cur:
            cur.execute(sql, {"report_date": report_date})
        logger.info("Materialised product_performance", extra={"report_date": str(report_date)})

    # ── Audit helpers ─────────────────────────────────────────────────────────

    def create_run_record(self, dag_id: str, run_id: str) -> int:
        sql = """
        INSERT INTO audit.pipeline_runs (dag_id, run_id, status)
        VALUES (%(dag_id)s, %(run_id)s, 'running')
        RETURNING id;
        """
        with get_cursor() as cur:
            cur.execute(sql, {"dag_id": dag_id, "run_id": run_id})
            return cur.fetchone()["id"]

    def update_run_record(
        self,
        run_id: int,
        status: str,
        rows_extracted: int = 0,
        rows_loaded: int = 0,
        error_message: str | None = None,
    ) -> None:
        sql = """
        UPDATE audit.pipeline_runs
        SET status         = %(status)s,
            end_time       = NOW(),
            rows_extracted = %(rows_extracted)s,
            rows_loaded    = %(rows_loaded)s,
            error_message  = %(error_message)s
        WHERE id = %(id)s;
        """
        with get_cursor() as cur:
            cur.execute(sql, {
                "id": run_id, "status": status,
                "rows_extracted": rows_extracted, "rows_loaded": rows_loaded,
                "error_message": error_message,
            })
