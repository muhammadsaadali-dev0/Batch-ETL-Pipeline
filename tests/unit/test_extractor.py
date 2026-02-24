"""
Unit tests for SalesAPIExtractor.
"""
from __future__ import annotations

import os
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from src.extractors.sales_api_extractor import RawSaleRecord, SalesAPIExtractor


@pytest.fixture(autouse=True)
def use_mock_api(monkeypatch):
    monkeypatch.setenv("USE_MOCK_API", "true")


class TestSalesAPIExtractorMock:
    def test_returns_list_of_raw_records(self):
        extractor = SalesAPIExtractor(target_date=date(2024, 1, 15))
        records   = extractor.extract()
        assert isinstance(records, list)
        assert len(records) > 0
        assert all(isinstance(r, RawSaleRecord) for r in records)

    def test_all_records_have_correct_date(self):
        target = date(2024, 3, 10)
        extractor = SalesAPIExtractor(target_date=target)
        records   = extractor.extract()
        assert all(r.event_date == target for r in records)

    def test_all_records_have_positive_quantity(self):
        records = SalesAPIExtractor(target_date=date(2024, 1, 1)).extract()
        assert all(r.quantity > 0 for r in records)

    def test_all_records_have_positive_price(self):
        records = SalesAPIExtractor(target_date=date(2024, 1, 1)).extract()
        assert all(r.unit_price > 0 for r in records)

    def test_all_records_have_valid_discount(self):
        records = SalesAPIExtractor(target_date=date(2024, 1, 1)).extract()
        assert all(0 <= r.discount_pct <= 100 for r in records)


class TestSalesAPIExtractorReal:
    """Test real API path with mocked HTTP session."""

    def test_fetch_page_called_once_when_no_more_pages(self, monkeypatch):
        monkeypatch.setenv("USE_MOCK_API", "false")
        extractor = SalesAPIExtractor(target_date=date(2024, 1, 1))

        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "data": [
                {
                    "id": "T001", "date": "2024-01-01", "storeId": "S1",
                    "productId": "P1", "category": "Tech", "quantity": 1,
                    "unitPrice": 9.99, "discountPct": 0, "customerId": "C1",
                    "region": "North",
                }
            ],
            "hasMore": False,
        }
        mock_resp.raise_for_status = MagicMock()
        extractor.session.get = MagicMock(return_value=mock_resp)

        records = extractor.extract()
        assert len(records) == 1
        assert records[0].source_id == "T001"
        assert extractor.session.get.call_count == 1

    def test_retry_on_request_exception(self, monkeypatch):
        import requests
        monkeypatch.setenv("USE_MOCK_API", "false")
        extractor = SalesAPIExtractor(target_date=date(2024, 1, 1))

        call_count = 0
        def side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise requests.RequestException("connection error")
            m = MagicMock()
            m.json.return_value = {"data": [], "hasMore": False}
            m.raise_for_status = MagicMock()
            return m

        extractor.session.get = side_effect
        records = extractor.extract()
        assert records == []
        assert call_count == 3  # 2 failures + 1 success
