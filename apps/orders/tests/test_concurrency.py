from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.db import OperationalError, connections
from django.test import TransactionTestCase

from apps.common.exceptions import OutOfStock
from apps.common.testing import create_show, create_ticket_type, item
from apps.orders.models import Order
from apps.orders.services.order_service import OrderService
from apps.users.models import User


class ConcurrentBookingTests(TransactionTestCase):
    def setUp(self):
        organizer = User.objects.create_user(username='host', role=User.Role.ORGANIZER)
        self.last_ticket = create_ticket_type(create_show(organizer), 'VIP', 250_000, 1)
        self.buyer = User.objects.create_user(username='first')
        self.lines = [item(self.last_ticket, 1)]

    def test_two_customers_compete_for_the_last_ticket(self):
        second_buyer = User.objects.create_user(username='second')
        start = Barrier(2, timeout=5)

        def reserve(user):
            try:
                start.wait()
                OrderService.create_order(user, self.lines)
                return 'reserved'
            except OutOfStock:
                return 'sold_out'
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(reserve, [self.buyer, second_buyer]))

        self.assertCountEqual(results, ['reserved', 'sold_out'])
        self.last_ticket.refresh_from_db()
        self.assertEqual(self.last_ticket.remaining_quantity, 0)
        self.assertEqual(Order.objects.count(), 1)

    def test_lock_retries_are_bounded(self):
        locked = OperationalError('database is locked')
        with patch.object(OrderService, '_create_order_atomic', side_effect=locked) as reserve:
            with self.assertRaises(OperationalError):
                OrderService.create_order(self.buyer, self.lines)
        self.assertEqual(reserve.call_count, 3)
        self.assertFalse(Order.objects.exists())

    def test_other_database_errors_are_not_retried(self):
        error = OperationalError('no such table')
        with patch.object(OrderService, '_create_order_atomic', side_effect=error) as reserve:
            with self.assertRaises(OperationalError):
                OrderService.create_order(self.buyer, self.lines)
        self.assertEqual(reserve.call_count, 1)
