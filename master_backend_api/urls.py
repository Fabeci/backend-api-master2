"""
URL configuration for prograppApi project.
"""
from django.contrib import admin
from django.urls import include, path, re_path
from django.conf import settings
from django.conf.urls.static import static
from rest_framework import permissions
from drf_yasg.views import get_schema_view
from drf_yasg import openapi
from users import dashboard_urls
from core.health import healthz
from core.csp import csp_report

schema_view = get_schema_view(
   openapi.Info(
      title="SOMAPRO API",
      default_version='v1',
      description="Documentation interactive de l'API",
      terms_of_service="https://www.google.com/policies/terms/",
      contact=openapi.Contact(email="contact@tonapi.local"),
      license=openapi.License(name="BSD License"),
   ),
   # ✅ SÉCURITÉ : la doc n'est publique qu'en développement. En production,
   # elle n'est accessible qu'aux comptes staff (IsAdminUser).
   public=settings.DEBUG,
   permission_classes=[
       permissions.AllowAny if settings.DEBUG else permissions.IsAdminUser
   ],
)

urlpatterns = [
    path('healthz/', healthz, name='healthz'),
    path('api/v1/security/csp-report/', csp_report, name='csp-report'),
    re_path(r'^swagger(?P<format>\.json|\.yaml)$', schema_view.without_ui(cache_timeout=0), name='schema-json'),
    path('swagger/', schema_view.with_ui('swagger', cache_timeout=0), name='schema-swagger-ui'),
    path('redoc/', schema_view.with_ui('redoc', cache_timeout=0), name='schema-redoc'),
    path('admin/dashboard/', include(dashboard_urls)),  # Dashboards personnalisés (doit être avant admin/)
    path('admin/', admin.site.urls),
    # API v1 — préfixe versionné
    path('api/v1/', include('users.urls')),
    path('api/v1/', include('academics.urls')),
    path('api/v1/', include('locations.urls')),
    path('api/v1/', include('courses.urls_ai')),
    path('api/v1/', include('courses.urls')),
    path('api/v1/', include('collaborations.urls')),
    path('api/v1/', include('evaluations.urls')),
    path('api/v1/', include('progress.urls')),
    path('api/v1/', include('notifications.urls')),
    path('api/v1/', include('resources.urls')),
    path('api/v1/', include('analytics.urls')),
    path('api/v1/', include('parametres.urls')),
    path('api/v1/', include('gamification.urls')),
]

# ✅ Médias servis UNIQUEMENT en développement.
# En production : proxy authentifié ou URLs signées (ne pas exposer /media/).
if settings.DEBUG:
    from core.sentry_debug import sentry_debug

    urlpatterns += [
        path('sentry-debug/', sentry_debug, name='sentry-debug'),
    ]
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)