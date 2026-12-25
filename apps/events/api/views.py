from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import viewsets

from apps.common.permissions import (
    IsAdminOrReadOnly,
    IsOrganizerOrReadOnly,
    IsOwnerOrAdminOrReadOnly,
    is_admin_user,
)
from apps.events.models import Artist, Event, TicketType, Venue
from apps.events.services import EventService
from apps.orders.api.mixins import RefreshHoldsMixin
from apps.users.models import User
from .serializers import (
    ArtistSerializer,
    EventFilterSerializer,
    EventListQuerySerializer,
    EventSerializer,
    TicketTypeSerializer,
    VenueSerializer,
)

ROLE = User.Role


def visible_events_filter(user, prefix=''):
    """Limit event visibility by role and ownership."""
    published = Q(**{f'{prefix}status': Event.Status.PUBLISHED})
    if is_admin_user(user):
        return Q()
    if user.is_authenticated and user.role == ROLE.ORGANIZER:
        return published | Q(**{f'{prefix}organizer': user})
    return published


class InventoryViewSet(viewsets.ModelViewSet):
    """Check capacity and save changes in one transaction."""

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        # PATCH uses this transaction too.
        return super().update(request, *args, **kwargs)


@extend_schema(tags=['Venues'])
@extend_schema_view(
    list=extend_schema(
        summary='Lấy danh sách địa điểm',
        description='Công khai.',
    ),
    create=extend_schema(
        summary='Tạo địa điểm mới',
        description='Chỉ Admin.',
        examples=[
            OpenApiExample(
                'Địa điểm mẫu',
                value={
                    'name': 'Nhà hát Thử Nghiệm',
                    'address': '1 đường Lê Lợi',
                    'city': 'Thành phố Hồ Chí Minh',
                    'capacity': 500,
                },
                request_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary='Xem chi tiết địa điểm',
        description='Công khai.',
    ),
    update=extend_schema(
        summary='Cập nhật toàn bộ địa điểm',
        description='Chỉ Admin. Sức chứa mới phải đủ cho tổng vé của từng sự kiện.',
    ),
    partial_update=extend_schema(
        summary='Cập nhật một phần địa điểm',
        description='Chỉ Admin. Sức chứa mới phải đủ cho tổng vé của từng sự kiện.',
    ),
    destroy=extend_schema(
        summary='Xóa địa điểm',
        description='Chỉ Admin. Trả 409 nếu địa điểm đang có sự kiện sử dụng.',
    ),
)
class VenueViewSet(InventoryViewSet):
    queryset = Venue.objects.all().order_by('name', 'id')
    serializer_class = VenueSerializer
    permission_classes = [IsAdminOrReadOnly]


@extend_schema(tags=['Artists'])
@extend_schema_view(
    list=extend_schema(
        summary='Lấy danh sách nghệ sĩ',
        description='Công khai.',
    ),
    create=extend_schema(
        summary='Tạo nghệ sĩ mới',
        description='Chỉ Admin.',
        examples=[
            OpenApiExample(
                'Nghệ sĩ mẫu',
                value={
                    'name': 'Ca sĩ Demo',
                    'bio': 'Nghệ sĩ indie tham gia đêm nhạc thử nghiệm.',
                    'avatar': 'https://example.com/avatar.jpg',
                },
                request_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary='Xem chi tiết nghệ sĩ',
        description='Công khai.',
    ),
    update=extend_schema(
        summary='Cập nhật toàn bộ nghệ sĩ',
        description='Chỉ Admin.',
    ),
    partial_update=extend_schema(
        summary='Cập nhật một phần nghệ sĩ',
        description='Chỉ Admin.',
    ),
    destroy=extend_schema(
        summary='Xóa nghệ sĩ',
        description='Chỉ Admin.',
    ),
)
class ArtistViewSet(viewsets.ModelViewSet):
    queryset = Artist.objects.all().order_by('name', 'id')
    serializer_class = ArtistSerializer
    permission_classes = [IsAdminOrReadOnly]


@extend_schema(tags=['Events'])
@extend_schema_view(
    list=extend_schema(
        summary='Lấy danh sách sự kiện',
        description='Công khai chỉ thấy sự kiện Published; Organizer thấy thêm sự kiện của mình; Admin thấy tất cả. Hỗ trợ tìm kiếm và lọc theo search, city, status, start_from, start_to.',
        parameters=[EventListQuerySerializer],
    ),
    create=extend_schema(
        summary='Tạo sự kiện mới',
        description='Organizer hoặc Admin. Tự động gán organizer là người tạo.',
        examples=[
            OpenApiExample(
                'Sự kiện mẫu (Published)',
                value={
                    'venue': 1,
                    'artists': [1, 2],
                    'title': 'Đêm nhạc thử nghiệm Swagger',
                    'description': 'Sự kiện mẫu để test CRUD API.',
                    'poster': 'https://example.com/poster.jpg',
                    'sale_date': '2026-12-20T09:00:00+07:00',
                    'start_date': '2027-07-01T19:30:00+07:00',
                    'status': 'Published',
                },
                request_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary='Xem chi tiết sự kiện',
        description='Bao gồm danh sách hạng vé; giải phóng đơn hết hạn trước khi trả dữ liệu.',
    ),
    update=extend_schema(
        summary='Cập nhật toàn bộ sự kiện',
        description='Chủ sự kiện (Organizer) hoặc Admin.',
    ),
    partial_update=extend_schema(
        summary='Cập nhật một phần sự kiện',
        description='Chủ sự kiện (Organizer) hoặc Admin.',
    ),
    destroy=extend_schema(
        summary='Xóa sự kiện',
        description='Chủ sự kiện (Organizer) hoặc Admin. Trả 409 nếu sự kiện đã có đơn hàng.',
    ),
)
class EventViewSet(RefreshHoldsMixin, InventoryViewSet):
    serializer_class = EventSerializer
    permission_classes = [IsOrganizerOrReadOnly, IsOwnerOrAdminOrReadOnly]

    def get_queryset(self):
        qs = (
            Event.objects
            .filter(visible_events_filter(self.request.user))
            .select_related('venue', 'organizer')
            .prefetch_related('artists', 'ticket_types')
            .order_by('start_date', 'id')
        )
        filters = EventListQuerySerializer(data=self.request.query_params.dict())
        filters.is_valid(raise_exception=True)
        params = filters.validated_data
        search = (params.get('search') or '').strip()
        if search:
            qs = qs.filter(Q(title__icontains=search) | Q(venue__name__icontains=search))
        city = (params.get('city') or '').strip()
        if city:
            qs = qs.filter(venue__city__iexact=city)
        if 'status' in params:
            qs = qs.filter(status=params['status'])
        if 'start_from' in params:
            qs = qs.filter(start_date__gte=params['start_from'])
        if 'start_to' in params:
            qs = qs.filter(start_date__lte=params['start_to'])
        return qs

    def perform_create(self, serializer):
        serializer.save(organizer=self.request.user)

    def perform_update(self, serializer):
        instance = serializer.save()
        if instance.status == Event.Status.CANCELLED:
            EventService.cancel_event(instance)


@extend_schema(tags=['Ticket Types'])
@extend_schema_view(
    list=extend_schema(
        summary='Lấy danh sách hạng vé',
        description='Hỗ trợ lọc theo query param event. Tự động giải phóng đơn hết hạn trước khi đọc.',
        parameters=[EventFilterSerializer],
    ),
    create=extend_schema(
        summary='Tạo hạng vé mới',
        description='Chủ sự kiện (Organizer) hoặc Admin. Kiểm tra không vượt sức chứa địa điểm.',
        examples=[
            OpenApiExample(
                'Hạng vé mẫu',
                value={
                    'name': 'SVIP Test',
                    'event': 1,
                    'price': 350000,
                    'total_quantity': 20,
                },
                request_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary='Xem chi tiết hạng vé',
        description='Giải phóng đơn hết hạn trước khi trả dữ liệu.',
    ),
    update=extend_schema(
        summary='Cập nhật toàn bộ hạng vé',
        description='Chủ sự kiện (Organizer) hoặc Admin. Giữ nguyên số vé đã bán/đang giữ khi đổi tổng số lượng.',
    ),
    partial_update=extend_schema(
        summary='Cập nhật một phần hạng vé',
        description='Chủ sự kiện (Organizer) hoặc Admin. Giữ nguyên số vé đã bán/đang giữ khi đổi tổng số lượng.',
    ),
    destroy=extend_schema(
        summary='Xóa hạng vé',
        description='Chủ sự kiện (Organizer) hoặc Admin. Trả 409 nếu hạng vé đã có đơn hàng.',
    ),
)
class TicketTypeViewSet(RefreshHoldsMixin, InventoryViewSet):
    serializer_class = TicketTypeSerializer
    permission_classes = [IsOwnerOrAdminOrReadOnly, IsOrganizerOrReadOnly]

    def get_queryset(self):
        qs = (
            TicketType.objects
            .filter(visible_events_filter(self.request.user, prefix='event__'))
            .select_related('event')
            .order_by('id')
        )

        filters = EventFilterSerializer(data=self.request.query_params.dict())
        filters.is_valid(raise_exception=True)
        event_id = filters.validated_data.get('event')
        if event_id is not None:
            qs = qs.filter(event_id=event_id)
        return qs
