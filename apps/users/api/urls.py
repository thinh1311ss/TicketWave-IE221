from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import RegisterView, LoginView, MeView, UserViewSet

router = DefaultRouter()
router.register('users',UserViewSet,basename='users')

urlpatterns = [
    path('auth/register', RegisterView.as_view(), name = 'register'),
    path('auth/login', LoginView.as_view(), name = 'login'),
    path('auth/refresh', TokenRefreshView.as_view(), name = 'refresh'),
    path('auth/me', MeView.as_view(), name = 'me')
] + router.urls
