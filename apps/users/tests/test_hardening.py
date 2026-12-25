from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError
from django.test import RequestFactory, TestCase
from rest_framework.test import APIClient

from apps.common.permissions import IsOwnerOrAdmin
from apps.common.testing import create_show
from apps.users.models import User


class UsersAndPermissionsHardeningTests(TestCase):
    def test_is_owner_or_admin_denies_anonymous_user_even_without_user_id(self):
        organizer = User.objects.create_user(username='perm_org', role=User.Role.ORGANIZER)
        event = create_show(organizer)
        req = RequestFactory().get('/')
        req.user = AnonymousUser()
        self.assertFalse(IsOwnerOrAdmin().has_object_permission(req, None, event))

    def test_register_and_login_trailing_slash_and_integrity_error_handled_as_400(self):
        client = APIClient()
        res = client.post(
            '/api/v1/auth/register/',
            {
                'username': 'slash_buyer',
                'password': 'StrongPassword123!',
                'email': 'slash@example.com',
            },
            format='json',
        )
        self.assertEqual(res.status_code, 201)

        login = client.post(
            '/api/v1/auth/login/',
            {'username': 'slash_buyer', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.assertEqual(login.status_code, 200)
        self.assertIn('refresh', login.data)

        refresh = client.post(
            '/api/v1/auth/refresh/',
            {'refresh': login.data['refresh']},
            format='json',
        )
        self.assertEqual(refresh.status_code, 200)
        self.assertIn('access', refresh.data)

        with patch.object(User.objects, 'create_user', side_effect=IntegrityError('UNIQUE')):
            dup = client.post(
                '/api/v1/auth/register/',
                {
                    'username': 'race_buyer',
                    'password': 'StrongPassword123!',
                    'email': 'race@example.com',
                },
                format='json',
            )
        self.assertEqual(dup.status_code, 400)
        self.assertIn('username', dup.data)
