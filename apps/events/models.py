from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, URLValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

http_url_validator = URLValidator(schemes=['http', 'https'])


class Venue(models.Model):
    name = models.CharField(max_length = 200)
    address = models.CharField(max_length = 255)
    city = models.CharField(max_length = 100)
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(capacity__gt=0),
                name='venue_capacity_gt_zero',
            ),
        ]

    def __str__(self):
        return self.name

class Artist(models.Model):
    name = models.CharField(max_length = 150)
    bio = models.TextField(blank = True)
    avatar = models.URLField(max_length = 255, blank = True, validators=[http_url_validator])

    def __str__(self):
        return self.name

class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'Draft'
        PUBLISHED = 'Published'
        ENDED = 'Ended'
        CANCELLED = 'Cancelled'

    VALID_TRANSITIONS = {
        Status.DRAFT: {Status.DRAFT, Status.PUBLISHED, Status.CANCELLED},
        Status.PUBLISHED: {Status.PUBLISHED, Status.ENDED, Status.CANCELLED},
        Status.ENDED: {Status.ENDED},
        Status.CANCELLED: {Status.CANCELLED},
    }

    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete = models.PROTECT, related_name = 'events')
    venue = models.ForeignKey(Venue, on_delete = models.PROTECT, related_name= 'events')
    artists = models.ManyToManyField(Artist, related_name = 'events', blank = True)
    title = models.CharField(max_length = 200)
    description = models.TextField(blank = True)
    poster = models.URLField(max_length = 255, blank = True, validators=[http_url_validator])
    start_date = models.DateTimeField()
    sale_date = models.DateTimeField()
    status = models.CharField(max_length = 20, choices = Status.choices, default = Status.DRAFT)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition = Q(sale_date__lt = F('start_date')),
                name = 'event_sale_before_start',
            ),
        ]

    def clean(self):
        super().clean()
        if self.start_date and self.sale_date and self.start_date <= self.sale_date:
            raise ValidationError({'sale_date': 'The sale date must be before the event starts.'})

        if self.pk:
            previous_status = (
                Event.objects.filter(pk=self.pk).values_list('status', flat=True).first()
            )
            if previous_status and self.status not in self.VALID_TRANSITIONS.get(previous_status, set()):
                raise ValidationError(
                    {'status': f'Cannot transition event status from {previous_status} to {self.status}.'}
                )
            if previous_status != self.Status.PUBLISHED and self.status == self.Status.PUBLISHED:
                if self.start_date and self.start_date <= timezone.now():
                    raise ValidationError({'start_date': 'Published events must start in the future.'})
                if (
                    not getattr(self, '_validate_ticket_types_in_inline', False)
                    and not self.ticket_types.exists()
                ):
                    raise ValidationError({'status': 'Cannot publish an event without ticket types.'})
        elif self.status == self.Status.PUBLISHED and self.start_date and self.start_date <= timezone.now():
            raise ValidationError({'start_date': 'Published events must start in the future.'})

    def __str__(self):
        return self.title


class TicketType(models.Model):
    event = models.ForeignKey(Event, on_delete = models.CASCADE, related_name = 'ticket_types')
    name = models.CharField(max_length = 100)
    price = models.DecimalField(max_digits = 12, decimal_places = 0, validators=[MinValueValidator(1)])
    total_quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    remaining_quantity = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition = Q(price__gt = 0),
                name = 'ticket_type_price_gt_zero',
            ),
            models.CheckConstraint(
                condition = Q(total_quantity__gt = 0),
                name = 'ticket_type_total_gt_zero',
            ),
            models.CheckConstraint(
                condition = Q(remaining_quantity__lte = F('total_quantity')),
                name = 'remaining_lte_total',
            ),
        ]

    def __str__(self):
        return f'{self.event.title} - {self.name}'
