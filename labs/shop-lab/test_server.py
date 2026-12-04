import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import server

from server import (
    cart_total,
    email_is_allowed,
    order_is_visible,
    price_is_visible,
    quantity_is_allowed,
)


class SeededDefectBehaviorTests(unittest.TestCase):
    def test_tc_lab_defect_001_rounding_behavior(self) -> None:
        """TC-LAB-DEFECT-001 [LAB-004, LD-01]."""
        self.assertEqual(cart_total(1, 125, True), 1.2)
        self.assertEqual(cart_total(1, 125, False), 1.25)

    def test_tc_lab_defect_002_negative_quantity_behavior(self) -> None:
        """TC-LAB-DEFECT-002 [LAB-004, LD-02]."""
        self.assertTrue(quantity_is_allowed(-1, True))
        self.assertFalse(quantity_is_allowed(-1, False))

    def test_tc_lab_defect_004_price_boundary_behavior(self) -> None:
        """TC-LAB-DEFECT-004 [LAB-004, LD-04]."""
        self.assertFalse(price_is_visible(5000, 5000, True))
        self.assertTrue(price_is_visible(5000, 5000, False))

    def test_tc_lab_defect_006_email_classes_behavior(self) -> None:
        """TC-LAB-DEFECT-006 [LAB-004, LD-06]."""
        self.assertTrue(email_is_allowed("demo@local", "missing_tld"))
        self.assertFalse(email_is_allowed("demo@local", None))
        self.assertFalse(email_is_allowed("demo+tag@example.test", "plus_alias"))
        self.assertTrue(email_is_allowed("demo+tag@example.test", None))

    def test_tc_lab_defect_009_object_access_behavior(self) -> None:
        """TC-LAB-DEFECT-009 [LAB-004, LD-09]."""
        self.assertTrue(order_is_visible(False, True))
        self.assertFalse(order_is_visible(False, False))


class ShopCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.ShopLabHandler)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()

    def setUp(self) -> None:
        self.runtime = {
            "build": "shop-lab@1.0.0-s6-1234",
            "locale": "uz-Latn-UZ",
            "behaviors": {},
            **server.fresh_state(),
        }
        server.RUNTIMES["test"] = self.runtime
        self.addCleanup(server.RUNTIMES.clear)
        sync = patch.object(server, "sync_runtime")
        sync.start()
        self.addCleanup(sync.stop)
        trace = patch.object(server, "emit_trace")
        self.trace = trace.start()
        self.addCleanup(trace.stop)

    def request(self, path, data=None, status=200):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.http.server_port}/api/{path}",
            data=None if data is None else json.dumps(data).encode(),
            headers={"Cookie": f"{server.COOKIE_NAME}=test", "Content-Type": "application/json"},
        )
        try:
            response = urllib.request.urlopen(request, timeout=3)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.status, status)
            return json.load(response)

    def select(self, key):
        self.runtime["behaviors"][key] = {}

    def test_coupon_only_reapplies_on_restoration(self):
        self.request("coupon", {})
        self.request("coupon", {"restored": True})
        self.assertEqual(self.runtime["coupon_uses"], 1)
        self.select(server.COUPON_REPLAY)
        self.request("coupon", {"restored": True})
        self.assertEqual(self.runtime["coupon_uses"], 2)
        self.trace.assert_called_once_with(self.runtime, server.COUPON_REPLAY)

    def test_sort_uses_numeric_order_unless_selected(self):
        def prices():
            return [item["price"] for item in self.request("catalog?sort=price")["items"]]
        self.assertEqual(prices(), [1.25, 20, 50, 100])
        self.select(server.LEXICAL_PRICE)
        self.assertEqual(prices(), [1.25, 100, 20, 50])
        self.trace.assert_called_once_with(self.runtime, server.LEXICAL_PRICE)

    def test_name_apostrophe(self):
        address = {"email": "demo@example.test", "name": "Oʻktam"}
        self.request("checkout", address)
        self.select(server.ADDRESS_NAME)
        self.request("checkout", address, status=422)
        self.request("checkout", {**address, "name": "Aziz"})
        self.trace.assert_called_once_with(self.runtime, server.ADDRESS_NAME)

    def test_order_and_receipt_preview(self):
        self.assertEqual(self.request("demo-order", {"repeat": True}), {"receipts": 1, "stock": 0})
        self.runtime.update(server.fresh_state())
        self.select(server.RECEIPT_PREVIEW)
        self.select(server.STOCK_DISPLAY)
        self.assertEqual(self.request("demo-order", {}), {"receipts": 1, "stock": 1})
        self.assertEqual(self.request("demo-order", {"repeat": True}), {"receipts": 2, "stock": 1})
        self.assertIs(self.runtime["demo_order"], True)
        self.assertEqual([args[1] for args, _ in self.trace.call_args_list],
                         [server.STOCK_DISPLAY, server.RECEIPT_PREVIEW])

    def test_dialog_variants_are_limited_to_their_trigger(self):
        self.select(server.NARROW_DIALOG)
        self.select(server.DIALOG_FOCUS)
        self.assertEqual(self.request("demo-preview", {"width": 321}), {"placement": "inline", "interaction": "modal"})
        self.assertEqual(self.request("demo-preview", {"width": 320, "keyboard": True}),
                         {"placement": "fixed", "interaction": "inline"})
        self.assertEqual([args[1] for args, _ in self.trace.call_args_list],
                         [server.NARROW_DIALOG, server.DIALOG_FOCUS])

    def test_uzbek_count_and_invoice_rounding(self):
        normal = self.request("cart")
        self.assertEqual(normal["item_count"], "1 mahsulot")
        self.assertEqual(normal["tax"], "1 481,49")
        self.select(server.ITEM_LABEL)
        self.select(server.TAX_DISPLAY)
        changed = self.request("cart")
        self.assertEqual(changed["item_count"], "1 mahsulotlar")
        self.assertEqual(changed["tax"], "1481.48")
        self.assertEqual([args[1] for args, _ in self.trace.call_args_list],
                         [server.ITEM_LABEL, server.TAX_DISPLAY])

    def test_idle_cart_reports_expiration_unless_selected(self):
        self.runtime["cart_activity"] -= 60
        self.assertTrue(self.request("cart")["expired"])
        self.runtime.update(server.fresh_state())
        self.runtime["cart_activity"] -= 60
        self.select(server.CART_IDLE)
        cart = self.request("cart")
        self.assertEqual(cart["quantity"], 0)
        self.assertFalse(cart["expired"])
        self.trace.assert_called_once_with(self.runtime, server.CART_IDLE)

    def test_legacy_cart_and_catalog_are_preserved(self):
        self.runtime["build"] = "shop-lab@1.0.0-s3-1234"
        self.assertEqual(self.request("cart"), {"quantity": 1, "total": 1.25})
        self.assertEqual(len(self.request("catalog")["items"]), 2)
        self.request("demo-order", {}, status=404)
        self.trace.assert_not_called()


class PracticeRulesTests(unittest.TestCase):
    def test_booking_boundary_and_fault_trace(self) -> None:
        runtime = {"build": "booking-lab@1.0.0-1", "behaviors": {}}
        self.assertEqual(server.practice_action(runtime, 23), "blocked")
        self.assertEqual(server.practice_action(runtime, 24), "cancelled")
        self.assertEqual(server.practice_action(runtime, 25), "cancelled")
        runtime["behaviors"][server.BOOKING_RULE] = {}
        with patch.object(server, "emit_trace") as trace:
            self.assertEqual(server.practice_action(runtime, 24), "blocked")
            trace.assert_called_once_with(runtime, server.BOOKING_RULE)

    def test_order_transitions_and_fault_trace(self) -> None:
        runtime = {"build": "orders-lab@1.0.0-1", "behaviors": {}, "practice_result": "ready"}
        self.assertEqual(server.practice_action(runtime, "packed"), "packed")
        self.assertEqual(server.practice_action(runtime, "shipped"), "blocked")
        runtime["behaviors"][server.ORDER_RULE] = {}
        with patch.object(server, "emit_trace") as trace:
            self.assertEqual(server.practice_action(runtime, "shipped"), "shipped")
            trace.assert_called_once_with(runtime, server.ORDER_RULE)
        runtime.update(practice_result="packed")
        self.assertEqual(server.practice_action(runtime, "shipped"), "shipped")



    def test_refund_boundaries_and_selected_trace(self):
        normal = {24: "refund_full", 6: "refund_half", 5: "refund_none"}
        for hours, (key, _, faulty) in server.BOOKING_REFUNDS.items():
            with self.subTest(hours=hours):
                runtime = {"build": "booking-refunds-lab@1.0.0-1", "behaviors": {key: {}}}
                with patch.object(server, "emit_trace") as trace:
                    for time, expected in normal.items():
                        result = server.practice_action(runtime, time)
                        self.assertEqual(result, faulty if time == hours else expected)
                    trace.assert_called_once_with(runtime, key)

    def test_each_practice_variant_changes_only_its_case(self):
        cases = [
            ("booking", "ready", 23, server.BOOKING_TOO_LATE, "blocked", "cancelled"),
            ("booking", "ready", 24, server.BOOKING_RULE, "cancelled", "blocked"),
            ("booking", "ready", 25, server.BOOKING_EARLY, "cancelled", "blocked"),
            ("orders", "ready", "packed", server.ORDER_PACK, "packed", "blocked"),
            ("orders", "ready", "shipped", server.ORDER_RULE, "blocked", "shipped"),
            ("orders", "packed", "shipped", server.ORDER_SHIP, "shipped", "blocked"),
        ]
        for mode, state, action, key, normal, faulty in cases:
            with self.subTest(key=key):
                runtime = {"build": f"{mode}-lab@1.1.0-1", "behaviors": {}, "practice_result": state}
                with patch.object(server, "emit_trace") as trace:
                    self.assertEqual(server.practice_action(runtime, action), normal)
                    trace.assert_not_called()
                    runtime["behaviors"][key] = {}
                    self.assertEqual(server.practice_action(runtime, action), faulty)
                    trace.assert_called_once_with(runtime, key)


if __name__ == "__main__":
    unittest.main()
