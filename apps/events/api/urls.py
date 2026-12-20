from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import EventViewSet, TicketTypeViewSet, VenueViewSet, ArtistViewSet

router = DefaultRouter()

router.register('events', EventViewSet, basename= 'events')
router.register('ticket-types', TicketTypeViewSet, basename= 'ticket-types')
router.register('venues', VenueViewSet, basename= 'venues')
router.register('artists', ArtistViewSet, basename= 'artists')

urlpatterns = router.urls
