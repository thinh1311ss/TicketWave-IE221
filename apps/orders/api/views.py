from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Sum
from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsAdmin, IsOrganizer, IsOwnerOrAdmin, is_admin_user
from apps.events.api.serializers import EventFilterSerializer
from apps.events.models import Event
from apps.orders.models import Coupon, Order, OrderItem
from apps.orders.services.order_service import OrderService
from apps.orders.services.payment_service import PaymentService
from apps.tickets.models import Ticket
from apps.users.models import User
from .mixins import RefreshHoldsMixin
from .serializers import (
    CouponSerializer,
    CreateOrderSerializer,
    OrderSerializer,
    PayOrderResponseSerializer,
    PayOrderSerializer,
    RevenueStatSerializer,
)


@extend_schema(tags=['Coupons'])
@extend_schema_view(
    list=extend_schema(
        summary='Lấy danh sách mã giảm giá',
        description='Chỉ Admin.',
    ),
    create=extend_schema(
        summary='Tạo mã giảm giá mới',
        description='Chỉ Admin.',
        examples=[
            OpenApiExample(
                'Coupon mẫu',
                value={
                    'code': 'DEMO10',
                    'discount_percent': 10,
                    'valid_from': '2026-12-01T00:00:00+07:00',
                    'valid_to': '2027-06-30T23:59:59+07:00',
                    'max_uses': 20,
                    'is_active': True,
                },
                request_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary='Xem chi tiết mã giảm giá',
        description='Chỉ Admin.',
    ),
    update=extend_schema(
        summary='Cập nhật toàn bộ mã giảm giá',
        description='Chỉ Admin. Giải phóng lượt giữ coupon hết hạn trước khi kiểm tra max_uses.',
    ),
    partial_update=extend_schema(
        summary='Cập nhật một phần mã giảm giá',
        description='Chỉ Admin. Giải phóng lượt giữ coupon hết hạn trước khi kiểm tra max_uses.',
    ),
    destroy=extend_schema(
        summary='Xóa mã giảm giá',
        description='Chỉ Admin. Trả 409 nếu mã đã được gắn với đơn hàng.',
    ),
)
class CouponViewSet(RefreshHoldsMixin, viewsets.ModelViewSet):
    """Manage coupons as an administrator."""

    queryset = Coupon.objects.all().order_by('-valid_from', '-id')
    serializer_class = CouponSerializer
    permission_classes = [IsAdmin]

    def update(self, request, *args, **kwargs):
        # Free expired coupon holds outside the coupon update transaction.
        OrderService.release_expired()
        with transaction.atomic():
            return super().update(request, *args, **kwargs)


@extend_schema(tags=['Orders'])
@extend_schema_view(
    list=extend_schema(
        summary='Lấy danh sách đơn hàng',
        description='Khách hàng chỉ thấy đơn của mình; Admin thấy tất cả đơn.',
    ),
    retrieve=extend_schema(
        summary='Xem chi tiết đơn hàng',
        description='Chủ đơn hoặc Admin.',
    ),
)
class OrderViewSet(
    RefreshHoldsMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Create, view, pay for, or cancel orders."""

    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrAdmin]

    def get_queryset(self):
        qs = (
            Order.objects
            .select_related('user', 'coupon')
            .prefetch_related('items__ticket_type__event')
            .order_by('-created_at', '-id')
        )
        user = self.request.user
        if not user.is_authenticated:
            return qs.none()
        if is_admin_user(user):
            return qs
        return qs.filter(user=user)

    @extend_schema(
        summary='Tạo đơn giữ vé',
        description='Giữ vé (và lượt coupon nếu có) trong thời gian chờ thanh toán (10 phút). Có thể thử với sự kiện đang mở bán (id 1–6) và mã TEST10 / VIP20 / NHAC15.',
        request=CreateOrderSerializer,
        responses={201: OrderSerializer},
        examples=[
            OpenApiExample(
                'Đặt vé kèm coupon TEST10',
                value={
                    'items': [
                        {'ticket_type': 1, 'quantity': 2},
                        {'ticket_type': 3, 'quantity': 1},
                    ],
                    'coupon_code': 'TEST10',
                },
                request_only=True,
            ),
        ],
    )
    def create(self, request, *args, **kwargs):
        input_serializer = CreateOrderSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        order = OrderService.create_order(
            user=request.user,
            items=input_serializer.validated_data['items'],
            coupon_code=input_serializer.validated_data.get('coupon_code'),
        )
        order = self.get_queryset().get(pk=order.pk)
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary='Thanh toán đơn hàng',
        description='Chuyển đơn pending sang paid và phát hành mã vé TK cho từng vé đã mua.',
        request=PayOrderSerializer,
        responses={200: PayOrderResponseSerializer},
        examples=[
            OpenApiExample(
                'Thanh toán chuyển khoản',
                value={'payment_method': 'banking'},
                request_only=True,
            ),
        ],
    )
    @action(detail=True, methods=['post'], url_path='pay')
    def pay(self, request, pk=None):
        order = self.get_object()
        serializer = PayOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        order, tickets = PaymentService.pay_order(
            order=order,
            user=request.user,
            payment_method=serializer.validated_data['payment_method'],
        )
        order = self.get_queryset().get(pk=order.pk)
        data = OrderSerializer(order).data
        data['tickets_issued'] = [str(t.code) for t in tickets]
        return Response(data, status=status.HTTP_200_OK)

    @extend_schema(
        summary='Hủy đơn chờ thanh toán',
        description='Hủy đơn pending của chính mình (hoặc Admin) và hoàn lại tồn kho vé, lượt coupon.',
        request=None,
        responses={200: OrderSerializer},
    )
    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        order = self.get_object()
        order = OrderService.cancel_order(order=order, user=request.user)
        order = self.get_queryset().get(pk=order.pk)
        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)


@extend_schema(tags=['Stats'])
class RevenueStatsView(APIView):
    """Report revenue and ticket counts by event."""

    permission_classes = [IsOrganizer]

    @extend_schema(
        summary='Thống kê doanh thu theo sự kiện',
        description='Organizer xem sự kiện của mình; Admin xem tất cả. Hỗ trợ lọc theo query param event.',
        parameters=[EventFilterSerializer],
        responses={200: RevenueStatSerializer(many=True)},
    )
    def get(self, request):
        events_qs = Event.objects.all().order_by('-start_date', '-id')
        if not is_admin_user(request.user):
            events_qs = events_qs.filter(organizer=request.user)

        filters = EventFilterSerializer(data=request.query_params.dict())
        filters.is_valid(raise_exception=True)
        event_id = filters.validated_data.get('event')
        if event_id is not None:
            events_qs = events_qs.filter(pk=event_id)

        events = list(events_qs)
        if not events:
            return Response([], status=status.HTTP_200_OK)
        event_ids = [e.id for e in events]

        # Count each paid order once, even with multiple ticket types.
        paid_order_rows = (
            Order.objects
            .filter(status=Order.Status.PAID, items__ticket_type__event_id__in=event_ids)
            .values(
                'id',
                'subtotal',
                'discount_amount',
                'total_amount',
                'items__ticket_type__event_id',
            )
            .distinct()
        )
        order_stats = defaultdict(
            lambda: {
                'paid_orders': 0,
                'gross_revenue': Decimal('0'),
                'total_discount': Decimal('0'),
                'net_revenue': Decimal('0'),
            }
        )
        for row in paid_order_rows:
            eid = row['items__ticket_type__event_id']
            order_stats[eid]['paid_orders'] += 1
            order_stats[eid]['gross_revenue'] += row['subtotal']
            order_stats[eid]['total_discount'] += row['discount_amount']
            order_stats[eid]['net_revenue'] += row['total_amount']

        # Sum quantities because one item can cover several tickets.
        sold_map = {
            row['ticket_type__event_id']: row['tickets_sold'] or 0
            for row in (
                OrderItem.objects
                .filter(order__status=Order.Status.PAID, ticket_type__event_id__in=event_ids)
                .values('ticket_type__event_id')
                .annotate(tickets_sold=Sum('quantity'))
            )
        }

        # Only used tickets count as check-ins.
        checkin_map = {
            row['order_item__ticket_type__event_id']: row['tickets_checked_in'] or 0
            for row in (
                Ticket.objects
                .filter(
                    order_item__ticket_type__event_id__in=event_ids,
                    status=Ticket.Status.USED,
                )
                .values('order_item__ticket_type__event_id')
                .annotate(tickets_checked_in=Count('id'))
            )
        }

        payload = []
        for event in events:
            st = order_stats[event.id]
            payload.append({
                'event_id': event.id,
                'event_title': event.title,
                'status': event.status,
                'paid_orders': st['paid_orders'],
                'tickets_sold': sold_map.get(event.id, 0),
                'tickets_checked_in': checkin_map.get(event.id, 0),
                'gross_revenue': st['gross_revenue'],
                'total_discount': st['total_discount'],
                'net_revenue': st['net_revenue'],
            })

        serializer = RevenueStatSerializer(payload, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
