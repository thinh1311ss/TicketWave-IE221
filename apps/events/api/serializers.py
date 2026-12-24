from django.db.models import Sum
from rest_framework import serializers

from apps.events.inventory import (
    remaining_after_resize,
    validate_event_capacity,
    validate_ticket_type,
    validate_venue_capacity,
)
from apps.events.models import Artist, Event, TicketType, Venue
from apps.users.models import User


class EventFilterSerializer(serializers.Serializer):
    # SQLite uses signed 64-bit IDs.
    event = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=2**63 - 1,
        help_text='Filter by event ID.',
    )


class VenueSerializer(serializers.ModelSerializer):
    class Meta:
        model = Venue
        fields = ('id', 'name', 'address', 'city', 'capacity')

    def validate_capacity(self, value):
        validate_venue_capacity(self.instance, value)
        return value


class ArtistSerializer(serializers.ModelSerializer):
    class Meta:
        model = Artist
        fields = ('id', 'name', 'bio', 'avatar')


class TicketTypeSerializer(serializers.ModelSerializer):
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
        if user.role != User.Role.ADMIN and user.id != event.organizer_id:
            raise serializers.ValidationError('You do not manage this event.')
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

        if self.instance and 'venue' in attrs:
            ticket_types = self.instance.ticket_types
            total = ticket_types.aggregate(total=Sum('total_quantity'))['total'] or 0
            validate_event_capacity(attrs['venue'], total)
        return attrs
