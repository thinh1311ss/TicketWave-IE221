from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets

from apps.common.permissions import IsOrganizerOrReadOnly, IsAdminOrReadOnly, IsOwnerOrAdminOrReadOnly
from apps.events.models import Artist, Event, TicketType, Venue
from apps.orders.api.mixins import RefreshHoldsMixin
from apps.users.models import User
from .serializers import (
    ArtistSerializer, EventFilterSerializer, EventSerializer, TicketTypeSerializer, VenueSerializer,
)

ROLE = User.Role


def visible_events_filter(user, prefix=''):
    """Limit event visibility by role and ownership."""
    published = Q(**{f'{prefix}status': Event.Status.PUBLISHED})
    if user.is_authenticated and user.role == ROLE.ADMIN:
        return Q()
    if user.is_authenticated and user.role == ROLE.ORGANIZER:
        return published | Q(**{f'{prefix}organizer': user})
    return published


class InventoryViewSet(viewsets.ModelViewSet):
    """Check capacity and save changes in one transaction."""

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        # PATCH uses this transaction too.
        return super().update(request, *args, **kwargs)


class VenueViewSet(InventoryViewSet):
    queryset = Venue.objects.all().order_by('name')
    serializer_class = VenueSerializer
    permission_classes = [IsAdminOrReadOnly]


class ArtistViewSet(viewsets.ModelViewSet):
    queryset = Artist.objects.all().order_by('name')
    serializer_class = ArtistSerializer
    permission_classes = [IsAdminOrReadOnly]


class EventViewSet(RefreshHoldsMixin, InventoryViewSet):
    serializer_class = EventSerializer
    permission_classes = [IsOrganizerOrReadOnly, IsOwnerOrAdminOrReadOnly]

    def get_queryset(self):
        return (
            Event.objects
            .filter(visible_events_filter(self.request.user))
            .select_related('venue', 'organizer')
            .prefetch_related('artists', 'ticket_types')
            .order_by('start_date')
        )

    def perform_create(self, serializer):
        serializer.save(organizer=self.request.user)


@extend_schema_view(list=extend_schema(parameters=[EventFilterSerializer]))
class TicketTypeViewSet(RefreshHoldsMixin, InventoryViewSet):
    serializer_class = TicketTypeSerializer
    permission_classes = [IsOwnerOrAdminOrReadOnly, IsOrganizerOrReadOnly]

    def get_queryset(self):
        qs = (
            TicketType.objects
            .filter(visible_events_filter(self.request.user, prefix='event__'))
            .select_related('event')
            .order_by('id')
        )

        filters = EventFilterSerializer(data=self.request.query_params.dict())
        filters.is_valid(raise_exception=True)
        event_id = filters.validated_data.get('event')
        if event_id is not None:
            qs = qs.filter(event_id=event_id)
        return qs
