from datetime import timedelta
from secrets import token_urlsafe

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.events.models import Artist, Event, TicketType, Venue
from apps.orders.models import Coupon, Order
from apps.orders.services.order_service import OrderService
from apps.orders.services.payment_service import PaymentService
from apps.tickets.services.ticket_service import TicketService
from apps.users.models import User


VENUES = [
    ('Nhà hát Sông Hồng', '12 đường Hoa Sữa', 'Hà Nội', 600),
    ('Sân khấu Bến Mây', '25 đường Bến Nghé', 'Thành phố Hồ Chí Minh', 900),
    ('Quảng trường Biển Xanh', '8 đường Bình Minh', 'Đà Nẵng', 1500),
    ('Nhà hát Hương Giang', '16 đường Phượng Vĩ', 'Huế', 750),
    ('Khán phòng Đồi Thông', '32 đường Sương Mai', 'Đà Lạt', 450),
]

ARTISTS = [
    ('Ngọc Lam', 'Ca sĩ nhạc nhẹ với chất giọng trầm ấm.'),
    ('Ban nhạc Mùa Gió', 'Nhóm nhạc trẻ kết hợp guitar và sáo trúc.'),
    ('Minh Quân', 'Nhạc sĩ kiêm nghệ sĩ dương cầm.'),
    ('Hạ Vy', 'Ca sĩ theo đuổi dòng nhạc dân gian đương đại.'),
    ('Nhóm Sóng Ngầm', 'Ban nhạc rock đến từ miền Trung.'),
    ('An Nhiên', 'Nghệ sĩ vĩ cầm chuyên biểu diễn hòa tấu.'),
    ('Duy Khánh', 'Ca sĩ kiêm tác giả các ca khúc về phố thị.'),
    ('Mộc Miên', 'Giọng ca nhạc trữ tình của xứ Huế.'),
    ('Nhật Hạ', 'Ca sĩ trẻ với những sáng tác về tuổi học trò.'),
    ('Nhóm Mây Trắng', 'Nhóm hát bè và hòa âm không nhạc đệm.'),
    ('Bảo Trâm', 'Nghệ sĩ đàn tranh kết hợp nhạc điện tử.'),
    ('Đức Phong', 'Nghệ sĩ guitar cổ điển.'),
    ('Trúc Anh', 'Ca sĩ nhạc jazz với phong cách ngẫu hứng.'),
    ('Ban nhạc Thềm Nắng', 'Nhóm nhạc độc lập chuyên biểu diễn ngoài trời.'),
    ('Thanh Tùng', 'Nghệ sĩ trống và bộ gõ.'),
]

ORGANIZERS = ['Nguyễn Thu Hà', 'Lê Hoàng Nam', 'Phạm Hải Yến']
CUSTOMERS = [
    'Trần Minh Anh', 'Nguyễn Hoàng Long', 'Võ Thảo Nguyên', 'Lê Phương Linh',
    'Phạm Quang Huy', 'Đặng Ngọc Ánh', 'Bùi Tuấn Kiệt', 'Hồ Bảo Châu',
    'Đỗ Thành Đạt', 'Mai Thanh Tú',
]
# Required fixed demo accounts for local course grading (do not use in production).
FIXED_ACCOUNTS = [
    ('admin', 'Admin', 'TicketWave', 'admin@ticketwave.local', User.Role.ADMIN, '12345678'),
    ('organizer', 'Organizer', 'TicketWave', 'organizer@ticketwave.local', User.Role.ORGANIZER, '12345678'),
    ('user', 'Customer', 'TicketWave', 'user@ticketwave.local', User.Role.CUSTOMER, '12345678'),
]

# Title, venue, organizer, artists, sale day, show day, status.
EVENTS = [
    ('Giai điệu tháng năm', 0, 0, [0, 1, 2], -14, 30, Event.Status.PUBLISHED),
    ('Sài Gòn đêm đầy sao', 1, 1, [3, 6, 12], -14, 45, Event.Status.PUBLISHED),
    ('Sóng hát bên bờ biển', 2, 2, [4, 13, 14], -14, 60, Event.Status.PUBLISHED),
    ('Hương sắc cố đô', 3, 0, [3, 7, 10], -14, 75, Event.Status.PUBLISHED),
    ('Khúc tình ca trên đồi', 4, 1, [5, 8, 11], -14, 90, Event.Status.PUBLISHED),
    ('Thanh âm tuổi trẻ', 0, 2, [1, 8, 9], -14, 120, Event.Status.PUBLISHED),
    ('Mùa hè rực rỡ', 2, 0, [4, 13], 7, 150, Event.Status.PUBLISHED),
    ('Hẹn nhau mùa hoa nở', 4, 1, [0, 11], -14, 180, Event.Status.DRAFT),
    ('Dấu xưa phố cổ', 3, 2, [7, 10], -14, -7, Event.Status.ENDED),
    ('Bản hòa ca thành phố', 1, 0, [2, 5], -14, 35, Event.Status.CANCELLED),
]

TICKET_TYPES = [
    ('Phổ thông', 100_000, 200),
    ('Ưu tiên', 180_000, 100),
    ('VIP', 250_000, 50),
]

# Code, discount, first day, last day, usage limit, active.
COUPONS = [
    ('TEST10', 10, -15, 90, 100, True),
    ('VIP20', 20, -15, 90, 50, True),
    ('NHAC15', 15, -15, 60, 30, True),
    ('HETHAN25', 25, -20, -1, 10, True),
    ('TAMKHOA5', 5, -10, 30, 10, False),
]


class Command(BaseCommand):
    help = 'Create Vietnamese demo data once, without resetting existing records.'

    def handle(self, *args, **options):
        self.credentials = []
        with transaction.atomic():
            if self.already_seeded():
                fixed_created = self.ensure_fixed_accounts()
                if not fixed_created:
                    self.stdout.write('Demo data already exists. No records changed.')
                    return
                self.stdout.write('Demo data already exists. Created missing fixed accounts:')
                for username, password in fixed_created:
                    self.stdout.write(f'{username}  {password}')
                return

            now = timezone.localtime()
            organizers, customers = self.create_accounts()
            fixed_created = self.ensure_fixed_accounts()
            self.credentials.extend(fixed_created)
            ticket_groups = self.create_events(organizers, now)
            self.create_coupons(now)
            self.create_orders(customers, ticket_groups, now)

        self.stdout.write(self.style.SUCCESS('Created TicketWave demo data.'))
        self.stdout.write('Demo logins (shown only on first creation):')
        for username, password in self.credentials:
            self.stdout.write(f'{username}  {password}')

    def already_seeded(self):
        demo_users = User.objects.filter(email__endswith='@demo.ticketwave.invalid')
        if demo_users.exists() and User.objects.filter(username='tw_admin').exists():
            return True

        codes = [row[0] for row in COUPONS]
        if Coupon.objects.filter(code__in=codes).exists():
            raise CommandError('A demo coupon code is already in use. No records changed.')
        return False

    def create_account(self, username, full_name, role):
        if User.objects.filter(username=username).exists():
            raise CommandError(f'Username {username} is already in use. No records changed.')

        last_name, first_name = full_name.split(' ', 1)
        password = token_urlsafe(12)
        is_admin = role == User.Role.ADMIN
        user = User.objects.create_user(
            username=username,
            password=password,
            email=f'{username}@demo.ticketwave.invalid',
            first_name=first_name,
            last_name=last_name,
            role=role,
            is_staff=is_admin,
            is_superuser=is_admin,
        )
        self.credentials.append((username, password))
        return user

    def create_accounts(self):
        self.create_account('tw_admin', 'Nguyễn Minh Khoa', User.Role.ADMIN)
        organizers = []
        for i, name in enumerate(ORGANIZERS, start=1):
            user = self.create_account(f'tw_org{i:02}', name, User.Role.ORGANIZER)
            organizers.append(user)

        customers = []
        for i, name in enumerate(CUSTOMERS, start=1):
            user = self.create_account(f'tw_customer{i:02}', name, User.Role.CUSTOMER)
            customers.append(user)
        return organizers, customers

    def ensure_fixed_accounts(self):
        created = []
        for username, first_name, last_name, email, role, password in FIXED_ACCOUNTS:
            if User.objects.filter(username=username).exists():
                continue
            is_admin = role == User.Role.ADMIN
            User.objects.create_user(
                username=username,
                password=password,
                email=email,
                first_name=first_name,
                last_name=last_name,
                role=role,
                is_staff=is_admin,
                is_superuser=is_admin,
            )
            created.append((username, password))
        return created

    def create_events(self, organizers, now):
        venues = []
        for name, address, city, capacity in VENUES:
            venue = Venue.objects.create(name=name, address=address, city=city, capacity=capacity)
            venues.append(venue)

        artists = [Artist.objects.create(name=name, bio=bio) for name, bio in ARTISTS]
        ticket_groups = []
        for title, venue_index, org_index, artist_indexes, sale_day, show_day, status in EVENTS:
            show_date = now + timedelta(days=show_day)
            start = show_date.replace(hour=19, minute=30, second=0, microsecond=0)
            sale_date = now + timedelta(days=sale_day)

            lineup = [artists[i] for i in artist_indexes]
            names = ', '.join(artist.name for artist in lineup)
            event = Event.objects.create(
                title=title,
                description=f'Đêm nhạc tại {venues[venue_index].name} với sự góp mặt của {names}.',
                organizer=organizers[org_index],
                venue=venues[venue_index],
                sale_date=sale_date,
                start_date=start,
                status=status,
            )
            event.artists.set(lineup)
            tickets = []
            for name, price, quantity in TICKET_TYPES:
                ticket_type = TicketType.objects.create(
                    event=event, name=name, price=price,
                    total_quantity=quantity, remaining_quantity=quantity,
                )
                tickets.append(ticket_type)
            ticket_groups.append(tickets)
        return ticket_groups

    def create_coupons(self, now):
        for code, percent, start, end, limit, active in COUPONS:
            Coupon.objects.create(
                code=code,
                discount_percent=percent,
                valid_from=now + timedelta(days=start),
                valid_to=now + timedelta(days=end),
                max_uses=limit,
                is_active=active,
            )

    def create_orders(self, customers, ticket_groups, now):
        # Reserve only demo stock without sweeping other customers' expired orders.
        for i in range(6):
            regular, priority, vip = ticket_groups[i]
            customer = customers[i]
            order = OrderService._create_order_atomic(
                customer, {regular.pk: 2, vip.pk: 1}, 'TEST10'
            )
            PaymentService.pay_order(order, customer, Order.PaymentMethod.BANKING)

            customer = customers[i + 4]
            order = OrderService._create_order_atomic(customer, {priority.pk: 1}, 'VIP20')
            _, tickets = PaymentService.pay_order(order, customer, Order.PaymentMethod.BANKING)
            TicketService.check_in(tickets[0].code, priority.event.organizer)

        for i in range(3):
            regular, priority, _ = ticket_groups[i]
            customer = customers[i]
            cancelled = OrderService._create_order_atomic(customer, {regular.pk: 1}, 'NHAC15')
            OrderService.cancel_order(cancelled, customer)

            expired = OrderService._create_order_atomic(customer, {priority.pk: 1}, 'NHAC15')
            deadline = now - timedelta(hours=1)
            Order.objects.filter(pk=expired.pk).update(
                created_at=deadline - timedelta(minutes=settings.ORDER_HOLD_MINUTES),
                expires_at=deadline,
            )
            OrderService.cancel_pending(expired.pk)

        for i in range(2):
            vip = ticket_groups[i][2]
            OrderService._create_order_atomic(customers[i], {vip.pk: 1}, 'NHAC15')
