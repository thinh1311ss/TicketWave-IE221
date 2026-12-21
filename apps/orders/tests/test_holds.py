from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from apps.common.exceptions import BusinessError
from apps.common.testing import BookingTestCase, item
from apps.orders.models import Order
from apps.orders.services.order_service import OrderService


class HoldTests(BookingTestCase):
    def expire(self, order):
        order.expires_at = timezone.now() - timedelta(seconds=1)
        order.save(update_fields=['expires_at'])

    def test_customer_cancellation_returns_stock_and_coupon_only_once(self):
        order = self.book()
        OrderService.cancel_order(order, self.customer)
        self.assertEqual(order.status, Order.Status.CANCELLED)
        with self.assertRaisesMessage(BusinessError, 'CANCEL_FAILED'):
            OrderService.cancel_order(order, self.customer)
        self.assert_inventory(10, 0)

    def test_admin_can_cancel_a_customers_order(self):
        order = self.book()
        OrderService.cancel_order(order, self.admin)
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assert_inventory(10, 0)

    def test_another_customer_cannot_cancel(self):
        order = self.book()
        with self.assertRaisesMessage(BusinessError, 'UNAUTHORIZED'):
            OrderService.cancel_order(order, self.other_customer)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assert_inventory(8, 1)

    def test_release_skips_unexpired_orders(self):
        self.book()
        self.assertEqual(OrderService.release_expired(), 0)
        self.assert_inventory(8, 1)

    def test_exact_deadline_expires_the_hold_once(self):
        order = self.book()
        with patch('django.utils.timezone.now', return_value=order.expires_at):
            self.assertEqual(OrderService.release_expired(), 1)
            self.assertEqual(OrderService.release_expired(), 0)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assert_inventory(10, 0)

    def test_cancellation_preserves_expired_status(self):
        order = self.book()
        self.expire(order)
        self.assertFalse(OrderService.cancel_pending(order.pk))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assert_inventory(10, 0)

    def test_reuse_last_coupon_even_when_tickets_are_available(self):
        old_order = self.book()
        self.expire(old_order)
        new_order = OrderService.create_order(
            self.other_customer, [item(self.regular, 1)], self.coupon.code
        )
        old_order.refresh_from_db()
        self.assertEqual(old_order.status, Order.Status.EXPIRED)
        self.assertEqual(new_order.total_amount, 90_000)
        self.assert_inventory(9, 1)

    @override_settings(MAX_TICKETS_PER_ORDER=10)
    def test_reuse_all_stock_after_expiry(self):
        old_order = self.book(10)
        self.expire(old_order)
        self.book(3)
        self.assert_inventory(7, 1)

    def test_failed_booking_does_not_undo_expiry(self):
        old_order = self.book()
        self.expire(old_order)
        with self.assertRaisesMessage(BusinessError, 'INVALID_COUPON'):
            OrderService.create_order(self.customer, [item(self.regular, 1)], 'UNKNOWN')
        old_order.refresh_from_db()
        self.assertEqual(old_order.status, Order.Status.EXPIRED)
        self.assert_inventory(10, 0)
