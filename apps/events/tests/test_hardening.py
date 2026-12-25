from datetime import timedelta

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.common.testing import create_show, create_ticket_type
from apps.events.admin import TicketTypeAdmin
from apps.events.models import Event, TicketType, Venue
from apps.orders.models import Coupon, Order
from apps.orders.services.order_service import OrderService
from apps.orders.services.payment_service import PaymentService
from apps.tickets.models import Ticket
from apps.users.models import User


class EventsHardeningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = User.objects.create_user(
            username='ev_org', password='StrongPassword123!', role=User.Role.ORGANIZER
        )
        cls.other_org = User.objects.create_user(
            username='ev_org2', password='StrongPassword123!', role=User.Role.ORGANIZER
        )
        cls.superuser = User.objects.create_user(
            username='ev_sup',
            password='StrongPassword123!',
            role=User.Role.CUSTOMER,
            is_staff=True,
            is_superuser=True,
        )
        cls.customer = User.objects.create_user(
            username='ev_cust', password='StrongPassword123!', role=User.Role.CUSTOMER
        )
        cls.venue = Venue.objects.create(
            name='Nhà hát Lớn', address='1 Tràng Tiền', city='Hà Nội', capacity=100
        )

    def test_cancelling_event_via_api_releases_pending_orders_and_cancels_valid_tickets(self):
        event = create_show(self.organizer)
        tt = create_ticket_type(event, 'GA', 100_000, 10)
        now = timezone.now()
        coupon = Coupon.objects.create(
            code='EV_COUPON',
            discount_percent=10,
            valid_from=now - timedelta(days=1),
            valid_to=now + timedelta(days=1),
            max_uses=5,
        )
        paid_order = OrderService.create_order(
            self.customer, [{'ticket_type': tt.pk, 'quantity': 2}], coupon.code
        )
        _, tickets = PaymentService.pay_order(paid_order, self.customer, Order.PaymentMethod.BANKING)
        pending_order = OrderService.create_order(
            self.customer, [{'ticket_type': tt.pk, 'quantity': 3}], coupon.code
        )

        client = APIClient()
        client.force_authenticate(user=self.organizer)
        res = client.patch(f'/api/v1/events/{event.pk}/', {'status': Event.Status.CANCELLED}, format='json')
        self.assertEqual(res.status_code, 200)

        pending_order.refresh_from_db()
        tt.refresh_from_db()
        coupon.refresh_from_db()
        for t in tickets:
            t.refresh_from_db()
            self.assertEqual(t.status, Ticket.Status.CANCELLED)
        self.assertEqual(pending_order.status, Order.Status.CANCELLED)
        self.assertEqual(tt.remaining_quantity, 8)
        self.assertEqual(coupon.used_count, 1)

        # Cannot revert Cancelled event back to Published.
        revert = client.patch(f'/api/v1/events/{event.pk}/', {'status': Event.Status.PUBLISHED}, format='json')
        self.assertEqual(revert.status_code, 400)

    def test_cannot_publish_past_event_or_draft_without_ticket_types(self):
        client = APIClient()
        client.force_authenticate(user=self.organizer)
        now = timezone.now()

        past = client.post(
            '/api/v1/events/',
            {
                'venue': self.venue.pk,
                'title': 'Past Show',
                'sale_date': (now - timedelta(days=2)).isoformat(),
                'start_date': (now - timedelta(hours=1)).isoformat(),
                'status': Event.Status.PUBLISHED,
            },
            format='json',
        )
        self.assertEqual(past.status_code, 400)

        draft = client.post(
            '/api/v1/events/',
            {
                'venue': self.venue.pk,
                'title': 'Draft Show',
                'sale_date': (now - timedelta(days=1)).isoformat(),
                'start_date': (now + timedelta(days=3)).isoformat(),
                'status': Event.Status.DRAFT,
            },
            format='json',
        )
        self.assertEqual(draft.status_code, 201)
        pub = client.patch(f"/api/v1/events/{draft.data['id']}/", {'status': Event.Status.PUBLISHED}, format='json')
        self.assertEqual(pub.status_code, 400)

    def test_poster_and_avatar_reject_javascript_urls(self):
        client = APIClient()
        client.force_authenticate(user=self.superuser)
        res = client.post(
            '/api/v1/artists/',
            {'name': 'XSS Artist', 'avatar': 'javascript:alert(1)'},
            format='json',
        )
        self.assertEqual(res.status_code, 400)

        ev = create_show(self.organizer)
        res_ev = client.patch(
            f'/api/v1/events/{ev.pk}/',
            {'poster': 'javascript:alert(1)'},
            format='json',
        )
        self.assertEqual(res_ev.status_code, 400)

    def test_zero_capacity_and_zero_total_quantity_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Venue.objects.create(name='Zero', address='A', city='C', capacity=0)

        ev = create_show(self.organizer)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TicketType.objects.create(
                    event=ev, name='Zero', price=10000, total_quantity=0, remaining_quantity=0
                )

    def test_ticket_type_for_other_organizer_returns_403_and_superuser_allowed(self):
        ev = create_show(self.organizer)
        client = APIClient()
        client.force_authenticate(user=self.other_org)
        res = client.post(
            '/api/v1/ticket-types/',
            {'event': ev.pk, 'name': 'VIP', 'price': 200000, 'total_quantity': 5},
            format='json',
        )
        self.assertEqual(res.status_code, 403)

        client.force_authenticate(user=self.superuser)
        ok = client.post(
            '/api/v1/ticket-types/',
            {'event': ev.pk, 'name': 'VIP', 'price': 200000, 'total_quantity': 5},
            format='json',
        )
        self.assertEqual(ok.status_code, 201)

    def test_ticket_quantity_form_does_not_mutate_instance_on_error(self):
        ev = create_show(self.organizer)
        tt = create_ticket_type(ev, 'GA', 100_000, 10)
        tt.remaining_quantity = 8
        tt.save(update_fields=['remaining_quantity'])

        req = RequestFactory().get('/admin/')
        req.user = self.superuser
        form_cls = TicketTypeAdmin(TicketType, admin.site).get_form(req)
        form = form_cls(
            instance=tt,
            data={'event': ev.pk, 'name': 'GA', 'price': 100_000, 'total_quantity': 5000},
        )
        self.assertFalse(form.is_valid())
        self.assertEqual(tt.remaining_quantity, 8)

    def test_events_list_supports_pagination_search_and_city_filter(self):
        ev = create_show(self.organizer)
        res = APIClient().get('/api/v1/events/?search=mùa thu&city=hà nội')
        self.assertEqual(res.status_code, 200)
        self.assertIn('results', res.data)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['id'], ev.pk)

    def test_event_clean_and_admin_require_ticket_types_when_published(self):
        now = timezone.now()
        draft = Event.objects.create(
            organizer=self.organizer,
            venue=self.venue,
            title='Draft Admin Event',
            sale_date=now - timedelta(days=1),
            start_date=now + timedelta(days=5),
            status=Event.Status.DRAFT,
        )
        draft.status = Event.Status.PUBLISHED
        with self.assertRaises(ValidationError) as ctx:
            draft.full_clean()
        self.assertIn('status', ctx.exception.message_dict)

        draft.refresh_from_db()
        admin_client = Client()
        admin_client.force_login(self.superuser)
        change_url = reverse('admin:events_event_change', args=[draft.pk])
        base_payload = {
            'organizer': self.organizer.pk,
            'venue': self.venue.pk,
            'title': draft.title,
            'description': '',
            'poster': '',
            'sale_date_0': draft.sale_date.astimezone(timezone.get_current_timezone()).strftime('%Y-%m-%d'),
            'sale_date_1': draft.sale_date.astimezone(timezone.get_current_timezone()).strftime('%H:%M:%S'),
            'start_date_0': draft.start_date.astimezone(timezone.get_current_timezone()).strftime('%Y-%m-%d'),
            'start_date_1': draft.start_date.astimezone(timezone.get_current_timezone()).strftime('%H:%M:%S'),
            'status': Event.Status.PUBLISHED,
            'ticket_types-TOTAL_FORMS': '1',
            'ticket_types-INITIAL_FORMS': '0',
            'ticket_types-MIN_NUM_FORMS': '0',
            'ticket_types-MAX_NUM_FORMS': '1000',
        }
        blocked = admin_client.post(change_url, base_payload)
        self.assertEqual(blocked.status_code, 200)
        draft.refresh_from_db()
        self.assertEqual(draft.status, Event.Status.DRAFT)
        self.assertContains(blocked, 'Cannot publish an event without ticket types.')

        with_inline = {
            **base_payload,
            'ticket_types-0-name': 'GA',
            'ticket_types-0-price': '100000',
            'ticket_types-0-total_quantity': '10',
        }
        allowed = admin_client.post(change_url, with_inline)
        self.assertEqual(allowed.status_code, 302)
        draft.refresh_from_db()
        self.assertEqual(draft.status, Event.Status.PUBLISHED)
        self.assertEqual(draft.ticket_types.count(), 1)

        tt = draft.ticket_types.get()
        delete_last = {
            **base_payload,
            'ticket_types-INITIAL_FORMS': '1',
            'ticket_types-0-id': str(tt.pk),
            'ticket_types-0-event': str(draft.pk),
            'ticket_types-0-name': tt.name,
            'ticket_types-0-price': str(int(tt.price)),
            'ticket_types-0-total_quantity': str(tt.total_quantity),
            'ticket_types-0-DELETE': 'on',
        }
        del_blocked = admin_client.post(change_url, delete_last)
        self.assertEqual(del_blocked.status_code, 200)
        self.assertEqual(draft.ticket_types.count(), 1)
        self.assertContains(del_blocked, 'Cannot publish an event without ticket types.')

        add_url = reverse('admin:events_event_add')
        add_blocked = admin_client.post(add_url, {**base_payload, 'title': 'Empty Published'})
        self.assertEqual(add_blocked.status_code, 200)
        self.assertFalse(Event.objects.filter(title='Empty Published').exists())
        self.assertContains(add_blocked, 'Cannot publish an event without ticket types.')
