from decimal import Decimal

from django.test import SimpleTestCase

from apps.orders.services.pricing import PricingEngine


class PricingTests(SimpleTestCase):
    def test_no_coupon_keeps_full_price(self):
        result = PricingEngine.calculate([(100_000, 2)])
        self.assertEqual(result['discount_amount'], 0)
        self.assertEqual(result['total_amount'], 200_000)

    def test_discount_applies_to_the_whole_order(self):
        result = PricingEngine.calculate([(100_000, 2), (250_000, 1)], 10)
        self.assertEqual(result['lines_total'], [200_000, 250_000])
        self.assertEqual(result['subtotal'], 450_000)
        self.assertEqual(result['discount_amount'], 45_000)
        self.assertEqual(result['total_amount'], 405_000)
        self.assertIsInstance(result['total_amount'], Decimal)

    def test_half_dong_rounds_up(self):
        result = PricingEngine.calculate([(100_005, 1)], 10)
        self.assertEqual(result['discount_amount'], 10_001)
        self.assertEqual(result['total_amount'], 90_004)

    def test_less_than_half_dong_rounds_down(self):
        self.assertEqual(PricingEngine.round_vnd('10.49'), 10)

    def test_round_once_after_adding_the_lines(self):
        result = PricingEngine.calculate([(105, 1), (105, 1)], 10)
        self.assertEqual(result['discount_amount'], 21)

    def test_full_discount_cannot_leave_a_balance(self):
        result = PricingEngine.calculate([(99_999, 3)], 100)
        self.assertEqual(result['total_amount'], 0)
