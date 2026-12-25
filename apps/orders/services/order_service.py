from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from time import sleep

from django.conf import settings
from django.db import OperationalError, transaction
from django.db.models import Count, F, Sum
from django.db.models.functions import Greatest
from django.utils import timezone

from apps.common.exceptions import BusinessError, OrderUnauthorized, OutOfStock, is_database_locked
from apps.common.permissions import is_admin_user
from apps.events.models import Event, TicketType
from apps.orders.models import Order, OrderItem, Coupon

from .pricing import PricingEngine


class OrderService:

    @staticmethod
    def _merge_items(items):
        """Combine repeated ticket types and enforce the order limit."""
        merged = defaultdict(int)
        for it in items:
            qty = int(it['quantity'])
            if qty <= 0:
                raise BusinessError('INVALID_QTY')
            merged[int(it['ticket_type'])] += qty
        if not merged:
            raise BusinessError('EMPTY_ORDER')
        if sum(merged.values()) > settings.MAX_TICKETS_PER_ORDER:
            raise BusinessError('TOO_MANY_TICKETS')
        return dict(merged)

    @staticmethod
    def _validate_amount_limits(result):
        """Ensure computed totals fit within the order and item DecimalFields."""
        max_order_amount = (Decimal(10) ** Order._meta.get_field('subtotal').max_digits) - 1
        max_line_amount = (Decimal(10) ** OrderItem._meta.get_field('line_total').max_digits) - 1
        order_amounts = (result['subtotal'], result['discount_amount'], result['total_amount'])
        if any(abs(amount) > max_order_amount for amount in order_amounts):
            raise BusinessError('ORDER_TOTAL_TOO_LARGE')
        if any(abs(line_total) > max_line_amount for line_total in result['lines_total']):
            raise BusinessError('ORDER_TOTAL_TOO_LARGE')

    @classmethod
    def create_order(cls, user, items, coupon_code=None):
        merged = cls._merge_items(items)

        # Retry only after rollback.
        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            try:
                # Commit expired holds separately from the new order.
                cls.release_expired()
                return cls._create_order_atomic(user, merged, coupon_code)
            except OperationalError as error:
                if not is_database_locked(error) or attempt == max_attempts:
                    raise
                sleep(0.05 * attempt)

    @classmethod
    @transaction.atomic
    def _create_order_atomic(cls, user, merged, coupon_code):
        now = timezone.now()

        max_pending = getattr(settings, 'MAX_PENDING_ORDERS_PER_USER', 3)
        if (
            Order.objects.filter(
                user=user, status=Order.Status.PENDING, expires_at__gt=now
            ).count()
            >= max_pending
        ):
            raise BusinessError('TOO_MANY_PENDING_ORDERS')

        ticket_types = TicketType.objects.select_related('event').in_bulk(merged.keys())
        if len(ticket_types) != len(merged):
            raise BusinessError('Invalid ticket type.')

        event_ids = {tt.event_id for tt in ticket_types.values()}
        if len(event_ids) != 1:
            raise BusinessError('All tickets must belong to the same event.')

        event = next(iter(ticket_types.values())).event
        if event.status != Event.Status.PUBLISHED:
            raise BusinessError('The event is not published.')
        if event.sale_date > now:
            raise BusinessError('Ticket sales have not started yet.')
        if event.start_date <= now:
            raise BusinessError('The event has already started.')

        # Check and reserve stock in one update per ticket type.
        for tt_id in sorted(merged):
            qty = merged[tt_id]
            updated = TicketType.objects.filter(
                pk=tt_id,
                remaining_quantity__gte=qty,
            ).update(remaining_quantity=F('remaining_quantity') - qty)
            if not updated:
                raise OutOfStock('NOT_ENOUGH_STOCK')

        coupon = None
        discount_percent = 0
        if coupon_code:
            normalized_code = coupon_code.strip().upper()
            updated = Coupon.objects.filter(
                code__iexact=normalized_code,
                is_active=True,
                valid_from__lte=now,
                valid_to__gte=now,
                used_count__lt=F('max_uses'),
            ).update(used_count=F('used_count') + 1)
            if not updated:
                raise BusinessError('INVALID_COUPON')
            coupon = Coupon.objects.get(code__iexact=normalized_code)
            discount_percent = coupon.discount_percent

        ids = sorted(merged)
        if any(ticket_types[i].price <= 0 for i in ids):
            raise BusinessError('INVALID_TICKET_PRICE')
        result = PricingEngine.calculate(
            [(ticket_types[i].price, merged[i]) for i in ids], discount_percent
        )
        cls._validate_amount_limits(result)

        order = Order.objects.create(
            user=user,
            coupon=coupon,
            subtotal=result['subtotal'],
            discount_amount=result['discount_amount'],
            total_amount=result['total_amount'],
            expires_at=now + timedelta(minutes=settings.ORDER_HOLD_MINUTES),
        )

        # Preserve the price at booking time.
        list_item = []
        for i, line_total in zip(ids, result['lines_total']):
            list_item.append(OrderItem(
                order=order,
                ticket_type=ticket_types[i],
                quantity=merged[i],
                unit_price=ticket_types[i].price,
                line_total=line_total,
            ))
        OrderItem.objects.bulk_create(list_item)

        return order

    @classmethod
    @transaction.atomic
    def _release(cls, order_id, new_status):
        # Only the first status change can release a hold.
        pending = Order.objects.filter(pk=order_id, status=Order.Status.PENDING)
        if new_status == Order.Status.EXPIRED:
            pending = pending.filter(expires_at__lte=timezone.now())

        updated = pending.update(status=new_status)
        if not updated:
            return False

        order = Order.objects.get(pk=order_id)
        for item in order.items.all():
            TicketType.objects.filter(pk=item.ticket_type_id).update(
                remaining_quantity=F('remaining_quantity') + item.quantity
            )
        if order.coupon_id:
            Coupon.objects.filter(pk=order.coupon_id, used_count__gt=0).update(
                used_count=F('used_count') - 1
            )

        return True

    @classmethod
    @transaction.atomic
    def cancel_pending(cls, order_id):
        """Cancel an active hold or mark it as expired."""
        pending = Order.objects.select_for_update().filter(
            pk=order_id, status=Order.Status.PENDING
        ).first()
        if pending is None:
            return False
        if pending.expires_at <= timezone.now():
            cls._release(order_id, Order.Status.EXPIRED)
            return False
        return cls._release(order_id, Order.Status.CANCELLED)

    @classmethod
    def cancel_order(cls, order, user):
        if order.user_id != user.id and not is_admin_user(user):
            raise OrderUnauthorized('UNAUTHORIZED')
        if not cls.cancel_pending(order.pk):
            order.refresh_from_db()
            if order.status == Order.Status.EXPIRED:
                raise BusinessError('ORDER_EXPIRED')
            raise BusinessError('CANCEL_FAILED')
        order.refresh_from_db()
        return order

    @classmethod
    def release_expired(cls):
        """Release overdue holds in a single batched transaction."""
        now = timezone.now()
        if not Order.objects.filter(status=Order.Status.PENDING, expires_at__lte=now).exists():
            return 0

        with transaction.atomic():
            claimed_ids = list(
                Order.objects.select_for_update()
                .filter(status=Order.Status.PENDING, expires_at__lte=now)
                .values_list('id', flat=True)
            )
            if not claimed_ids:
                return 0

            Order.objects.filter(pk__in=claimed_ids).update(status=Order.Status.EXPIRED)

            item_totals = (
                OrderItem.objects.filter(order_id__in=claimed_ids)
                .values('ticket_type_id')
                .annotate(total_qty=Sum('quantity'))
            )
            for row in item_totals:
                TicketType.objects.filter(pk=row['ticket_type_id']).update(
                    remaining_quantity=F('remaining_quantity') + row['total_qty']
                )

            coupon_totals = (
                Order.objects.filter(pk__in=claimed_ids, coupon_id__isnull=False)
                .values('coupon_id')
                .annotate(uses=Count('id'))
            )
            for row in coupon_totals:
                Coupon.objects.filter(pk=row['coupon_id']).update(
                    used_count=Greatest(F('used_count') - row['uses'], 0)
                )

            return len(claimed_ids)
