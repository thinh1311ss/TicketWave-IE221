from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Sum
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.events.models import Artist, Event, TicketType, Venue
from apps.orders.models import Coupon, Order, OrderItem
from apps.tickets.models import Ticket
from apps.users.models import User


def run_seed():
    output = StringIO()
    call_command('seed_data', stdout=output)
    return output.getvalue()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class DemoDataTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.logins = run_seed()

    def test_demo_users_can_sign_in_with_the_generated_passwords(self):
        self.assertEqual(User.objects.filter(role=User.Role.ADMIN).count(), 1)
        self.assertEqual(User.objects.filter(role=User.Role.ORGANIZER).count(), 3)
        self.assertEqual(User.objects.filter(role=User.Role.CUSTOMER).count(), 10)
        admin = User.objects.get(username='tw_admin')
        self.assertTrue(admin.is_staff and admin.is_superuser)
        logins = [line.split() for line in self.logins.splitlines() if line.startswith('tw_')]
        self.assertEqual(len(logins), 14)
        for username, password in logins:
            account = User.objects.get(username=username)
            self.assertTrue(account.check_password(password))

    def test_event_catalog(self):
        self.assertEqual(Venue.objects.count(), 5)
        self.assertEqual(Artist.objects.count(), 15)
        self.assertEqual(Event.objects.count(), 10)
        self.assertEqual(TicketType.objects.count(), 30)
        self.assertEqual(Coupon.objects.count(), 5)
        now = timezone.now()
        open_sales = Event.objects.filter(
            status=Event.Status.PUBLISHED, sale_date__lte=now, start_date__gt=now
        )
        self.assertEqual(open_sales.count(), 6)
        for event in Event.objects.all():
            self.assertTrue(event.artists.exists())
            self.assertLess(event.sale_date, event.start_date)
            total = event.ticket_types.aggregate(total=Sum('total_quantity'))['total']
            self.assertLessEqual(total, event.venue.capacity)

    def test_demo_order_states_and_revenue(self):
        self.assertEqual(Order.objects.count(), 20)
        paid = Order.objects.filter(status=Order.Status.PAID)
        self.assertEqual(paid.count(), 12)
        self.assertEqual(paid.aggregate(total=Sum('total_amount'))['total'], 3_294_000)
        self.assertEqual(Order.objects.filter(status=Order.Status.CANCELLED).count(), 3)
        self.assertEqual(Order.objects.filter(status=Order.Status.EXPIRED).count(), 3)
        self.assertEqual(Order.objects.filter(status=Order.Status.PENDING).count(), 2)
        self.assertEqual(Ticket.objects.count(), 24)
        self.assertEqual(Ticket.objects.filter(status=Ticket.Status.USED).count(), 6)
        self.assertFalse(Ticket.objects.exclude(order_item__order__status=Order.Status.PAID).exists())

    def test_inventory_and_coupon_counts_match_live_orders(self):
        active = [Order.Status.PENDING, Order.Status.PAID]
        for ticket_type in TicketType.objects.all():
            items = OrderItem.objects.filter(ticket_type=ticket_type, order__status__in=active)
            booked = items.aggregate(total=Sum('quantity'))['total'] or 0
            self.assertEqual(ticket_type.remaining_quantity, ticket_type.total_quantity - booked)
        for coupon in Coupon.objects.all():
            self.assertEqual(coupon.used_count, coupon.orders.filter(status__in=active).count())

    def test_rerun_preserves_demo_edits_and_does_not_reprint_passwords(self):
        customer = User.objects.get(username='tw_customer01')
        customer.first_name = 'Mai'
        customer.save()
        before = list(Ticket.objects.order_by('pk').values_list('code', flat=True))
        output = run_seed()
        customer.refresh_from_db()
        self.assertEqual(customer.first_name, 'Mai')
        self.assertNotIn('tw_admin', output)
        self.assertEqual(Event.objects.count(), 10)
        self.assertEqual(Order.objects.count(), 20)
        self.assertEqual(list(Ticket.objects.order_by('pk').values_list('code', flat=True)), before)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class SeedCollisionTests(TestCase):
    def test_username_collision_rolls_back_new_records(self):
        original = User.objects.create_user(username='tw_org02')
        with self.assertRaises(CommandError):
            run_seed()
        self.assertEqual(User.objects.get(), original)
        self.assertFalse(Event.objects.exists())

    def test_coupon_collision_preserves_existing_code(self):
        now = timezone.now()
        original = Coupon.objects.create(
            code='TEST10', discount_percent=7, valid_from=now, valid_to=now, max_uses=8
        )
        with self.assertRaises(CommandError):
            run_seed()
        self.assertEqual(Coupon.objects.get(), original)
        self.assertEqual(Coupon.objects.get().discount_percent, 7)
        self.assertFalse(User.objects.exists())
