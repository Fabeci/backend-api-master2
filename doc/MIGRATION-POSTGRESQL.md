# Migration SOMAPRO vers PostgreSQL

## Résumé

| Environnement | Base |
|---|---|
| Développement local | **PostgreSQL 16+** |
| Production Docker | **PostgreSQL 16** |
| Tests automatisés / CI | SQLite isolé, uniquement pour ne pas dépendre d'un serveur |

Le moteur par défaut de l'application est maintenant PostgreSQL :
`DB_ENGINE` vaut `postgres` si la variable n'est pas fournie.

## Configuration locale

Le fichier `backend-api-master2/.env` contient :

```dotenv
DB_ENGINE=postgres
POSTGRES_DB=somapro
POSTGRES_USER=somapro
POSTGRES_PASSWORD=
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5433
```

Deux options locales sont possibles :

### A. Cluster local dédié (Windows, sans Docker)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-local-postgres.ps1
```

Le script initialise `.postgres-data/` au premier lancement et démarre
PostgreSQL sur `127.0.0.1:5433`. Il n'utilise pas le service PostgreSQL global
(port 5432), afin de ne pas écraser une base existante.

`start-local.ps1` appelle automatiquement ce script.

### B. Docker Compose

Le service `postgres` du `docker-compose.yml` écoute sur le port hôte **5433**
et utilise une base/role `somapro`. Le backend Docker reçoit automatiquement
`POSTGRES_HOST=postgres` et le mot de passe de développement défini dans le
compose.

## Migration des données existantes

Depuis SQLite vers PostgreSQL, utiliser les deux scripts dédiés :

```bash
# 1. Export UTF-8 fiable depuis SQLite (sans redirection PowerShell)
python scripts/migration/export_sqlite_fixture.py \
  --output ../backups/somapro-sqlite.json

# 2. Schéma PostgreSQL
python manage.py migrate --noinput

# 3. Import + suspension des signaux + remise à zéro des séquences
python scripts/migration/load_postgres_fixture.py \
  --fixture ../backups/somapro-sqlite.json
```

Ces scripts :

- écrivent directement le JSON en UTF-8 (les redirections stdout Windows
  peuvent altérer les accents) ;
- suspendent les `post_save` de notifications/gamification pendant `loaddata` ;
- resynchronisent les séquences PostgreSQL après l'import de clés primaires ;
- normalisent les anciens numéros de téléphone SQLite dépassant
  `max_length=15`.

La migration locale a été exécutée : **13 utilisateurs, 6 apprenants et 2 cours**
ont été vérifiés à l'identique entre SQLite et PostgreSQL.

## Production

`backend-api-master2/deploy/docker-compose.prod.yml` utilise déjà
`postgres:16-alpine`, `DB_ENGINE=postgres` et le volume `pgdata`.

Sur un **cPanel sans PostgreSQL**, il n'est pas possible de basculer uniquement
en changeant `DB_ENGINE` : il faut soit une offre PostgreSQL cPanel, soit
héberger le backend sur le VPS Docker. MySQL reste supporté explicitement avec
`DB_ENGINE=mysql`.
