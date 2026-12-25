from django.db import transaction

from apps.events.models import Event
from apps.orders.models import Order
from apps.orders.services.order_service import OrderService
from apps.tickets.services.ticket_service import TicketService


class EventService:
    @classmethod
    @transaction.atomic
    def cancel_event(cls, event):
        """Cancel an event, its valid tickets, and any pending holds."""
        event = Event.objects.select_for_update().get(pk=event.pk)
        if event.status != Event.Status.CANCELLED:
            event.status = Event.Status.CANCELLED
            event.save(update_fields=['status'])

        TicketService.cancel_tickets_for_event(event)

        pending_ids = list(
            Order.objects
            .filter(status=Order.Status.PENDING, items__ticket_type__event=event)
            .values_list('pk', flat=True)
            .distinct()
        )
        for order_id in pending_ids:
            OrderService._release(order_id, Order.Status.CANCELLED)

        return event
