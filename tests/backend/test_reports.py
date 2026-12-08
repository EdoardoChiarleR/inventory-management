"""
Tests for the report endpoints (quarterly performance and monthly trends).
"""
import pytest

import main


class TestQuarterlyReports:
    """Test suite for GET /api/reports/quarterly."""

    def test_structure_and_order(self, client):
        """Quarters are returned in order, with the expected fields."""
        response = client.get("/api/reports/quarterly")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        assert [q["quarter"] for q in data] == sorted(q["quarter"] for q in data)

        for quarter in data:
            for field in ("quarter", "total_orders", "total_revenue", "avg_order_value", "fulfillment_rate"):
                assert field in quarter

    def test_totals_match_orders(self, client):
        """Order counts and revenue add up to the full orders list."""
        data = client.get("/api/reports/quarterly").json()

        assert sum(q["total_orders"] for q in data) == len(main.orders)
        expected_revenue = sum(o["total_value"] for o in main.orders)
        assert sum(q["total_revenue"] for q in data) == pytest.approx(expected_revenue)

    def test_fulfillment_rate_is_a_percentage(self, client):
        """The fulfillment rate stays between 0 and 100."""
        for quarter in client.get("/api/reports/quarterly").json():
            assert 0 <= quarter["fulfillment_rate"] <= 100

    def test_month_filter_keeps_only_that_quarter(self, client):
        """Filtering on a month leaves only the quarter that contains it."""
        data = client.get("/api/reports/quarterly", params={"month": "2025-09"}).json()

        assert [q["quarter"] for q in data] == ["Q3-2025"]
        expected = len(client.get("/api/orders", params={"month": "2025-09"}).json())
        assert data[0]["total_orders"] == expected

    def test_quarter_filter(self, client):
        """A quarter value such as Q1-2025 is accepted as the period."""
        data = client.get("/api/reports/quarterly", params={"month": "Q1-2025"}).json()

        assert [q["quarter"] for q in data] == ["Q1-2025"]

    def test_warehouse_filter_matches_orders_api(self, client):
        """The reports count the same orders as /api/orders for the same filter."""
        params = {"warehouse": "San Francisco"}

        report = client.get("/api/reports/quarterly", params=params).json()
        orders = client.get("/api/orders", params=params).json()

        assert sum(q["total_orders"] for q in report) == len(orders)

    def test_unmatched_filter_returns_empty_list(self, client):
        """A filter that matches nothing returns an empty list, not an error."""
        response = client.get("/api/reports/quarterly", params={"warehouse": "Atlantis"})

        assert response.status_code == 200
        assert response.json() == []


class TestMonthlyTrends:
    """Test suite for GET /api/reports/monthly-trends."""

    def test_structure_and_order(self, client):
        """Months are returned oldest first, with the expected fields."""
        response = client.get("/api/reports/monthly-trends")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        assert [m["month"] for m in data] == sorted(m["month"] for m in data)

        for month in data:
            for field in ("month", "order_count", "revenue", "delivered_count"):
                assert field in month
            assert month["delivered_count"] <= month["order_count"]

    def test_totals_match_orders(self, client):
        """Order counts add up to the full orders list."""
        data = client.get("/api/reports/monthly-trends").json()

        assert sum(m["order_count"] for m in data) == len(main.orders)

    def test_month_filter_returns_single_month(self, client):
        """Filtering on a month returns only that month."""
        data = client.get("/api/reports/monthly-trends", params={"month": "2025-03"}).json()

        assert [m["month"] for m in data] == ["2025-03"]

    def test_status_filter_matches_orders_api(self, client):
        """The monthly counts follow the status filter, like /api/orders."""
        params = {"status": "Delivered"}

        trends = client.get("/api/reports/monthly-trends", params=params).json()
        orders = client.get("/api/orders", params=params).json()

        assert sum(m["order_count"] for m in trends) == len(orders)
        assert all(m["delivered_count"] == m["order_count"] for m in trends)

    def test_combined_filters(self, client):
        """Several filters at once narrow the result like they do for orders."""
        params = {"warehouse": "Tokyo", "category": "Sensors"}

        trends = client.get("/api/reports/monthly-trends", params=params).json()
        orders = client.get("/api/orders", params=params).json()

        assert sum(m["order_count"] for m in trends) == len(orders)
