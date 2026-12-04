#!/usr/bin/env python3
"""Charge une fixture JSON dans PostgreSQL sans déclencher les signaux métier.

Usage (depuis backend-api-master2/, avec DB_ENGINE=postgres dans .env) :
    python scripts/migration/load_postgres_fixture.py --fixture ../backups/sqlite.json

Les fixtures brutes de Django ne doivent pas envoyer de notifications ni créer
de lignes de gamification. Après l'import, les séquences PostgreSQL sont
resynchronisées pour éviter les collisions de clés primaires.
"""
from __future__ import annotations

import argparse
import io
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "master_backend_api.settings")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", required=True)
    args = parser.parse_args()

    django.setup()

    from django.core.management import call_command
    from django.db import connection
    from django.db.models.signals import post_save

    # Importe les modules pour charger les receivers avant de les suspendre.
    import gamification.signals  # noqa: F401
    import notifications.signals  # noqa: F401

    saved_receivers = list(post_save.receivers)
    post_save.receivers.clear()
    try:
        call_command("loaddata", args.fixture, verbosity=1)

        app_labels = [
            "auth", "authtoken", "users", "academics", "courses", "evaluations",
            "progress", "analytics", "notifications", "resources", "collaborations",
            "feedback", "gamification", "locations", "parametres", "account",
            "socialaccount", "django_celery_beat", "django_celery_results",
        ]
        sql = call_command(
            "sqlsequencereset", *app_labels, database="default", stdout=io.StringIO()
        )
        with connection.cursor() as cursor:
            cursor.execute(sql)
    finally:
        post_save.receivers = saved_receivers

    print("Fixture chargée dans PostgreSQL et séquences réinitialisées.")


if __name__ == "__main__":
    main()
