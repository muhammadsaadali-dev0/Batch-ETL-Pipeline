"""
Unit tests for SalesTransformer and DataValidator.

Run with:  pytest tests/ -v
"""
from __future__ import annotations

from datetime import date

import pytest

from src.extractors.sales_api_extractor import RawSaleRecord
from src.transformers.sales_transformer import (
    CleanedSaleRecord,
    DataValidator,
    SalesTransformer,
)

# ─── Fixtures ────────────────────────────────────────────────────────────────

def make_raw(**overrides) -> RawSaleRecord:
    defaults = dict(
        source_id    = "TXN-001",
        event_date   = date(2024, 1, 15),
        store_id     = "store_01",
        product_id   = "prod_99",
        category     = "electronics",
        quantity     = 2,
        unit_price   = 149.99,
        discount_pct = 10.0,
        customer_id  = "CUST-001",
        region       = "north",
        raw_payload  = {},
    )
    defaults.update(overrides)
    return RawSaleRecord(**defaults)


# ─── DataValidator ────────────────────────────────────────────────────────────

class TestDataValidator:
    def test_valid_record_returns_none(self):
        assert DataValidator.validate(make_raw()) is None

    def test_zero_quantity_is_invalid(self):
        err = DataValidator.validate(make_raw(quantity=0))
        assert err is not None
        assert "quantity" in err.lower()

    def test_negative_quantity_is_invalid(self):
        assert DataValidator.validate(make_raw(quantity=-5)) is not None

    def test_negative_price_is_invalid(self):
        assert DataValidator.validate(make_raw(unit_price=-1.0)) is not None

    def test_zero_price_is_invalid(self):
        assert DataValidator.validate(make_raw(unit_price=0)) is not None

    def test_over_max_price_is_invalid(self):
        assert DataValidator.validate(make_raw(unit_price=200_000)) is not None

    def test_discount_over_100_is_invalid(self):
        assert DataValidator.validate(make_raw(discount_pct=101)) is not None

    def test_negative_discount_is_invalid(self):
        assert DataValidator.validate(make_raw(discount_pct=-1)) is not None

    def test_empty_source_id_is_invalid(self):
        assert DataValidator.validate(make_raw(source_id="")) is not None

    def test_empty_store_id_is_invalid(self):
        assert DataValidator.validate(make_raw(store_id="")) is not None

    def test_discount_exactly_100_is_valid(self):
        assert DataValidator.validate(make_raw(discount_pct=100.0)) is None

    def test_discount_zero_is_valid(self):
        assert DataValidator.validate(make_raw(discount_pct=0.0)) is None


# ─── SalesTransformer ────────────────────────────────────────────────────────

class TestSalesTransformer:
    def setup_method(self):
        self.transformer = SalesTransformer()

    def test_valid_record_appears_in_valid_list(self):
        result = self.transformer.transform([make_raw()])
        assert len(result.valid) == 1
        assert len(result.invalid) == 0

    def test_invalid_record_appears_in_invalid_list(self):
        result = self.transformer.transform([make_raw(quantity=0)])
        assert len(result.valid) == 0
        assert len(result.invalid) == 1

    def test_gross_revenue_calculation(self):
        raw    = make_raw(quantity=3, unit_price=100.0, discount_pct=0.0)
        result = self.transformer.transform([raw])
        assert result.valid[0].gross_revenue == pytest.approx(300.0)

    def test_net_revenue_with_discount(self):
        # net = 3 * 100 * (1 - 10/100) = 270.0
        raw    = make_raw(quantity=3, unit_price=100.0, discount_pct=10.0)
        result = self.transformer.transform([raw])
        assert result.valid[0].net_revenue == pytest.approx(270.0)

    def test_store_id_uppercased(self):
        result = self.transformer.transform([make_raw(store_id="store_01")])
        assert result.valid[0].store_id == "STORE_01"

    def test_category_title_cased(self):
        result = self.transformer.transform([make_raw(category="electronics")])
        assert result.valid[0].category == "Electronics"

    def test_region_title_cased(self):
        result = self.transformer.transform([make_raw(region="north")])
        assert result.valid[0].region == "North"

    def test_empty_category_defaults(self):
        result = self.transformer.transform([make_raw(category="")])
        assert result.valid[0].category == "Uncategorized"

    def test_mixed_batch(self):
        records = [
            make_raw(source_id="GOOD-1"),
            make_raw(source_id="BAD-1", quantity=-1),
            make_raw(source_id="GOOD-2"),
        ]
        result = self.transformer.transform(records)
        assert len(result.valid)   == 2
        assert len(result.invalid) == 1

    def test_empty_input(self):
        result = self.transformer.transform([])
        assert result.valid   == []
        assert result.invalid == []
