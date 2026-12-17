from django.db import models
from django.conf import settings
from django.db.models import F, Q

class Venue(models.Model):
    name = models.CharField(max_length = 200)
    address = models.CharField(max_length = 255)
    city = models.CharField(max_length = 100)
    capacity = models.PositiveIntegerField()

    def __str__(self):
        return self.name

class Artist(models.Model):
    name = models.CharField(max_length = 150)
    bio = models.TextField(blank = True)
    avatar = models.CharField(max_length = 255, blank = True)

    def __str__(self):
        return self.name

class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'Draft'
        PUBLISHED = 'Published'
        ENDED = 'Ended'
        CANCELLED = 'Cancelled'

    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete = models.PROTECT, related_name = 'events')
    venue = models.ForeignKey(Venue, on_delete = models.PROTECT, related_name= 'events')
    artists = models.ManyToManyField(Artist, related_name = 'events', blank = True)
    title = models.CharField(max_length = 200)
    description = models.TextField(blank = True)
    poster = models.CharField(max_length = 255, blank = True)
    start_date = models.DateTimeField()
    sale_date = models.DateTimeField()
    status = models.CharField(max_length = 20, choices = Status.choices, default = Status.DRAFT)

    def __str__(self):
        return self.title


class TicketType(models.Model):
    event = models.ForeignKey(Event, on_delete = models.CASCADE, related_name = 'ticket_types')
    name = models.CharField(max_length = 100)
    price = models.DecimalField(max_digits = 12, decimal_places = 0)
    total_quantity = models.PositiveIntegerField()
    remaining_quantity = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition = Q(remaining_quantity__lte = F('total_quantity')),
                name = 'remaining_lte_total',
            ),
        ]

    def __str__(self):
        return f'{self.event.title} - {self.name}'
