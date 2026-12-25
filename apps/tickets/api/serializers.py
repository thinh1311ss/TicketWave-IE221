from rest_framework import serializers

from apps.tickets.models import Ticket


class TicketSerializer(serializers.ModelSerializer):
    order_code = serializers.CharField(source='order_item.order.order_code', read_only=True)
    ticket_type_name = serializers.CharField(source='order_item.ticket_type.name', read_only=True)
    event_id = serializers.IntegerField(source='order_item.ticket_type.event_id', read_only=True)
    event_title = serializers.CharField(source='order_item.ticket_type.event.title', read_only=True)
    event_status = serializers.CharField(source='order_item.ticket_type.event.status', read_only=True)
    event_start_date = serializers.DateTimeField(
        source='order_item.ticket_type.event.start_date', read_only=True
    )
    venue_name = serializers.CharField(
        source='order_item.ticket_type.event.venue.name', read_only=True
    )
    checked_in_by_username = serializers.CharField(
        source='checked_in_by.username', read_only=True, default=None
    )

    class Meta:
        model = Ticket
        fields = (
            'id',
            'code',
            'status',
            'order_code',
            'event_id',
            'event_title',
            'event_status',
            'event_start_date',
            'venue_name',
            'ticket_type_name',
            'checked_in_at',
            'checked_in_by',
            'checked_in_by_username',
        )
        read_only_fields = fields


class CheckInSerializer(serializers.Serializer):
    code = serializers.RegexField(
        regex=r'^TK[0-9A-F]{10}$',
        help_text='Ticket code starting with TK followed by 10 uppercase hexadecimal digits.',
        error_messages={'invalid': 'Invalid ticket code. Expected a code such as TK012345ABCD.'},
    )

    def to_internal_value(self, data):
        if isinstance(data, dict) and isinstance(data.get('code'), str):
            data = {**data, 'code': data['code'].strip().upper()}
        return super().to_internal_value(data)
