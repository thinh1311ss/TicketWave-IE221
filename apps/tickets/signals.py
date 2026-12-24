from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.events.models import Event
from apps.tickets.services.ticket_service import TicketService


@receiver(post_save, sender=Event)
def cancel_tickets_when_event_cancelled(sender, instance, **kwargs):
    """Cancel valid tickets whenever an event is marked cancelled."""
    if instance.status == Event.Status.CANCELLED:
        TicketService.cancel_tickets_for_event(instance)
