import unittest
from datetime import date

from src.coupon import Coupon, discount_cents


class CouponExamples(unittest.TestCase):
    def test_coupon_examples(self):
        self.assertEqual(
            discount_cents(5000, Coupon("fixed", 1200, date(2026, 12, 31)), date(2026, 12, 31)),
            1200,
        )
        self.assertEqual(
            discount_cents(5000, Coupon("percent", 25, date(2026, 12, 31)), date(2026, 12, 1)),
            1250,
        )
        self.assertEqual(
            discount_cents(500, Coupon("fixed", 1200, date(2026, 12, 31)), date(2026, 12, 1)),
            500,
        )
        self.assertEqual(
            discount_cents(1000, Coupon("fixed", 200, date(2026, 11, 30)), date(2026, 12, 1)),
            0,
        )
        self.assertEqual(
            discount_cents(101, Coupon("percent", 25, date(2026, 12, 31)), date(2026, 12, 1)),
            25,
        )

    def test_negative_subtotal_is_rejected(self):
        with self.assertRaises(ValueError):
            discount_cents(-1, Coupon("fixed", 100, date(2026, 12, 31)), date(2026, 12, 1))
