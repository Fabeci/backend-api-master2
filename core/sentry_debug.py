"""Endpoint de test Sentry, uniquement disponible en DEBUG."""
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.views.decorators.http import require_GET

import sentry_sdk


@require_GET
@login_required
def sentry_debug(request):
    if not (request.user.is_staff or request.user.is_superuser):
        raise PermissionDenied("Accès réservé aux administrateurs.")

    sentry_sdk.capture_message(
        "SOMAPRO — test manuel de l'intégration Sentry",
        level="error",
    )
    raise RuntimeError(
        "SOMAPRO — exception volontaire du endpoint de test Sentry (DEBUG uniquement)."
    )
