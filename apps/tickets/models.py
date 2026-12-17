import uuid

from django.db import models
from django.conf import settings

from apps.orders.models import OrderItem

def generate_ticket_code():
    return 'TK' + uuid.uuid4().hex[:10].upper()

class Ticket(models.Model):

    class Status(models.TextChoices):
        VALID = 'Valid'
        USED = 'Used'
        CANCELLED = 'Cancelled'

    order_item = models.ForeignKey(OrderItem, on_delete = models.PROTECT, related_name = 'tickets' )
    code = models.CharField(default = generate_ticket_code, unique = True, max_length = 20, editable = False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.VALID)
    checked_in_at = models.DateTimeField(null = True, blank = True)
    checked_in_by = models.ForeignKey(settings.AUTH_USER_MODEL, null = True, blank = True, on_delete = models.SET_NULL, related_name= 'checked_in_tickets')

    def __str__(self):
        return str(self.code)