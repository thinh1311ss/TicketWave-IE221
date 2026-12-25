from django.apps import AppConfig
from django.db.backends.signals import connection_created


def enable_sqlite_wal(sender, connection, **kwargs):
    if connection.vendor == 'sqlite' and str(connection.settings_dict.get('NAME', '')) != ':memory:':
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA journal_mode=WAL;')


class UsersConfig(AppConfig):
    name = 'apps.users'

    def ready(self):
        connection_created.connect(enable_sqlite_wal, dispatch_uid='ticketwave_sqlite_wal')
