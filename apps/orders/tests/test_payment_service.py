from datetime import timedelta
from unittest.mock import patch

from django.db import IntegrityError
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessError
from apps.common.testing import BookingTestCase, item
from apps.events.models import Event
from apps.orders.models import Order
from apps.orders.services.order_service import OrderService
from apps.orders.services.payment_service import PaymentService
from apps.tickets.models import Ticket
from apps.tickets.services.ticket_service import TicketService


class PaymentServiceTests(BookingTestCase):
    def pay(self, order):
        return PaymentService.pay_order(order, self.customer, Order.PaymentMethod.BANKING)

    def test_pay_for_multiple_ticket_types(self):
        lines = [item(self.regular, 2), item(self.vip, 1)]
        order = OrderService.create_order(self.customer, lines, 'TEST10')
        paid, tickets = self.pay(order)
        self.assertEqual(paid.status, Order.Status.PAID)
        self.assertEqual(paid.total_amount, 405_000)
        self.assertEqual(paid.payment_method, 'banking')
        self.assertTrue(paid.transaction_code.startswith('BANKING-'))
        self.assertIsNotNone(paid.paid_at)
        self.assertEqual(len(tickets), 3)
        self.assert_inventory(8, 1)

    def test_reject_second_payment_even_with_a_stale_order(self):
        order = self.book()
        paid, _ = self.pay(order)
        with self.assertRaisesMessage(BusinessError, 'ORDER_NOT_PAYABLE'):
            self.pay(order)
        order.refresh_from_db()
        self.assertEqual(order.transaction_code, paid.transaction_code)
        self.assertEqual(Ticket.objects.count(), 2)

    def test_reject_unknown_payment_method(self):
        order = self.book()
        with self.assertRaisesMessage(BusinessError, 'INVALID_PAYMENT_METHOD'):
            PaymentService.pay_order(order, self.customer, 'unknown')
        self.assertFalse(Ticket.objects.exists())
        self.assert_inventory(8, 1)

    def test_another_customer_cannot_pay(self):
        order = self.book()
        with self.assertRaises(PermissionDenied):
            PaymentService.pay_order(order, self.other_customer, 'banking')
        self.assertFalse(Ticket.objects.exists())

    def test_cancelled_order_cannot_be_paid(self):
        order = self.book()
        OrderService.cancel_order(order, self.customer)
        with self.assertRaisesMessage(BusinessError, 'ORDER_NOT_PAYABLE'):
            self.pay(order)
        self.assert_inventory(10, 0)
        self.assertFalse(Ticket.objects.exists())

    def test_paid_order_cannot_be_cancelled(self):
        order = self.book()
        self.pay(order)
        with self.assertRaisesMessage(BusinessError, 'CANCEL_FAILED'):
            OrderService.cancel_order(order, self.customer)
        self.assert_inventory(8, 1)
        self.assertEqual(Ticket.objects.count(), 2)

    def test_expired_order_is_released_on_payment(self):
        order = self.book()
        with patch('django.utils.timezone.now', return_value=order.expires_at):
            with self.assertRaisesMessage(BusinessError, 'ORDER_EXPIRED'):
                self.pay(order)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assert_inventory(10, 0)
        self.assertFalse(Ticket.objects.exists())

    def test_cancelled_event_returns_stock_and_coupon_without_issuing_tickets(self):
        order = self.book()
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        with self.assertRaisesMessage(BusinessError, 'EVENT_CANCELLED'):
            self.pay(order)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertIsNone(order.paid_at)
        self.assertFalse(Ticket.objects.exists())
        self.assert_inventory(10, 0)

    def test_event_starts_during_hold(self):
        order = self.book()
        self.event.start_date = timezone.now() - timedelta(seconds=1)
        self.event.save()
        with self.assertRaisesMessage(BusinessError, 'EVENT_NOT_AVAILABLE'):
            self.pay(order)
        self.assert_inventory(10, 0)
        self.assertFalse(Ticket.objects.exists())

    def test_issue_failure_rolls_back_payment(self):
        order = self.book()
        with patch.object(TicketService, 'issue_tickets_for_order', side_effect=IntegrityError):
            with self.assertRaises(IntegrityError):
                self.pay(order)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertIsNone(order.paid_at)
        self.assertEqual(order.transaction_code, '')
        self.assertFalse(Ticket.objects.exists())
        self.assert_inventory(8, 1)
