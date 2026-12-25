from rest_framework import serializers

from apps.orders.models import Coupon, Order, OrderItem


class CouponSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coupon
        fields = (
            'id',
            'code',
            'discount_percent',
            'valid_from',
            'valid_to',
            'max_uses',
            'used_count',
            'is_active',
        )
        read_only_fields = ('id', 'used_count')

    def validate_code(self, value):
        normalized = value.strip().upper()
        qs = Coupon.objects.filter(code__iexact=normalized)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Coupon with this code already exists.')
        return normalized

    def validate_max_uses(self, value):
        if value <= 0:
            raise serializers.ValidationError('max_uses must be greater than zero.')
        if self.instance and value < self.instance.used_count:
            raise serializers.ValidationError('The limit cannot be lower than the number of uses.')
        return value

    def validate(self, attrs):
        valid_from = attrs.get('valid_from', getattr(self.instance, 'valid_from', None))
        valid_to = attrs.get('valid_to', getattr(self.instance, 'valid_to', None))
        if valid_from and valid_to and valid_from >= valid_to:
            raise serializers.ValidationError(
                {'valid_to': 'valid_to must be after valid_from.'}
            )
        return attrs


class OrderItemInputSerializer(serializers.Serializer):
    # SQLite uses signed 64-bit integers.
    ticket_type = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    quantity = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class CreateOrderSerializer(serializers.Serializer):
    items = OrderItemInputSerializer(many=True, allow_empty=False)
    coupon_code = serializers.CharField(
        max_length=50, required=False, allow_blank=True, allow_null=True
    )

    def validate_coupon_code(self, value):
        if value:
            cleaned = value.strip().upper()
            return cleaned or None
        return None


class PayOrderSerializer(serializers.Serializer):
    payment_method = serializers.ChoiceField(choices=Order.PaymentMethod.choices)


class OrderItemSerializer(serializers.ModelSerializer):
    ticket_type_name = serializers.CharField(source='ticket_type.name', read_only=True)
    event_id = serializers.IntegerField(source='ticket_type.event_id', read_only=True)
    event_title = serializers.CharField(source='ticket_type.event.title', read_only=True)

    class Meta:
        model = OrderItem
        fields = (
            'id',
            'ticket_type',
            'ticket_type_name',
            'event_id',
            'event_title',
            'quantity',
            'unit_price',
            'line_total',
        )


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    coupon_code = serializers.CharField(source='coupon.code', read_only=True, default=None)

    class Meta:
        model = Order
        fields = (
            'id',
            'order_code',
            'user',
            'coupon',
            'coupon_code',
            'subtotal',
            'discount_amount',
            'total_amount',
            'status',
            'expires_at',
            'created_at',
            'payment_method',
            'transaction_code',
            'paid_at',
            'items',
        )
        read_only_fields = fields


class PayOrderResponseSerializer(OrderSerializer):
    tickets_issued = serializers.ListField(
        child=serializers.CharField(),
        read_only=True,
        help_text='Danh sách mã vé TK vừa được phát hành.',
    )

    class Meta(OrderSerializer.Meta):
        fields = OrderSerializer.Meta.fields + ('tickets_issued',)
        read_only_fields = fields


class RevenueStatSerializer(serializers.Serializer):
    event_id = serializers.IntegerField()
    event_title = serializers.CharField()
    status = serializers.CharField()
    paid_orders = serializers.IntegerField()
    tickets_sold = serializers.IntegerField()
    tickets_checked_in = serializers.IntegerField()
    gross_revenue = serializers.DecimalField(max_digits=20, decimal_places=0)
    total_discount = serializers.DecimalField(max_digits=20, decimal_places=0)
    net_revenue = serializers.DecimalField(max_digits=20, decimal_places=0)
