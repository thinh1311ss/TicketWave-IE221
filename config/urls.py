from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def project_status(request):
    if settings.MISSING_MODULES:
        return JsonResponse({
            'project': 'TicketWave',
            'status': 'setup',
            'missing_modules': len(settings.MISSING_MODULES),
            'hint': 'Run python config/integration.py to list missing files.',
        })
    return JsonResponse({'project': 'TicketWave', 'status': 'ready', 'docs': '/api/docs/'})


urlpatterns = [path('', project_status, name='project-status')]

if not settings.MISSING_MODULES:
    urlpatterns += [
        path('admin/', admin.site.urls),
        path('api/v1/', include('apps.users.api.urls')),
        path('api/v1/', include('apps.events.api.urls')),
        path('api/v1/', include('apps.orders.api.urls')),
        path('api/v1/', include('apps.tickets.api.urls')),
        path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
        path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger'),
    ]
