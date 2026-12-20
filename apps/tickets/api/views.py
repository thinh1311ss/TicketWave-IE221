from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsOrganizer
from apps.orders.models import Order
from apps.tickets.models import Ticket
from apps.tickets.services.ticket_service import TicketService
from .serializers import CheckInSerializer, TicketSerializer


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


class TicketCheckInView(APIView):
    """Check in a ticket using its TK code."""

    permission_classes = [IsOrganizer]

    @extend_schema(request=CheckInSerializer, responses={200: TicketSerializer})
    def post(self, request):
        serializer = CheckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ticket = TicketService.check_in(
            ticket_code=serializer.validated_data['code'],
            staff_user=request.user,
        )
        return Response(TicketSerializer(ticket).data, status=status.HTTP_200_OK)