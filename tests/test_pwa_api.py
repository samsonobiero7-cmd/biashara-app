import os
import unittest
from unittest.mock import patch
from uuid import uuid4

os.environ["APP_ENV"] = "development"
os.environ.setdefault("SESSION_SECRET", "test-only-session-secret")

from fastapi.testclient import TestClient

import pwa_api


class PWAApiTests(unittest.TestCase):
    def setUp(self):
        pwa_api.app.dependency_overrides[pwa_api.current_owner] = (
            lambda: "owner@example.com"
        )
        pwa_api.app.dependency_overrides[pwa_api.require_csrf] = lambda: None
        self.client = TestClient(pwa_api.app)

    def tearDown(self):
        pwa_api.app.dependency_overrides.clear()

    def test_create_business_uses_signed_in_owner_and_trims_name(self):
        with patch.object(pwa_api.operations, "register_business", return_value=8) as register:
            response = self.client.post(
                "/api/businesses",
                json={"business_name": "  Njeri Shop  ", "business_type": "Grocery"},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"business_id": 8})
        register.assert_called_once_with(
            business_name="Njeri Shop",
            business_type="Grocery",
            owner_email="owner@example.com",
        )

    def test_business_routes_require_a_signed_in_session(self):
        pwa_api.app.dependency_overrides.pop(pwa_api.current_owner)
        response = self.client.get("/api/businesses")

        self.assertEqual(response.status_code, 401)

    def test_state_changes_require_a_csrf_token(self):
        pwa_api.app.dependency_overrides.pop(pwa_api.require_csrf)
        response = self.client.post("/api/auth/logout", json={})

        self.assertEqual(response.status_code, 403)

    def test_sale_sync_is_scoped_to_signed_in_owner(self):
        client_sale_id = str(uuid4())
        payload = {
            "sales": [
                {
                    "client_sale_id": client_sale_id,
                    "created_at": "2025-01-02T03:04:05Z",
                    "items": [
                        {"product_id": 12, "quantity": 2, "unit_price": 25}
                    ],
                    "payment_method": "Cash",
                    "payment_reference": None,
                }
            ]
        }
        with (
            patch.object(pwa_api, "assert_business_owner"),
            patch.object(pwa_api.operations, "record_sale_secure", return_value=41) as record,
        ):
            response = self.client.post(
                "/api/businesses/7/sales/sync",
                json=payload,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "accepted": [{"client_sale_id": client_sale_id, "sale_id": 41}],
                "errors": [],
            },
        )
        self.assertEqual(record.call_args.kwargs["owner_email"], "owner@example.com")
        self.assertEqual(record.call_args.kwargs["business_id"], 7)
        self.assertEqual(record.call_args.kwargs["offline_sale_id"], client_sale_id)

    def test_sync_rejects_client_supplied_owner_email(self):
        with patch.object(pwa_api.operations, "record_sale_secure") as record:
            response = self.client.post(
                "/api/businesses/7/sales/sync",
                json={
                    "sales": [
                        {
                            "client_sale_id": str(uuid4()),
                            "created_at": "2025-01-02T03:04:05Z",
                            "items": [
                                {"product_id": 12, "quantity": 1, "unit_price": 25}
                            ],
                            "payment_method": "Cash",
                            "owner_email": "someone-else@example.com",
                        }
                    ]
                },
            )

        self.assertEqual(response.status_code, 422)
        record.assert_not_called()

    def test_products_require_nonnegative_finite_prices_and_stock(self):
        response = self.client.post(
            "/api/businesses/7/products",
            json={
                "product_name": "Sugar",
                "buying_price": 20,
                "selling_price": 30,
                "stock_quantity": -1,
                "reorder_level": 5,
            },
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
