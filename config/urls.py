from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django_ratelimit.decorators import ratelimit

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
    re_path(r'^(?!static/|api/).*$', spa, name='spa'),
] + static(settings.STATIC_URL, document_root=settings.BASE_DIR / 'static')
