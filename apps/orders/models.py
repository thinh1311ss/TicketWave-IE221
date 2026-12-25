import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.events.models import TicketType

def generate_order_code():
    return "OD" + uuid.uuid4().hex[:10].upper()

class Coupon(models.Model):
    code = models.CharField(max_length = 50, unique = True)
    discount_percent = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(100)])
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    max_uses = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    used_count = models.PositiveIntegerField(default = 0)
    is_active = models.BooleanField(default = True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition= Q(max_uses__gt = 0),
                name = 'coupon_max_uses_gt_zero',
            ),
            models.CheckConstraint(
                condition= Q(used_count__lte = F('max_uses')),
                name = 'coupon_used_lte_max',
            ),
        ]

    def clean(self):
        super().clean()
        if self.code:
            self.code = self.code.strip().upper()
        errors = {}
        if self.valid_from and self.valid_to and self.valid_from >= self.valid_to:
            errors['valid_to'] = 'valid_to must be after valid_from.'
        if self.max_uses is not None and self.max_uses <= 0:
            errors['max_uses'] = 'max_uses must be greater than zero.'
        elif self.max_uses is not None and self.max_uses < self.used_count:
            errors['max_uses'] = 'The limit cannot be lower than the number of uses.'
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f'{self.code} - {self.discount_percent}%'

class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending'
        PAID = 'paid'
        CANCELLED = 'cancelled'
        EXPIRED = 'expired'

    class PaymentMethod(models.TextChoices):
        BANKING = 'banking'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete = models.PROTECT, related_name= 'orders')
    coupon = models.ForeignKey(Coupon, on_delete= models.PROTECT, blank = True, null = True, related_name= 'orders')
    order_code = models.CharField(max_length = 20, unique = True, default = generate_order_code, editable = False)
    subtotal = models.DecimalField(max_digits = 12 , decimal_places = 0)
    discount_amount = models.DecimalField(max_digits = 12 , decimal_places = 0, default = 0)
    total_amount = models.DecimalField(max_digits = 12 , decimal_places = 0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add = True)
    payment_method = models.CharField(max_length=30, choices=PaymentMethod.choices, blank=True)
    transaction_code = models.CharField(max_length = 50, blank = True)
    paid_at = models.DateTimeField(null = True, blank = True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['status', 'expires_at'], name='order_status_expires_idx'),
        ]

    def __str__(self):
        return self.order_code


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete = models.CASCADE, related_name= 'items')
    ticket_type = models.ForeignKey(TicketType, on_delete= models.PROTECT, related_name= 'order_items')
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits = 12 , decimal_places = 0)
    line_total = models.DecimalField(max_digits = 12 , decimal_places = 0)

    class Meta:
        constraints=[
            models.UniqueConstraint(
                fields = ['order','ticket_type'],
                name = 'unique_ticket_type_per_order',
            ),
            models.CheckConstraint(
                condition = Q(quantity__gt = 0),
                name = 'orderitem_quantity_gt_zero',
            ),
        ]

    def __str__(self):
        return f'{self.order.order_code} - {self.ticket_type.name} - {self.quantity}'
