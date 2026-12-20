from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.events.models import Event, TicketType, Venue
from apps.orders.models import Coupon
from apps.orders.services.order_service import OrderService
from apps.users.models import User


def create_show(organizer):
    venue = Venue.objects.create(
        name='Nhà hát Ánh Trăng', address='12 đường Hoa Mai', city='Hà Nội', capacity=20
    )
    now = timezone.now()
    return Event.objects.create(
        title='Đêm nhạc mùa thu', organizer=organizer, venue=venue,
        sale_date=now - timedelta(days=1), start_date=now + timedelta(days=7),
        status=Event.Status.PUBLISHED,
    )


def create_ticket_type(event, name, price, quantity):
    return TicketType.objects.create(
        event=event, name=name, price=price,
        total_quantity=quantity, remaining_quantity=quantity,
    )


def item(ticket_type, quantity):
    return {'ticket_type': ticket_type.pk, 'quantity': quantity}


class BookingTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user(username='buyer')
        cls.other_customer = User.objects.create_user(username='other_buyer')
        cls.organizer = User.objects.create_user(
            username='organizer', role=User.Role.ORGANIZER
        )
        cls.admin = User.objects.create_user(username='admin', role=User.Role.ADMIN)
        cls.event = create_show(cls.organizer)
        cls.regular = create_ticket_type(cls.event, 'Phổ thông', 100_000, 10)
        cls.vip = create_ticket_type(cls.event, 'VIP', 250_000, 5)
        now = timezone.now()
        cls.coupon = Coupon.objects.create(
            code='TEST10', discount_percent=10, max_uses=1,
            valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1),
        )

    def book(self, quantity=2):
        return OrderService.create_order(
            self.customer, [item(self.regular, quantity)], self.coupon.code
        )

    def assert_inventory(self, remaining, coupon_uses):
        self.regular.refresh_from_db()
        self.coupon.refresh_from_db()
        self.assertEqual(self.regular.remaining_quantity, remaining)
        self.assertEqual(self.coupon.used_count, coupon_uses)
