from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessError
from apps.common.testing import BookingTestCase
from apps.events.models import Event
from apps.orders.models import Order
from apps.orders.services.payment_service import PaymentService
from apps.tickets.models import Ticket
from apps.tickets.services.ticket_service import TicketService
from apps.users.models import User


class TicketServiceTests(BookingTestCase):
    def setUp(self):
        self.order, self.tickets = PaymentService.pay_order(self.book(), self.customer, 'banking')
        self.ticket = self.tickets[0]

    def test_issue_one_unique_code_per_ticket(self):
        self.assertEqual(len(self.tickets), 2)
        self.assertNotEqual(self.tickets[0].code, self.tickets[1].code)
        for ticket in self.tickets:
            self.assertRegex(ticket.code, r'^TK[0-9A-F]{10}$')
            self.assertEqual(ticket.status, Ticket.Status.VALID)
            self.assertEqual(ticket.order_item.order_id, self.order.pk)
            self.assertIsNone(ticket.checked_in_at)

    def test_organizer_can_check_in_a_ticket(self):
        used = TicketService.check_in(self.ticket.code, self.organizer)
        self.assertEqual(used.status, Ticket.Status.USED)
        self.assertEqual(used.checked_in_by, self.organizer)
        self.assertIsNotNone(used.checked_in_at)
        self.assertEqual(Ticket.objects.filter(status=Ticket.Status.VALID).count(), 1)

    def test_admin_can_check_in_a_ticket(self):
        used = TicketService.check_in(self.ticket.code, self.admin)
        self.assertEqual(used.checked_in_by, self.admin)

    def test_second_scan_preserves_original_check_in(self):
        first = TicketService.check_in(self.ticket.code, self.organizer)
        with self.assertRaisesMessage(BusinessError, 'TICKET_ALREADY_USED'):
            TicketService.check_in(self.ticket.code, self.admin)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.checked_in_at, first.checked_in_at)
        self.assertEqual(self.ticket.checked_in_by, self.organizer)

    def test_other_organizer_cannot_check_in_a_ticket(self):
        outsider = User.objects.create_user(username='other_org', role=User.Role.ORGANIZER)
        with self.assertRaises(PermissionDenied):
            TicketService.check_in(self.ticket.code, outsider)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.VALID)

    def test_customer_cannot_check_in_their_own_ticket(self):
        with self.assertRaises(PermissionDenied):
            TicketService.check_in(self.ticket.code, self.customer)

    def test_unknown_ticket(self):
        with self.assertRaisesMessage(BusinessError, 'TICKET_NOT_FOUND'):
            TicketService.check_in('MISSING', self.organizer)

    def test_unpaid_order_cannot_be_checked_in(self):
        self.order.status = Order.Status.PENDING
        self.order.save(update_fields=['status'])
        with self.assertRaisesMessage(BusinessError, 'ORDER_NOT_PAID'):
            TicketService.check_in(self.ticket.code, self.organizer)

    def test_cancelled_event_refuses_check_in(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save(update_fields=['status'])
        with self.assertRaisesMessage(BusinessError, 'EVENT_CANCELLED'):
            TicketService.check_in(self.ticket.code, self.organizer)
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.checked_in_at)
