from datetime import timedelta

from django.db import connection
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.common.exceptions import OrderUnauthorized
from apps.common.testing import BookingTestCase, item
from apps.orders.models import Coupon, Order
from apps.orders.services.order_service import OrderService
from apps.orders.services.payment_service import PaymentService


class OrdersAndTicketsHardeningTests(BookingTestCase):
    def test_superuser_with_customer_role_can_access_admin_order_and_stats_apis(self):
        legacy_super = self.customer
        legacy_super.is_staff = True
        legacy_super.is_superuser = True
        legacy_super.save(update_fields=['is_staff', 'is_superuser'])

        order = self.book(1)
        PaymentService.pay_order(order, self.customer, Order.PaymentMethod.BANKING)

        client = APIClient()
        client.force_authenticate(user=legacy_super)
        orders_res = client.get('/api/v1/orders/')
        self.assertEqual(orders_res.status_code, 200)
        self.assertEqual(orders_res.data['count'], 1)

        stats_res = client.get('/api/v1/stats/revenue/')
        self.assertEqual(stats_res.status_code, 200)
        self.assertEqual(len(stats_res.data), 1)

    def test_cancel_other_users_order_returns_404_via_api_and_403_in_service(self):
        order = self.book(1)
        client = APIClient()
        client.force_authenticate(user=self.other_customer)
        res = client.post(f'/api/v1/orders/{order.pk}/cancel/')
        self.assertEqual(res.status_code, 404)

        with self.assertRaises(OrderUnauthorized) as ctx:
            OrderService.cancel_order(order, self.other_customer)
        self.assertEqual(ctx.exception.status_code, 403)

        order.expires_at = timezone.now() - timedelta(seconds=1)
        order.save(update_fields=['expires_at'])
        client.force_authenticate(user=self.customer)
        expired_res = client.post(f'/api/v1/orders/{order.pk}/cancel/')
        self.assertEqual(expired_res.status_code, 400)
        self.assertEqual(expired_res.data['detail'], 'ORDER_EXPIRED')

    @override_settings(MAX_PENDING_ORDERS_PER_USER=2)
    def test_max_pending_orders_per_user_is_enforced(self):
        OrderService.create_order(self.customer, [item(self.regular, 1)])
        OrderService.create_order(self.customer, [item(self.regular, 1)])
        client = APIClient()
        client.force_authenticate(user=self.customer)
        res = client.post(
            '/api/v1/orders/',
            {'items': [{'ticket_type': self.regular.pk, 'quantity': 1}]},
            format='json',
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data['detail'], 'TOO_MANY_PENDING_ORDERS')

    def test_coupon_and_ticket_checkin_are_case_insensitive(self):
        client = APIClient()
        client.force_authenticate(user=self.customer)
        create_res = client.post(
            '/api/v1/orders/',
            {'items': [{'ticket_type': self.regular.pk, 'quantity': 1}], 'coupon_code': ' test10 '},
            format='json',
        )
        self.assertEqual(create_res.status_code, 201)
        order_id = create_res.data['id']

        pay_res = client.post(
            f'/api/v1/orders/{order_id}/pay/',
            {'payment_method': 'banking'},
            format='json',
        )
        self.assertEqual(pay_res.status_code, 200)
        code = pay_res.data['tickets_issued'][0]

        client.force_authenticate(user=self.organizer)
        checkin_res = client.post(
            '/api/v1/tickets/check-in/',
            {'code': code.lower()},
            format='json',
        )
        self.assertEqual(checkin_res.status_code, 200)

    def test_batch_release_expired_uses_index_and_releases_multiple_orders(self):
        o1 = OrderService.create_order(self.customer, [item(self.regular, 2)], self.coupon.code)
        o2 = OrderService.create_order(self.other_customer, [item(self.regular, 3)])
        Order.objects.filter(pk__in=[o1.pk, o2.pk]).update(expires_at=timezone.now() - timedelta(seconds=1))

        self.assertEqual(OrderService.release_expired(), 2)
        self.assert_inventory(10, 0)

        with connection.cursor() as cur:
            cur.execute("EXPLAIN QUERY PLAN SELECT id FROM orders_order WHERE status = 'pending' AND expires_at <= '2026-01-01'")
            plan = ' '.join(str(row) for row in cur.fetchall())
        self.assertIn('order_status_expires_idx', plan)

    def test_coupon_serializer_normalizes_uppercase_and_blocks_case_duplicate(self):
        client = APIClient()
        client.force_authenticate(user=self.admin)
        dup = client.post(
            '/api/v1/coupons/',
            {
                'code': 'test10',
                'discount_percent': 15,
                'valid_from': timezone.now().isoformat(),
                'valid_to': (timezone.now() + timedelta(days=2)).isoformat(),
                'max_uses': 10,
            },
            format='json',
        )
        self.assertEqual(dup.status_code, 400)
        self.assertIn('code', dup.data)

        created = client.post(
            '/api/v1/coupons/',
            {
                'code': ' sale25 ',
                'discount_percent': 25,
                'valid_from': timezone.now().isoformat(),
                'valid_to': (timezone.now() + timedelta(days=2)).isoformat(),
                'max_uses': 10,
            },
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(Coupon.objects.get(pk=created.data['id']).code, 'SALE25')
