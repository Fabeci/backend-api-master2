#!/usr/bin/env python3
"""Exporte la base SQLite SOMAPRO vers une fixture JSON UTF-8 fiable.

Usage (depuis backend-api-master2/) :
    python scripts/migration/export_sqlite_fixture.py --output ../backups/sqlite.json

La redirection stdout de Windows/PowerShell peut corrompre les accents ; ce
script écrit directement dans le fichier en UTF-8.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

os.environ["DB_ENGINE"] = "sqlite"
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "master_backend_api.settings")

import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402


EXCLUDED_APPS = (
    "contenttypes",
    "auth.permission",
    "auth.group",
    "sessions",
    "admin",
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, help="Chemin du fichier JSON à créer")
    args = parser.parse_args()

    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    with output.open("w", encoding="utf-8", newline="\n") as handle:
        call_command(
            "dumpdata",
            *sum((["--exclude", app] for app in EXCLUDED_APPS), []),
            "--indent",
            "2",
            stdout=handle,
        )

    # SQLite accepte des téléphones plus longs que le champ Django (15).
    payload = json.loads(output.read_text(encoding="utf-8"))
    changed = 0
    for obj in payload:
        fields = obj.get("fields", {})
        for key, value in list(fields.items()):
            if "telephone" in key.lower() and isinstance(value, str) and len(value) > 15:
                fields[key] = "".join(value.split())[:15]
                changed += 1
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Fixture SQLite exportée : {output} ({len(payload)} objets, {changed} téléphone(s) normalisé(s)).")


if __name__ == "__main__":
    main()
