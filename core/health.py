"""Endpoint de santé minimal pour la supervision et les checks de déploiement."""
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache


@never_cache
def healthz(request):
    checks = {"database": "ok", "cache": "ok"}
    status = 200

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        checks["database"] = "error"
        status = 503

    try:
        cache.set("somapro:healthz", "ok", timeout=5)
        if cache.get("somapro:healthz") != "ok":
            raise RuntimeError("cache read failed")
    except Exception:
        checks["cache"] = "error"
        status = 503

    return JsonResponse(
        {"status": "ok" if status == 200 else "degraded", "checks": checks},
        status=status,
    )
