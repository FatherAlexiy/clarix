from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django_ratelimit.decorators import ratelimit
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from .views import health, spa

handler429 = 'config.views.ratelimited_error'

# лимит на вход в /admin/ (в проде путь стоит сменить/закрыть по IP)
_admin_conf = settings.RATE_LIMITS.get('admin_login', {})
admin.site.login = ratelimit(key='ip', rate=_admin_conf.get('rate'), method='POST', block=True)(
    admin.site.login
)


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('apps.users.urls')),
    path('api/notes/', include('apps.notes.urls')),
    path('api/health/', health, name='health'),
    path('api/schema/', SpectacularAPIView.as_view(), name='api-schema'),
    path(
        'api/schema/swagger-ui/',
        SpectacularSwaggerView.as_view(url_name='api-schema'),
        name='api-schema-swagger-ui',
    ),
    re_path(r'^(?!static/|api/).*$', spa, name='spa'),
] + static(settings.STATIC_URL, document_root=settings.BASE_DIR / 'static')
