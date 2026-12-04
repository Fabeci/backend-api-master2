"""Collecte des rapports CSP (Content Security Policy)."""
from __future__ import annotations

import json
import logging

from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

logger = logging.getLogger(__name__)


def _client_key(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "")
    return f"csp_report:{ip or 'unknown'}"


@csrf_exempt
@require_POST
@never_cache
def csp_report(request):
    # Les navigateurs envoient un JSON de type application/csp-report.
    # On plafonne la taille et le nombre de rapports pour éviter le spam.
    if len(request.body or b"") > 64 * 1024:
        return HttpResponse(status=413)

    key = _client_key(request)
    count = int(cache.get(key, 0) or 0)
    if count >= 120:
        return HttpResponse(status=204)
    cache.set(key, count + 1, timeout=3600)

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return HttpResponse(status=204)

    report = payload.get("csp-report", payload) if isinstance(payload, dict) else {}
    if isinstance(report, dict):
        safe = {
            "document_uri": report.get("document-uri"),
            "violated_directive": report.get("violated-directive") or report.get("effective-directive"),
            "blocked_uri": report.get("blocked-uri"),
            "source_file": report.get("source-file"),
            "line_number": report.get("line-number"),
            "disposition": report.get("disposition"),
        }
        logger.warning("CSP violation: %s", json.dumps(safe, ensure_ascii=False))

    return JsonResponse({"received": True}, status=202)
