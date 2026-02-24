"""
Transform & Validate – cleans raw records, enforces business rules, and
derives calculated fields before loading into the warehouse.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import NamedTuple

from src.extractors.sales_api_extractor import RawSaleRecord
from src.utils.logger import get_logger

logger = get_logger(__name__)


# ─── Domain Objects ──────────────────────────────────────────────────────────

@dataclass
class CleanedSaleRecord:
    source_id:    str
    event_date:   date
    store_id:     str
    product_id:   str
    category:     str
    quantity:     int
    unit_price:   float
    discount_pct: float
    gross_revenue: float
    net_revenue:  float
    customer_id:  str
    region:       str


class ValidationResult(NamedTuple):
    valid:   list[CleanedSaleRecord]
    invalid: list[tuple[RawSaleRecord, str]]


# ─── Validators ──────────────────────────────────────────────────────────────

class DataValidator:
    MAX_UNIT_PRICE   = 100_000.0
    MAX_QUANTITY     = 10_000
    MAX_DISCOUNT_PCT = 100.0

    @classmethod
    def validate(cls, record: RawSaleRecord) -> str | None:
        """Return error message string if invalid, else None."""
        if not record.source_id:
            return "source_id is empty"
        if record.quantity <= 0:
            return f"quantity must be > 0, got {record.quantity}"
        if record.quantity > cls.MAX_QUANTITY:
            return f"quantity {record.quantity} exceeds max {cls.MAX_QUANTITY}"
        if record.unit_price <= 0:
            return f"unit_price must be > 0, got {record.unit_price}"
        if record.unit_price > cls.MAX_UNIT_PRICE:
            return f"unit_price {record.unit_price} exceeds max {cls.MAX_UNIT_PRICE}"
        if not (0 <= record.discount_pct <= cls.MAX_DISCOUNT_PCT):
            return f"discount_pct {record.discount_pct} out of range [0, 100]"
        if not record.store_id:
            return "store_id is empty"
        if not record.product_id:
            return "product_id is empty"
        return None


# ─── Transformer ─────────────────────────────────────────────────────────────

class SalesTransformer:
    """
    Applies cleaning, validation, and derived-field computation to a list of
    raw sale records.
    """

    DEFAULT_CATEGORY = "Uncategorized"
    DEFAULT_REGION   = "Unknown"

    def transform(self, records: list[RawSaleRecord]) -> ValidationResult:
        logger.info("Starting transformation", extra={"input_count": len(records)})

        valid:   list[CleanedSaleRecord]              = []
        invalid: list[tuple[RawSaleRecord, str]]      = []

        for raw in records:
            error = DataValidator.validate(raw)
            if error:
                logger.warning(
                    "Validation failed",
                    extra={"source_id": raw.source_id, "reason": error},
                )
                invalid.append((raw, error))
                continue

            cleaned = self._clean_and_derive(raw)
            valid.append(cleaned)

        logger.info(
            "Transformation complete",
            extra={"valid": len(valid), "invalid": len(invalid)},
        )
        if invalid:
            invalid_rate = len(invalid) / len(records) * 100
            if invalid_rate > 5:
                logger.warning(
                    "High invalid rate",
                    extra={"invalid_rate_pct": round(invalid_rate, 2)},
                )

        return ValidationResult(valid=valid, invalid=invalid)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _clean_and_derive(self, raw: RawSaleRecord) -> CleanedSaleRecord:
        category  = (raw.category or self.DEFAULT_CATEGORY).strip().title()
        region    = (raw.region or self.DEFAULT_REGION).strip().title()
        discount  = round(max(0.0, min(raw.discount_pct, 100.0)), 4)

        gross_revenue = round(raw.quantity * raw.unit_price, 4)
        net_revenue   = round(gross_revenue * (1 - discount / 100), 4)

        return CleanedSaleRecord(
            source_id    = raw.source_id.strip(),
            event_date   = raw.event_date,
            store_id     = raw.store_id.strip().upper(),
            product_id   = raw.product_id.strip().upper(),
            category     = category,
            quantity     = raw.quantity,
            unit_price   = raw.unit_price,
            discount_pct = discount,
            gross_revenue= gross_revenue,
            net_revenue  = net_revenue,
            customer_id  = (raw.customer_id or "").strip(),
            region       = region,
        )
