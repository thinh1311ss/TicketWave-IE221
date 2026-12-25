from django.db.models import Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.common.permissions import is_admin_user
from apps.events.inventory import (
    remaining_after_resize,
    validate_event_capacity,
    validate_ticket_type,
    validate_venue_capacity,
)
from apps.events.models import Artist, Event, TicketType, Venue, http_url_validator


class EventFilterSerializer(serializers.Serializer):
    # SQLite uses signed 64-bit IDs.
    event = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=2**63 - 1,
        help_text='Filter by event ID.',
    )


class EventListQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, help_text='Tìm theo tên sự kiện hoặc địa điểm.')
    city = serializers.CharField(required=False, allow_blank=True, help_text='Lọc theo thành phố của địa điểm.')
    status = serializers.ChoiceField(choices=Event.Status.choices, required=False, help_text='Lọc theo trạng thái sự kiện.')
    start_from = serializers.DateTimeField(required=False, help_text='Lọc sự kiện bắt đầu từ thời điểm này.')
    start_to = serializers.DateTimeField(required=False, help_text='Lọc sự kiện bắt đầu trước hoặc tại thời điểm này.')


class VenueSerializer(serializers.ModelSerializer):
    capacity = serializers.IntegerField(min_value=1)

    class Meta:
        model = Venue
        fields = ('id', 'name', 'address', 'city', 'capacity')

    def validate_capacity(self, value):
        validate_venue_capacity(self.instance, value)
        return value


class ArtistSerializer(serializers.ModelSerializer):
    avatar = serializers.URLField(
        required=False, allow_blank=True, max_length=255, validators=[http_url_validator]
    )

    class Meta:
        model = Artist
        fields = ('id', 'name', 'bio', 'avatar')


class TicketTypeSerializer(serializers.ModelSerializer):
    total_quantity = serializers.IntegerField(min_value=1)

    class Meta:
        model = TicketType
        fields = ('id', 'name', 'event', 'price', 'remaining_quantity', 'total_quantity')
        read_only_fields = ('remaining_quantity',)

    def validate_price(self, value):
        if value <= 0:
            raise serializers.ValidationError('The ticket price must be greater than zero.')
        return value

    def validate_event(self, event):
        user = self.context['request'].user
        if not is_admin_user(user) and user.id != event.organizer_id:
            raise PermissionDenied('You do not manage this event.')
        return event

    def validate(self, attrs):
        # Price and name changes do not affect stock.
        if 'event' not in attrs and 'total_quantity' not in attrs:
            return attrs

        if self.instance is None:
            event = attrs['event']
            new_total = attrs['total_quantity']
        else:
            event = attrs.get('event', self.instance.event)
            new_total = attrs.get('total_quantity', self.instance.total_quantity)

        validate_ticket_type(event, self.instance, new_total)
        if 'total_quantity' in attrs:
            attrs['remaining_quantity'] = remaining_after_resize(self.instance, new_total)
        return attrs

    def update(self, instance, validated_data):
        # Avoid overwriting stock with a stale value.
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=validated_data.keys())
        return instance


class EventSerializer(serializers.ModelSerializer):
    artists = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Artist.objects.all(), required=False
    )
    poster = serializers.URLField(
        required=False, allow_blank=True, max_length=255, validators=[http_url_validator]
    )
    ticket_types = TicketTypeSerializer(many=True, read_only=True)

    class Meta:
        model = Event
        fields = (
            'id', 'organizer', 'venue', 'artists', 'title', 'description',
            'poster', 'start_date', 'sale_date', 'status', 'ticket_types',
        )
        read_only_fields = ('organizer',)

    def validate(self, attrs):
        start = attrs.get('start_date', getattr(self.instance, 'start_date', None))
        sale = attrs.get('sale_date', getattr(self.instance, 'sale_date', None))
        if start and sale and start <= sale:
            raise serializers.ValidationError('The sale date must be before the event starts.')

        new_status = attrs.get('status', getattr(self.instance, 'status', Event.Status.DRAFT))
        if self.instance is not None:
            old_status = self.instance.status
            if new_status not in Event.VALID_TRANSITIONS.get(old_status, set()):
                raise serializers.ValidationError(
                    {'status': f'Cannot transition event status from {old_status} to {new_status}.'}
                )
            if old_status != Event.Status.PUBLISHED and new_status == Event.Status.PUBLISHED:
                if start and start <= timezone.now():
                    raise serializers.ValidationError({'start_date': 'Published events must start in the future.'})
                if not self.instance.ticket_types.exists():
                    raise serializers.ValidationError({'status': 'Cannot publish an event without ticket types.'})
        elif new_status == Event.Status.PUBLISHED and start and start <= timezone.now():
            raise serializers.ValidationError({'start_date': 'Published events must start in the future.'})

        if self.instance and 'venue' in attrs:
            ticket_types = self.instance.ticket_types
            total = ticket_types.aggregate(total=Sum('total_quantity'))['total'] or 0
            validate_event_capacity(attrs['venue'], total)
        return attrs
