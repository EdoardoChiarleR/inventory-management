"""
Tests for the restocking endpoints and the cost data they rely on.
"""
from datetime import date, timedelta

import pytest

import main


@pytest.fixture(autouse=True)
def clean_restocking_orders():
    """Restocking orders live in memory: start and finish every test with an empty list."""
    main.restocking_orders.clear()
    yield
    main.restocking_orders.clear()


def forecast_by_sku():
    """Demand forecasts indexed by SKU, straight from the server data."""
    return {f["item_sku"]: f for f in main.demand_forecasts}


class TestDemandCostData:
    """The restocking tool needs a unit cost and a lead time for every forecast."""

    def test_forecasts_have_cost_and_lead_time(self, client):
        """Every demand forecast exposes unit_cost and lead_time_days."""
        data = client.get("/api/demand").json()
        assert len(data) > 0

        for forecast in data:
            assert forecast["unit_cost"] > 0
            assert forecast["lead_time_days"] > 0


class TestCreateRestockingOrder:
    """Test suite for POST /api/restocking-orders."""

    def test_create_order_uses_server_costs(self, client):
        """Totals are computed from server data and the order is stored."""
        forecasts = forecast_by_sku()
        payload = {
            "budget": 10000,
            "items": [
                {"sku": "WDG-001", "quantity": 150},
                {"sku": "MTR-304", "quantity": 5},
            ],
        }

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        expected_total = round(
            150 * forecasts["WDG-001"]["unit_cost"] + 5 * forecasts["MTR-304"]["unit_cost"], 2
        )
        assert order["total_cost"] == expected_total
        assert order["budget"] == 10000
        assert order["status"] == "Submitted"
        assert len(order["items"]) == 2
        assert order["items"][0]["line_total"] == round(150 * forecasts["WDG-001"]["unit_cost"], 2)

    def test_order_lead_time_is_the_slowest_item(self, client):
        """The whole order arrives when its slowest item arrives."""
        forecasts = forecast_by_sku()
        payload = {
            "budget": 10000,
            "items": [
                {"sku": "FLT-405", "quantity": 10},
                {"sku": "MTR-304", "quantity": 1},
            ],
        }

        order = client.post("/api/restocking-orders", json=payload).json()

        slowest = max(forecasts["FLT-405"]["lead_time_days"], forecasts["MTR-304"]["lead_time_days"])
        assert order["lead_time_days"] == slowest
        assert order["expected_delivery"] == (date.today() + timedelta(days=slowest)).isoformat()
        assert order["submitted_date"] == date.today().isoformat()

    def test_client_cannot_override_cost(self, client):
        """A unit_cost sent by the client is ignored: the server value is used."""
        forecasts = forecast_by_sku()
        payload = {
            "budget": 10000,
            "items": [{"sku": "GSK-203", "quantity": 10, "unit_cost": 0.01}],
        }

        order = client.post("/api/restocking-orders", json=payload).json()

        assert order["items"][0]["unit_cost"] == forecasts["GSK-203"]["unit_cost"]
        assert order["total_cost"] == round(10 * forecasts["GSK-203"]["unit_cost"], 2)

    def test_order_ids_increase(self, client):
        """Each order gets the next id and order number."""
        payload = {"budget": 1000, "items": [{"sku": "FLT-405", "quantity": 1}]}

        first = client.post("/api/restocking-orders", json=payload).json()
        second = client.post("/api/restocking-orders", json=payload).json()

        assert first["id"] == "RS-0001"
        assert second["id"] == "RS-0002"
        assert first["order_number"] != second["order_number"]

    def test_order_over_budget_is_rejected(self, client):
        """An order that costs more than the budget returns 400 and is not stored."""
        payload = {"budget": 100, "items": [{"sku": "WDG-001", "quantity": 150}]}

        response = client.post("/api/restocking-orders", json=payload)

        assert response.status_code == 400
        assert "budget" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_order_exactly_at_budget_is_accepted(self, client):
        """The budget is a limit, not a strict upper bound."""
        unit_cost = forecast_by_sku()["FLT-405"]["unit_cost"]
        payload = {"budget": round(unit_cost * 10, 2), "items": [{"sku": "FLT-405", "quantity": 10}]}

        response = client.post("/api/restocking-orders", json=payload)

        assert response.status_code == 201

    def test_unknown_sku_is_rejected(self, client):
        """A SKU that is not in the demand forecast returns 400."""
        payload = {"budget": 1000, "items": [{"sku": "NOPE-000", "quantity": 1}]}

        response = client.post("/api/restocking-orders", json=payload)

        assert response.status_code == 400
        assert "NOPE-000" in response.json()["detail"]

    @pytest.mark.parametrize(
        "payload",
        [
            {"budget": 1000, "items": []},
            {"budget": 1000, "items": [{"sku": "FLT-405", "quantity": 0}]},
            {"budget": 1000, "items": [{"sku": "FLT-405", "quantity": -3}]},
            {"budget": -5, "items": [{"sku": "FLT-405", "quantity": 1}]},
            {"items": [{"sku": "FLT-405", "quantity": 1}]},
        ],
    )
    def test_invalid_payload_is_rejected(self, client, payload):
        """Empty items, non-positive quantity, negative or missing budget return 422."""
        response = client.post("/api/restocking-orders", json=payload)

        assert response.status_code == 422


class TestListRestockingOrders:
    """Test suite for GET /api/restocking-orders."""

    def test_list_starts_empty(self, client):
        """With no orders placed the list is empty."""
        response = client.get("/api/restocking-orders")

        assert response.status_code == 200
        assert response.json() == []

    def test_list_returns_newest_first(self, client):
        """Submitted orders are listed with the most recent one first."""
        payload = {"budget": 1000, "items": [{"sku": "FLT-405", "quantity": 1}]}
        client.post("/api/restocking-orders", json=payload)
        client.post("/api/restocking-orders", json=payload)

        orders = client.get("/api/restocking-orders").json()

        assert [o["id"] for o in orders] == ["RS-0002", "RS-0001"]
