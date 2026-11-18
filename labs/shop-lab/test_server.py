import unittest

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


if __name__ == "__main__":
    unittest.main()
