from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from apps.common.exceptions import BusinessError, OutOfStock
from apps.common.testing import BookingTestCase, create_show, create_ticket_type, item
from apps.events.models import Event
from apps.orders.models import Order, OrderItem
from apps.orders.services.order_service import OrderService
from apps.tickets.models import Ticket


class OrderServiceTests(BookingTestCase):
    def test_booking_reserves_stock_and_coupon_before_payment(self):
        order = self.book()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.total_amount, 180_000)
        self.assert_inventory(8, 1)
        self.assertFalse(Ticket.objects.exists())

    @override_settings(ORDER_HOLD_MINUTES=10)
    def test_hold_duration_is_ten_minutes(self):
        now = timezone.now()
        with patch('django.utils.timezone.now', return_value=now):
            order = self.book()
        self.assertEqual(order.expires_at, now + timedelta(minutes=10))

    def test_merge_repeated_ticket_types_into_one_item(self):
        lines = [item(self.regular, 1), item(self.regular, 2)]
        order = OrderService.create_order(self.customer, lines)
        self.assertEqual(order.items.get().quantity, 3)
        self.assert_inventory(7, 0)

    def test_reject_empty_order(self):
        with self.assertRaisesMessage(BusinessError, 'EMPTY_ORDER'):
            OrderService.create_order(self.customer, [])

    def test_reject_non_positive_quantities(self):
        for quantity in (0, -1):
            with self.subTest(quantity=quantity):
                with self.assertRaisesMessage(BusinessError, 'INVALID_QTY'):
                    self.book(quantity)
        self.assert_inventory(10, 0)

    @override_settings(MAX_TICKETS_PER_ORDER=10)
    def test_limit_applies_to_the_sum_of_all_lines(self):
        lines = [item(self.regular, 6), item(self.vip, 5)]
        with self.assertRaisesMessage(BusinessError, 'TOO_MANY_TICKETS'):
            OrderService.create_order(self.customer, lines)

    @override_settings(MAX_TICKETS_PER_ORDER=10)
    def test_exact_limit_is_allowed_but_no_more_stock_remains(self):
        self.book(10)
        with self.assertRaises(OutOfStock):
            OrderService.create_order(self.other_customer, [item(self.regular, 1)])
        self.assert_inventory(0, 1)
        self.assertEqual(Order.objects.count(), 1)

    def test_reject_unknown_ticket_type(self):
        with self.assertRaisesMessage(BusinessError, 'Invalid ticket type'):
            OrderService.create_order(self.customer, [{'ticket_type': -1, 'quantity': 1}])

    def test_reject_items_from_different_events(self):
        other = create_ticket_type(create_show(self.organizer), 'VIP', 300_000, 5)
        lines = [item(self.regular, 1), item(other, 1)]
        with self.assertRaisesMessage(BusinessError, 'same event'):
            OrderService.create_order(self.customer, lines)
        self.assert_inventory(10, 0)

    def test_require_published_event(self):
        for status in (Event.Status.DRAFT, Event.Status.CANCELLED, Event.Status.ENDED):
            with self.subTest(status=status):
                self.event.status = status
                self.event.save()
                with self.assertRaisesMessage(BusinessError, 'not published'):
                    self.book()
        self.assert_inventory(10, 0)

    def test_reject_orders_before_sales_open(self):
        self.event.sale_date = timezone.now() + timedelta(days=1)
        self.event.save()
        with self.assertRaisesMessage(BusinessError, 'not started'):
            self.book()

    def test_reject_orders_after_show_starts(self):
        self.event.start_date = timezone.now() - timedelta(minutes=1)
        self.event.save()
        with self.assertRaisesMessage(BusinessError, 'already started'):
            self.book()

    def test_second_ticket_type_failure_rolls_back_first_reservation(self):
        lines = [item(self.regular, 2), item(self.vip, 6)]
        with self.assertRaises(OutOfStock):
            OrderService.create_order(self.customer, lines, self.coupon.code)
        self.assert_inventory(10, 0)
        self.assertFalse(Order.objects.exists())
        self.assertFalse(OrderItem.objects.exists())

    def test_bad_coupon_rolls_back_stock(self):
        with self.assertRaisesMessage(BusinessError, 'INVALID_COUPON'):
            OrderService.create_order(self.customer, [item(self.regular, 2)], 'UNKNOWN')
        self.assert_inventory(10, 0)
        self.assertFalse(Order.objects.exists())

    def test_inactive_coupon(self):
        self.coupon.is_active = False
        self.coupon.save()
        with self.assertRaisesMessage(BusinessError, 'INVALID_COUPON'):
            self.book()
        self.assert_inventory(10, 0)

    def test_coupon_outside_valid_dates(self):
        for offset in (-3, 1):
            with self.subTest(offset=offset):
                self.coupon.valid_from = timezone.now() + timedelta(days=offset)
                self.coupon.valid_to = self.coupon.valid_from + timedelta(days=1)
                self.coupon.save()
                with self.assertRaisesMessage(BusinessError, 'INVALID_COUPON'):
                    self.book()
        self.assert_inventory(10, 0)

    def test_last_coupon_use_cannot_be_reserved_twice(self):
        self.book()
        with self.assertRaisesMessage(BusinessError, 'INVALID_COUPON'):
            self.book()
        self.assert_inventory(8, 1)
        self.assertEqual(Order.objects.count(), 1)

    def test_new_prices_do_not_change_old_orders(self):
        order = self.book()
        self.regular.price = 125_000
        self.regular.save(update_fields=['price'])
        order.refresh_from_db()
        self.assertEqual(order.items.get().unit_price, 100_000)
        self.assertEqual(order.total_amount, 180_000)
        self.assert_inventory(8, 1)
