# master_backend_api/test_settings.py
"""
Réglages pour exécuter la suite de tests SANS Redis ni services externes.

Usage :
    DJANGO_SETTINGS_MODULE=master_backend_api.test_settings \
        python manage.py test ...

Le module réutilise les réglages de production/développement puis remplace
uniquement les briques d'infrastructure par des implémentations en mémoire.
Cela permet de lancer les tests sur un poste sans Docker/Redis, tout en
gardant le même code applicatif et la même base SQLite de test.
"""
from .settings import *  # noqa: F401,F403

# ── Base de données : SQLite isolée pour les tests ───────────────────────────
# Les tests ne doivent dépendre ni d'un serveur PostgreSQL local ni des données
# de développement. Le moteur réel (PostgreSQL) reste celui de l'application.
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
        'OPTIONS': {'timeout': 30},
    }
}

# ── Cache / channels : tout en mémoire ──────────────────────────────────────
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'somapro-tests',
    }
}

CHANNEL_LAYERS = {
    'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'},
}

# ── Celery : exécution synchrone, sans broker ──────────────────────────────
CELERY_BROKER_URL = 'memory://'
CELERY_RESULT_BACKEND = 'cache+memory://'
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# ── Supervision : aucun événement de test envoyé à Sentry ─────────────────
SENTRY_DSN = ''
SENTRY_ENVIRONMENT = 'test'

# ── Anti-robot : jamais d'appel réseau Google pendant les tests ─────────────
RECAPTCHA_ENABLED = False

# ── MFA : neutralisée pour les tests métier (les tests MFA la réactivent) ────
MFA_ENFORCED_ROLES = []

# ── Email : SMTP réel si EMAIL_REAL_ENABLED=True, sinon boîte mémoire ────────
from decouple import config as _env  # noqa: E402

if _env('EMAIL_REAL_ENABLED', default=False, cast=bool):
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Les erreurs SMTP doivent être visibles dans les logs (le wrapper ne casse pas la création).
EMAIL_FAIL_SILENTLY = False
