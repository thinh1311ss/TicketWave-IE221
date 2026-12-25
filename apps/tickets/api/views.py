from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsOrganizer
from apps.orders.models import Order
from apps.tickets.models import Ticket
from apps.tickets.services.ticket_service import TicketService
from .serializers import CheckInSerializer, TicketSerializer


@extend_schema(
    tags=['Tickets'],
    summary='Lấy danh sách vé của tôi',
    description='Trả về các vé thuộc đơn hàng đã thanh toán của tài khoản đang đăng nhập.',
)
class MyTicketsView(generics.ListAPIView):
    """List the signed-in user's tickets and check-in codes."""

    serializer_class = TicketSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            Ticket.objects
            .filter(
                order_item__order__user=self.request.user,
                order_item__order__status=Order.Status.PAID,
            )
            .select_related(
                'order_item__order',
                'order_item__ticket_type__event__venue',
                'checked_in_by',
            )
            .order_by('-order_item__order__paid_at', 'id')
        )


@extend_schema(tags=['Tickets'])
class TicketCheckInView(APIView):
    """Check in a ticket using its TK code."""

    permission_classes = [IsOrganizer]
    throttle_scope = 'check_in'

    @extend_schema(
        summary='Check-in vé bằng mã TK',
        description='Organizer của sự kiện hoặc Admin quét mã TK để đánh dấu vé đã sử dụng (chỉ 1 lần). Dùng mã trả về ở tickets_issued sau khi thanh toán đơn.',
        request=CheckInSerializer,
        responses={200: TicketSerializer},
        examples=[
            OpenApiExample(
                'Mã vé mẫu',
                value={'code': 'TK012345ABCD'},
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        serializer = CheckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ticket = TicketService.check_in(
            ticket_code=serializer.validated_data['code'],
            staff_user=request.user,
        )
        return Response(TicketSerializer(ticket).data, status=status.HTTP_200_OK)
