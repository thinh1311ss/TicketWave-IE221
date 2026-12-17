from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        CUSTOMER = 'Customer'
        ADMIN = 'Admin'
        ORGANIZER = 'Organizer'

    role = models.CharField(max_length=30, choices=Role.choices, default=Role.CUSTOMER)
    phone_number = models.CharField(max_length=15, blank=True, null=True)
