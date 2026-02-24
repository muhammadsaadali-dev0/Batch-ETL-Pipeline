"""
Extract – pulls paginated sales data from the Retail API.

Supports real API calls AND a mock mode for local dev / CI.
"""
from __future__ import annotations

import os
import random
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterator

import requests

from config.settings import api_config
from src.utils.logger import get_logger
from src.utils.retry import retry

logger = get_logger(__name__)


@dataclass
class RawSaleRecord:
    source_id:    str
    event_date:   date
    store_id:     str
    product_id:   str
    category:     str
    quantity:     int
    unit_price:   float
    discount_pct: float
    customer_id:  str
    region:       str
    raw_payload:  dict


class SalesAPIExtractor:
    """
    Paginates through the Retail Sales API for a given date and yields
    RawSaleRecord objects.

    Set env var USE_MOCK_API=true to use generated data instead of real HTTP calls.
    """

    MOCK_CATEGORIES = ["Electronics", "Apparel", "Groceries", "Home & Garden", "Sports"]
    MOCK_REGIONS    = ["North", "South", "East", "West", "Central"]

    def __init__(self, target_date: date):
        self.target_date = target_date
        self.use_mock    = os.getenv("USE_MOCK_API", "true").lower() == "true"
        self.session     = requests.Session()
        self.session.headers.update({
            "X-API-Key":   api_config.api_key,
            "Accept":      "application/json",
            "User-Agent":  "RetailETL/1.0",
        })

    # ── Public ────────────────────────────────────────────────────────────────

    def extract(self) -> list[RawSaleRecord]:
        logger.info(
            "Starting extraction",
            extra={"target_date": str(self.target_date), "mock": self.use_mock},
        )
        records = list(self._fetch_all_pages())
        logger.info("Extraction complete", extra={"records_fetched": len(records)})
        return records

    # ── Private ───────────────────────────────────────────────────────────────

    def _fetch_all_pages(self) -> Iterator[RawSaleRecord]:
        if self.use_mock:
            yield from self._mock_records()
            return

        page = 1
        while True:
            data, has_more = self._fetch_page(page)
            for item in data:
                yield self._parse_record(item)
            if not has_more:
                break
            page += 1

    @retry(max_attempts=api_config.max_retries, backoff=api_config.retry_backoff,
           exceptions=(requests.RequestException,))
    def _fetch_page(self, page: int) -> tuple[list[dict], bool]:
        url = f"{api_config.base_url}/v1/sales"
        params = {
            "date":     self.target_date.isoformat(),
            "page":     page,
            "pageSize": api_config.page_size,
        }
        logger.debug("Fetching page", extra={"page": page, "url": url})
        resp = self.session.get(url, params=params, timeout=api_config.timeout)
        resp.raise_for_status()
        body = resp.json()
        return body.get("data", []), body.get("hasMore", False)

    @staticmethod
    def _parse_record(item: dict) -> RawSaleRecord:
        return RawSaleRecord(
            source_id    = str(item["id"]),
            event_date   = date.fromisoformat(item["date"]),
            store_id     = str(item["storeId"]),
            product_id   = str(item["productId"]),
            category     = item.get("category", "Unknown"),
            quantity     = int(item["quantity"]),
            unit_price   = float(item["unitPrice"]),
            discount_pct = float(item.get("discountPct", 0)),
            customer_id  = str(item.get("customerId", "")),
            region       = item.get("region", "Unknown"),
            raw_payload  = item,
        )

    def _mock_records(self) -> Iterator[RawSaleRecord]:
        """Generate realistic-looking fake data for development."""
        n = random.randint(200, 600)
        logger.info("Generating mock records", extra={"count": n})
        for i in range(n):
            store_id  = f"STORE_{random.randint(1, 20):03d}"
            product_id = f"PROD_{random.randint(1, 500):04d}"
            category  = random.choice(self.MOCK_CATEGORIES)
            qty       = random.randint(1, 20)
            price     = round(random.uniform(5.99, 499.99), 2)
            discount  = round(random.choice([0, 0, 0, 5, 10, 15, 20]), 2)
            payload   = {
                "id": f"{self.target_date.isoformat()}-{store_id}-{i:06d}",
                "date": self.target_date.isoformat(),
                "storeId": store_id,
                "productId": product_id,
                "category": category,
                "quantity": qty,
                "unitPrice": price,
                "discountPct": discount,
                "customerId": f"CUST_{random.randint(1, 10000):05d}",
                "region": random.choice(self.MOCK_REGIONS),
            }
            yield self._parse_record(payload)
