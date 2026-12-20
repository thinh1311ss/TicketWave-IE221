from django.urls import path

from .views import MyTicketsView, TicketCheckInView

urlpatterns = [
    path('my-tickets/', MyTicketsView.as_view(), name='my-tickets'),
    path('tickets/check-in/', TicketCheckInView.as_view(), name='ticket-check-in'),
]