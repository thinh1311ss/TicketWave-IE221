from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessError
from apps.common.permissions import is_admin_user
from apps.events.models import Event
from apps.orders.models import Order
from apps.tickets.models import Ticket


class TicketService:
    @classmethod
    def issue_tickets_for_order(cls, order):
        """Issue a separate ticket for each unit purchased."""
        tickets = []
        for item in order.items.all():
            for _ in range(item.quantity):
                tickets.append(Ticket(order_item=item))
        return Ticket.objects.bulk_create(tickets)

    @classmethod
    def cancel_tickets_for_event(cls, event):
        """Mark all remaining valid tickets for a cancelled event as cancelled."""
        return Ticket.objects.filter(
            order_item__ticket_type__event=event,
            status=Ticket.Status.VALID,
        ).update(status=Ticket.Status.CANCELLED)

    @classmethod
    @transaction.atomic
    def check_in(cls, ticket_code, staff_user):
        """Mark a valid ticket as used exactly once."""
        ticket = (
            Ticket.objects
            .select_related(
                'order_item__order',
                'order_item__ticket_type__event',
                'checked_in_by',
            )
            .filter(code=ticket_code)
            .first()
        )
        if not ticket:
            raise BusinessError('TICKET_NOT_FOUND')

        event = ticket.order_item.ticket_type.event
        if not is_admin_user(staff_user) and event.organizer_id != staff_user.id:
            raise PermissionDenied('You do not have permission to check in tickets for this event.')

        if ticket.order_item.order.status != Order.Status.PAID:
            raise BusinessError('ORDER_NOT_PAID')

        if event.status == Event.Status.CANCELLED:
            raise BusinessError('EVENT_CANCELLED')

        if ticket.status == Ticket.Status.CANCELLED:
            raise BusinessError('TICKET_CANCELLED')

        now = timezone.now()
        updated = Ticket.objects.filter(
            pk=ticket.pk,
            status=Ticket.Status.VALID,
        ).update(
            status=Ticket.Status.USED,
            checked_in_at=now,
            checked_in_by=staff_user,
        )
        if not updated:
            raise BusinessError('TICKET_ALREADY_USED')

        ticket.refresh_from_db()
        return ticket
