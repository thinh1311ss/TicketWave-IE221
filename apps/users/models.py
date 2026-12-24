from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.db import models


class UserManager(DjangoUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', User.Role.ADMIN)
        if extra_fields.get('role') != User.Role.ADMIN:
            raise ValueError('Superuser must have role=Admin.')
        return super().create_superuser(username, email=email, password=password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        CUSTOMER = 'Customer'
        ADMIN = 'Admin'
        ORGANIZER = 'Organizer'

    role = models.CharField(max_length=30, choices=Role.choices, default=Role.CUSTOMER)
    phone_number = models.CharField(max_length=15, blank=True, null=True)

    objects = UserManager()
