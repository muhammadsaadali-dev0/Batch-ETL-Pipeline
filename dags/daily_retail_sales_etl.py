"""
Airflow DAG – daily_retail_sales_etl

Orchestrates the full Extract → Transform → Validate → Load → Materialise
pipeline. Runs daily at 06:00 UTC (after midnight data is stable).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.email import EmailOperator
from airflow.utils.dates import days_ago

from src.extractors.sales_api_extractor import SalesAPIExtractor
from src.transformers.sales_transformer import SalesTransformer
from src.loaders.warehouse_loader import SalesLoader
from src.utils.logger import get_logger
from config.settings import pipeline_config

logger = get_logger("dag.daily_retail_sales_etl")

# ─── Default args (apply to every task) ─────────────────────────────────────
DEFAULT_ARGS = {
    "owner":            "data-engineering",
    "depends_on_past":  False,
    "email":            [pipeline_config.alert_email],
    "email_on_failure": True,
    "email_on_retry":   False,
    "retries":          2,
    "retry_delay":      timedelta(minutes=5),
    "execution_timeout":timedelta(hours=1),
}

# ─── DAG definition ──────────────────────────────────────────────────────────
with DAG(
    dag_id="daily_retail_sales_etl",
    default_args=DEFAULT_ARGS,
    description="Ingest daily retail sales from API → PostgreSQL DW",
    schedule_interval="0 6 * * *",   # 06:00 UTC daily
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=1,
    tags=["retail", "etl", "sales"],
) as dag:

    # ─── Task helpers ────────────────────────────────────────────────────────

    def _extract(**context) -> None:
        """Pull raw records from the API and push count to XCom."""
        target_date = context["ds_nodash"]  # YYYYMMDD string
        from datetime import date
        d = date(int(target_date[:4]), int(target_date[4:6]), int(target_date[6:]))

        loader   = SalesLoader()
        run_id   = loader.create_run_record("daily_retail_sales_etl", context["run_id"])
        context["ti"].xcom_push(key="pipeline_run_id", value=run_id)

        extractor = SalesAPIExtractor(target_date=d)
        records   = extractor.extract()
        context["ti"].xcom_push(key="raw_records_count", value=len(records))

        # Serialise lightweight version to XCom (avoid large payloads)
        import json, pickle, base64
        payload = base64.b64encode(pickle.dumps(records)).decode()
        context["ti"].xcom_push(key="raw_records_pkl", value=payload)
        logger.info("Extract task done", extra={"count": len(records)})

    def _transform(**context) -> None:
        import pickle, base64
        ti      = context["ti"]
        payload = ti.xcom_pull(key="raw_records_pkl", task_ids="extract")
        records = pickle.loads(base64.b64decode(payload))

        transformer = SalesTransformer()
        result      = transformer.transform(records)

        cleaned_payload = base64.b64encode(pickle.dumps(result.valid)).decode()
        ti.xcom_push(key="cleaned_records_pkl",  value=cleaned_payload)
        ti.xcom_push(key="cleaned_count",        value=len(result.valid))
        ti.xcom_push(key="invalid_count",        value=len(result.invalid))
        logger.info("Transform task done", extra={
            "valid": len(result.valid), "invalid": len(result.invalid)
        })

    def _load(**context) -> None:
        import pickle, base64
        from datetime import date
        ti          = context["ti"]
        target_date = context["ds_nodash"]
        d = date(int(target_date[:4]), int(target_date[4:6]), int(target_date[6:]))

        payload       = ti.xcom_pull(key="cleaned_records_pkl", task_ids="transform")
        cleaned       = pickle.loads(base64.b64decode(payload))
        run_id        = ti.xcom_pull(key="pipeline_run_id", task_ids="extract")
        raw_count     = ti.xcom_pull(key="raw_records_count", task_ids="extract")

        loader   = SalesLoader()
        try:
            loader.load_raw(cleaned, pipeline_run_id=run_id)
            rows_loaded = loader.load_staging(cleaned)
            loader.materialise_daily_summary(d)
            loader.materialise_product_performance(d)
            loader.update_run_record(run_id, "success",
                                     rows_extracted=raw_count, rows_loaded=rows_loaded)
            logger.info("Load task done", extra={"rows_loaded": rows_loaded})
        except Exception as exc:
            loader.update_run_record(run_id, "failed", error_message=str(exc))
            raise

    def _data_quality_check(**context) -> None:
        """Fail the DAG if today's mart has zero rows – catches silent failures."""
        from datetime import date
        target_date = context["ds_nodash"]
        d = date(int(target_date[:4]), int(target_date[4:6]), int(target_date[6:]))

        from src.utils.db import get_cursor
        with get_cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM marts.daily_sales_summary WHERE report_date = %s",
                (d,)
            )
            cnt = cur.fetchone()["cnt"]

        if cnt == 0:
            raise ValueError(f"DQ check failed: no rows in daily_sales_summary for {d}")
        logger.info("DQ check passed", extra={"mart_rows": cnt})

    # ─── Task definitions ────────────────────────────────────────────────────

    t_extract   = PythonOperator(task_id="extract",            python_callable=_extract)
    t_transform = PythonOperator(task_id="transform",          python_callable=_transform)
    t_load      = PythonOperator(task_id="load",               python_callable=_load)
    t_dq_check  = PythonOperator(task_id="data_quality_check", python_callable=_data_quality_check)

    # ─── Pipeline graph ──────────────────────────────────────────────────────
    t_extract >> t_transform >> t_load >> t_dq_check
