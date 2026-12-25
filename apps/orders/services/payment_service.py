import uuid

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessError
from apps.common.permissions import is_admin_user
from apps.events.models import Event
from apps.orders.models import Order
from apps.orders.services.order_service import OrderService
from apps.tickets.services.ticket_service import TicketService


class PaymentService:
    @classmethod
    def pay_order(cls, order, user, payment_method):
        if payment_method not in Order.PaymentMethod.values:
            raise BusinessError('INVALID_PAYMENT_METHOD')

        with transaction.atomic():
            # Recheck the order under the lock.
            order = Order.objects.select_for_update().get(pk=order.pk)
            if order.user_id != user.id and not is_admin_user(user):
                raise PermissionDenied('You do not have permission to pay for this order.')
            if order.status != Order.Status.PENDING:
                raise BusinessError('ORDER_NOT_PAYABLE')

            # All items in an order share one event.
            event_id = order.items.values_list('ticket_type__event_id', flat=True).first()
            if event_id is None:
                raise BusinessError('EMPTY_ORDER')
            event = Event.objects.select_for_update().get(pk=event_id)

            now = timezone.now()
            if order.expires_at <= now:
                OrderService._release(order.pk, Order.Status.EXPIRED)
                error = 'ORDER_EXPIRED'
            elif event.status == Event.Status.CANCELLED:
                OrderService._release(order.pk, Order.Status.CANCELLED)
                error = 'EVENT_CANCELLED'
            elif event.status != Event.Status.PUBLISHED or event.start_date <= now:
                OrderService._release(order.pk, Order.Status.CANCELLED)
                error = 'EVENT_NOT_AVAILABLE'
            else:
                return cls._mark_paid_and_issue_tickets(order, payment_method, now)

        # Commit the release before raising the error.
        raise BusinessError(error)

    @staticmethod
    def _mark_paid_and_issue_tickets(order, payment_method, now):
        """Record payment and issue tickets in the same transaction."""
        transaction_code = f'{payment_method.upper()}-{uuid.uuid4().hex[:10].upper()}'
        updated = Order.objects.filter(
            pk=order.pk,
            status=Order.Status.PENDING,
            expires_at__gt=now,
        ).update(
            status=Order.Status.PAID,
            payment_method=payment_method,
            transaction_code=transaction_code,
            paid_at=now,
        )
        if not updated:
            raise BusinessError('ORDER_NOT_PAYABLE')

        order.refresh_from_db()
        tickets = TicketService.issue_tickets_for_order(order)
        return order, tickets
