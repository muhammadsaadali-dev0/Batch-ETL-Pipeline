# 🛒 Retail ETL Pipeline

> **Batch ETL pipeline** that ingests daily retail sales data from a REST API,
> transforms and validates it through a layered Python architecture, and loads it into a
> PostgreSQL data warehouse — all orchestrated by Apache Airflow and containerised with Docker.

---

## Architecture

![Architecture Diagram](docs/architecture.svg)

```
REST API → Airflow DAG → Python ETL → PostgreSQL DW → BI Dashboard
                              ↕
                        dbt models (optional)
```

**Data flow layers:**

| Layer | Schema | Purpose |
|-------|--------|---------|
| Raw | `raw.sales_events` | Immutable API snapshot |
| Staging | `staging.sales_cleaned` | Validated, typed records |
| Marts | `marts.daily_sales_summary` | Aggregated BI-ready tables |
| Audit | `audit.pipeline_runs` | Run lineage & error tracking |

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Orchestration | Apache Airflow 2.8 |
| Transform | Python 3.11 |
| Warehouse | PostgreSQL 15 |
| Containerisation | Docker Compose |
| Transformation (opt.) | dbt-core 1.7 |
| Testing | pytest + pytest-cov |

---

## Project Structure

```
retail-etl-pipeline/
├── dags/
│   └── daily_retail_sales_etl.py   # Airflow DAG (extract→transform→load→dq)
├── src/
│   ├── extractors/
│   │   └── sales_api_extractor.py  # Paginated API client with retry
│   ├── transformers/
│   │   └── sales_transformer.py    # Validation + revenue derivation
│   ├── loaders/
│   │   └── warehouse_loader.py     # Bulk insert + mart materialisation
│   └── utils/
│       ├── db.py                   # Thread-safe connection pool
│       ├── logger.py               # Structured JSON logger
│       └── retry.py                # Exponential back-off decorator
├── tests/
│   ├── unit/
│   │   ├── test_transformer.py     # 12 transformer unit tests
│   │   └── test_extractor.py       # 8 extractor unit tests
│   └── integration/                # DB integration tests (requires running PG)
├── dbt/
│   └── models/
│       ├── staging/stg_sales_cleaned.sql
│       ├── marts/mart_daily_revenue.sql
│       └── schema.yml              # dbt tests (not_null, unique, range checks)
├── scripts/
│   └── init_dw.sql                 # DW schema bootstrap
├── config/
│   └── settings.py                 # Central env-var config
├── docs/
│   └── architecture.svg
├── docker-compose.yml
├── requirements.txt
├── pytest.ini
└── .env.example
```

---

## Quick Start

### Prerequisites
- Docker & Docker Compose ≥ v2
- Python 3.11+ (for local dev)

### 1. Clone & configure

```bash
git clone https://github.com/your-username/retail-etl-pipeline.git
cd retail-etl-pipeline
cp .env.example .env          # edit values as needed
```

### 2. Start all services

```bash
docker compose up -d
```

Services started:
| Service | URL |
|---------|-----|
| Airflow Webserver | http://localhost:8080 (admin / admin) |
| pgAdmin | http://localhost:5050 |
| PostgreSQL DW | localhost:5433 |

### 3. Trigger the DAG

Via UI: open http://localhost:8080 → enable **daily_retail_sales_etl** → trigger manually.

Via CLI:
```bash
docker compose exec airflow-scheduler \
  airflow dags trigger daily_retail_sales_etl
```

### 4. Run tests locally

```bash
pip install -r requirements.txt
USE_MOCK_API=true pytest tests/unit/ -v
```

---

## Senior-Level Features

### ✅ Retry Handling
```python
@retry(max_attempts=3, backoff=2.0, exceptions=(requests.RequestException,))
def _fetch_page(self, page: int) -> tuple[list[dict], bool]:
    ...
```
Exponential back-off decorator applied to every API call. Airflow tasks also have `retries=2` with 5-minute delays.

### ✅ Structured Logging
All modules emit **JSON-structured logs** compatible with any log aggregator (Datadog, CloudWatch, ELK):
```json
{"timestamp": "2024-01-15T06:00:01Z", "level": "INFO", "logger": "src.loaders.warehouse_loader",
 "message": "Loaded into raw.sales_events", "rows": 342}
```

### ✅ Data Validation
`DataValidator` enforces business rules before any record touches the warehouse:
- `quantity > 0` and `≤ 10,000`
- `unit_price > 0` and `≤ $100,000`
- `discount_pct ∈ [0, 100]`
- Non-empty `source_id`, `store_id`, `product_id`

Invalid records are quarantined with error reasons; a `>5%` invalid rate triggers a WARNING log.

### ✅ Unit Tests (80%+ coverage)
```bash
pytest tests/unit/ -v --cov=src --cov-report=term-missing
```
Tests cover validation edge cases, revenue calculations, mock/real API paths, and retry behaviour.

### ✅ Audit Trail
Every pipeline run is recorded in `audit.pipeline_runs` with start/end timestamps, row counts, status, and error messages.

### ✅ dbt Integration (optional)
```bash
dbt run --profiles-dir .    # materialise incremental mart models
dbt test                    # run schema + data quality tests
```

---

## Configuration

All settings are read from environment variables (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `RETAIL_API_BASE_URL` | – | Base URL of the retail API |
| `RETAIL_API_KEY` | – | API authentication key |
| `USE_MOCK_API` | `true` | Use generated data (no real API needed) |
| `DW_HOST` | `localhost` | PostgreSQL DW host |
| `DW_PASSWORD` | `dw_password` | DW password |
| `PIPELINE_BATCH_SIZE` | `1000` | Records per insert batch |
| `ALERT_EMAIL` | – | Email for Airflow failure alerts |

---

## Extending the Pipeline

| Goal | What to touch |
|------|--------------|
| Add a new data source | Add extractor in `src/extractors/` |
| Add a transformation rule | Extend `DataValidator` or `SalesTransformer` |
| Add a new mart table | Add SQL in `scripts/init_dw.sql` + new loader method + dbt model |
| Schedule a new DAG | Add a new file to `dags/` |
| Add an integration test | Add to `tests/integration/` (requires running DB) |

---

## License

MIT
