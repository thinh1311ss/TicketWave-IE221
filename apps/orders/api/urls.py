from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import CouponViewSet, OrderViewSet, RevenueStatsView

router = DefaultRouter()
router.register('orders', OrderViewSet, basename='orders')
router.register('coupons', CouponViewSet, basename='coupons')

urlpatterns = [
    path('stats/revenue/', RevenueStatsView.as_view(), name='revenue-stats'),
] + router.urls
