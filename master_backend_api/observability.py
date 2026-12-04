"""Initialisation de la supervision centralisée (Sentry).

L'application reste entièrement fonctionnelle si ``SENTRY_DSN`` est absent :
dans ce cas l'initialisation est simplement ignorée.
"""
from __future__ import annotations

import logging

from django.conf import settings

logger = logging.getLogger(__name__)
_initialized = False


def init_sentry() -> None:
    global _initialized
    if _initialized:
        return

    dsn = str(getattr(settings, "SENTRY_DSN", "") or "").strip()
    if not dsn:
        return

    try:
        import sentry_sdk
        from sentry_sdk.integrations.celery import CeleryIntegration
        from sentry_sdk.integrations.django import DjangoIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration
        from sentry_sdk.integrations.redis import RedisIntegration

        traces = float(getattr(settings, "SENTRY_TRACES_SAMPLE_RATE", 0) or 0)
        profiles = float(getattr(settings, "SENTRY_PROFILE_SESSION_SAMPLE_RATE", 0) or 0)
        options = {
            "dsn": dsn,
            "environment": getattr(settings, "SENTRY_ENVIRONMENT", "development"),
            "release": getattr(settings, "SENTRY_RELEASE", None) or None,
            "integrations": [
                DjangoIntegration(),
                CeleryIntegration(),
                RedisIntegration(),
                LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
            ],
            "traces_sample_rate": max(0.0, min(traces, 1.0)),
            "send_default_pii": False,
            "data_collection": {"user_info": False},
            "attach_stacktrace": True,
            "max_request_body_size": "never",
        }
        if profiles > 0:
            options["profile_session_sample_rate"] = max(0.0, min(profiles, 1.0))
            options["profile_lifecycle"] = getattr(settings, "SENTRY_PROFILE_LIFECYCLE", "trace")

        sentry_sdk.init(**options)
        _initialized = True
        logger.info("Sentry initialisé (environnement=%s).", options["environment"])
    except Exception:
        logger.exception("Initialisation Sentry impossible ; poursuite sans supervision distante.")
