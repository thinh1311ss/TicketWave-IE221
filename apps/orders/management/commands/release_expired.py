from time import sleep

from django.core.management.base import BaseCommand, CommandError

from apps.orders.services.order_service import OrderService


class Command(BaseCommand):
    help = 'Restore stock and coupon uses for expired orders.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--interval',
            type=int,
            default=0,
            help='Seconds between runs. Zero runs the command once.',
        )

    def handle(self, *args, **options):
        """Release expired holds once or at regular intervals."""
        interval = options['interval']
        if interval < 0:
            raise CommandError('The interval cannot be negative.')

        if interval:
            self.stdout.write(f'Checking every {interval} seconds. Press Ctrl+C to stop.')

        try:
            while True:
                count = OrderService.release_expired()
                if count or interval == 0:
                    self.stdout.write(self.style.SUCCESS(f'Released {count} expired order(s).'))
                if interval == 0:
                    return
                sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write('Stopped checking for expired orders.')
