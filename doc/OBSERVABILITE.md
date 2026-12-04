# Supervision et observabilité — SOMAPRO

## Ce qui est actif

- logs JSON sur la sortie standard ;
- identifiant de requête `X-Request-ID` ;
- endpoint de santé `GET /healthz/` ;
- Sentry optionnel pour les exceptions Django et Celery.

## Endpoint de santé

```http
GET /healthz/
```

Réponse :

```json
{
  "status": "ok",
  "checks": {
    "database": "ok",
    "cache": "ok"
  }
}
```

Le endpoint renvoie `503` si PostgreSQL ou le cache est indisponible.

## Sentry

Créer un projet Sentry puis renseigner dans `.env` :

```dotenv
SENTRY_DSN=https://...
SENTRY_ENVIRONMENT=production
SENTRY_RELEASE=somapro@1.8.0
SENTRY_TRACES_SAMPLE_RATE=0.05
SENTRY_PROFILE_SESSION_SAMPLE_RATE=0
SENTRY_PROFILE_LIFECYCLE=trace
```

Sans `SENTRY_DSN`, l'initialisation est ignorée : aucun impact sur le fonctionnement.

Les intégrations activées sont :

- Django ;
- Celery ;
- Redis ;
- logging Python.

Les données personnelles ne sont pas envoyées par défaut (`send_default_pii=False`) et le corps des requêtes n'est pas transmis à Sentry.

## Identifiant de requête

Chaque réponse contient :

```http
X-Request-ID: <identifiant>
```

Le même identifiant est injecté dans le contexte des logs et dans les tags Sentry. Il permet de relier un incident à une requête précise.

## Logs

Les logs sont écrits en JSON sur stdout. Exemple :

```json
{
  "time": "2026-11-12T01:58:28+0000",
  "level": "ERROR",
  "logger": "courses.views",
  "message": "Échec de sauvegarde",
  "request_id": "1d6e805b9c704736b5ee8cb71b6ec117"
}
```

Ne jamais journaliser :

- mots de passe ;
- tokens ;
- secrets TOTP ;
- coordonnées bancaires ;
- données médicales.

## Alertes recommandées

- erreurs `500` ;
- pics de `401`, `403`, `429` ;
- échecs répétés de login ou de MFA ;
- base ou cache indisponible ;
- espace disque ;
- certificat TLS proche de l'expiration.

## Docker

Les logs stdout sont déjà collectés par Docker. Pour une centralisation plus
complète, ajouter Promtail/Loki et Grafana, puis brancher les alertes sur les
niveaux `ERROR` et les métriques de disponibilité.

## Stack Loki + Promtail + Grafana (optionnelle)

Fichiers :

- `deploy/docker-compose.observability.yml`
- `deploy/observability/loki/loki-config.yml`
- `deploy/observability/promtail/promtail-config.yml`
- `deploy/observability/grafana/provisioning/`

Démarrage avec la production :

```bash
cd backend-api-master2
GRAFANA_ADMIN_PASSWORD='un-mot-de-passe-fort' \
docker compose \
  -f deploy/docker-compose.prod.yml \
  -f deploy/docker-compose.observability.yml \
  --env-file deploy/.env.prod up -d
```

Grafana n'écoute que sur `127.0.0.1:3000` sur le serveur. Pour y accéder
depuis un poste d'administration, utiliser un tunnel SSH :

```bash
ssh -L 3000:127.0.0.1:3000 user@serveur
```

Puis ouvrir `http://localhost:3000`.

Le dashboard « SOMAPRO — Supervision » est provisionné automatiquement avec :

- erreurs HTTP 500 ;
- erreurs applicatives ;
- tentatives limitées `429` ;
- flux de logs.

### Alertes à configurer dans Grafana

Créer des règles d'alerte sur les requêtes Loki suivantes :

```logql
sum(count_over_time({service="backend"} | json | level=~"ERROR|CRITICAL" [5m]))
```

```logql
sum(count_over_time({service="backend"} |= "500" [5m]))
```

```logql
sum(count_over_time({service="backend"} |= "429" [5m]))
```

Seuils conseillés :

| Alerte | Seuil |
|---|---|
| Erreurs applicatives | > 5 en 5 min |
| Erreurs HTTP 500 | > 1 en 5 min |
| Tentatives limitées | > 20 en 5 min |
| Absence de logs | 10 min sans événement backend |
| Healthcheck | `/healthz/` différent de 200 |

Configurer ensuite un contact point e-mail ou Slack dans Grafana.

## Test manuel Sentry en développement

La route suivante n'est enregistrée que si `DEBUG=True` :

```http
GET /sentry-debug/
```

Elle exige une session Django et un compte `is_staff` ou superuser.

1. ouvrir `http://localhost:8000/admin/` ;
2. se connecter avec le compte admin ;
3. ouvrir `http://localhost:8000/sentry-debug/` ;
4. l'erreur 500 est volontaire et doit apparaître dans Sentry.

En production (`DEBUG=False`), la route n'existe pas.
