from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.users.models import User


class DemoAccountProtectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.demo_admin = User.objects.create_user(
            username='tw_admin',
            email='tw_admin@demo.ticketwave.invalid',
            password='StrongPassword!123',
            role=User.Role.ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        cls.demo_org = User.objects.create_user(
            username='tw_org01',
            email='tw_org01@demo.ticketwave.invalid',
            password='StrongPassword!123',
            role=User.Role.ORGANIZER,
        )
        cls.demo_customer = User.objects.create_user(
            username='tw_customer01',
            email='tw_customer01@demo.ticketwave.invalid',
            password='StrongPassword!123',
            role=User.Role.CUSTOMER,
        )
        cls.real_admin = User.objects.create_user(
            username='real_admin',
            email='real_admin@example.com',
            password='StrongPassword!123',
            role=User.Role.ADMIN,
        )

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def test_public_register_always_creates_customer(self):
        response = APIClient().post(
            '/api/v1/auth/register/',
            {
                'username': 'new_buyer',
                'email': 'buyer@example.com',
                'password': 'StrongPassword!123',
                'role': 'Admin',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(username='new_buyer')
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_demo_admin_and_organizer_cannot_edit_self_via_me(self):
        for account in (self.demo_admin, self.demo_org):
            with self.subTest(username=account.username):
                client = self.client_for(account)
                self.assertEqual(client.get('/api/v1/auth/me/').status_code, status.HTTP_200_OK)
                self.assertEqual(
                    client.patch('/api/v1/auth/me/', {'first_name': 'Hacked'}, format='json').status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    client.put('/api/v1/auth/me/', {'first_name': 'Hacked'}, format='json').status_code,
                    status.HTTP_403_FORBIDDEN,
                )

    def test_admin_cannot_edit_or_delete_demo_admin_or_organizer(self):
        client = self.client_for(self.real_admin)
        for account in (self.demo_admin, self.demo_org):
            with self.subTest(username=account.username):
                url = f'/api/v1/users/{account.pk}/'
                self.assertEqual(client.get(url).status_code, status.HTTP_200_OK)
                self.assertEqual(
                    client.patch(url, {'first_name': 'Edited'}, format='json').status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    client.put(
                        url,
                        {'username': account.username, 'role': account.role, 'first_name': 'Edited'},
                        format='json',
                    ).status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(client.delete(url).status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(User.objects.filter(pk=self.demo_admin.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.demo_org.pk).exists())

    def test_customer_can_edit_self_and_admin_can_crud_non_demo_user(self):
        cust_client = self.client_for(self.demo_customer)
        resp = cust_client.patch('/api/v1/auth/me/', {'first_name': 'Updated'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        admin_client = self.client_for(self.demo_admin)
        created = admin_client.post(
            '/api/v1/users/',
            {
                'username': 'temp_user',
                'email': 'temp@example.com',
                'password': 'StrongPassword!123',
                'role': 'Customer',
            },
            format='json',
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        user_url = f"/api/v1/users/{created.data['id']}/"
        self.assertEqual(
            admin_client.patch(user_url, {'first_name': 'Temp'}, format='json').status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(admin_client.delete(user_url).status_code, status.HTTP_204_NO_CONTENT)

    def test_non_demo_email_with_same_username_is_not_blocked(self):
        self.demo_org.email = 'real_org@example.com'
        self.demo_org.save(update_fields=['email'])
        resp = self.client_for(self.demo_org).patch(
            '/api/v1/auth/me/', {'first_name': 'Allowed'}, format='json'
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_fixed_admin_and_organizer_are_protected_but_fixed_customer_is_editable(self):
        fixed_admin = User.objects.create_user(
            username='admin',
            email='admin@ticketwave.local',
            password='StrongPassword!123',
            role=User.Role.ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        fixed_org = User.objects.create_user(
            username='organizer',
            email='organizer@ticketwave.local',
            password='StrongPassword!123',
            role=User.Role.ORGANIZER,
        )
        fixed_user = User.objects.create_user(
            username='user',
            email='user@ticketwave.local',
            password='StrongPassword!123',
            role=User.Role.CUSTOMER,
        )

        admin_client = self.client_for(self.real_admin)
        for account in (fixed_admin, fixed_org):
            with self.subTest(username=account.username):
                self.assertEqual(
                    self.client_for(account).patch('/api/v1/auth/me/', {'first_name': 'Hacked'}, format='json').status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    admin_client.delete(f'/api/v1/users/{account.pk}/').status_code,
                    status.HTTP_403_FORBIDDEN,
                )

        self.assertEqual(
            self.client_for(fixed_user).patch('/api/v1/auth/me/', {'first_name': 'Updated'}, format='json').status_code,
            status.HTTP_200_OK,
        )

        fixed_org.email = 'other@example.com'
        fixed_org.save(update_fields=['email'])
        self.assertEqual(
            self.client_for(fixed_org).patch('/api/v1/auth/me/', {'first_name': 'Allowed'}, format='json').status_code,
            status.HTTP_200_OK,
        )
