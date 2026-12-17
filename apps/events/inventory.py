"""Shared ticket inventory rules."""

from django.core.exceptions import ValidationError
from django.db.models import Sum


def validate_venue_capacity(venue, capacity):
    """Check each event against the new venue capacity."""
    if venue is None or venue.pk is None:
        return

    events = venue.events.annotate(ticket_count=Sum('ticket_types__total_quantity'))
    too_large = events.filter(ticket_count__gt=capacity).first()
    if too_large:
        raise ValidationError(
            f'"{too_large.title}" already has {too_large.ticket_count} tickets. '
            'The venue must accommodate all allocated tickets.'
        )


def validate_event_capacity(venue, ticket_count):
    """Check the combined allocation of all ticket types."""
    if ticket_count > venue.capacity:
        raise ValidationError(
            f'The {ticket_count} tickets exceed the venue capacity of {venue.capacity}.'
        )


def validate_ticket_type(event, ticket_type, new_total):
    """Check the event assignment and proposed ticket allocation."""
    other_types = event.ticket_types.all()
    if ticket_type is not None and ticket_type.pk is not None:
        if event.pk != ticket_type.event_id and ticket_type.order_items.exists():
            raise ValidationError('A ticket type used in an order cannot move to another event.')
        other_types = other_types.exclude(pk=ticket_type.pk)

    other_total = other_types.aggregate(total=Sum('total_quantity'))['total'] or 0
    validate_event_capacity(event.venue, other_total + new_total)


def remaining_after_resize(ticket_type, new_total):
    """Preserve sold and held tickets when resizing a ticket type."""
    if ticket_type is None or ticket_type.pk is None:
        return new_total

    reserved = ticket_type.total_quantity - ticket_type.remaining_quantity
    if new_total < reserved:
        raise ValidationError(f'{reserved} tickets are already sold or on hold.')
    return new_total - reserved
