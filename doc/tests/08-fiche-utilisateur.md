# Fiche utilisateur centralisée — API et tests

## Endpoint

```http
GET /api/v1/users/<id>/fiche/
Authorization: Token <token>
```

Réponse enveloppée par le format API SOMAPRO :

```json
{
  "success": true,
  "status": 200,
  "message": "Fiche utilisateur récupérée avec succès.",
  "data": {
    "identity": {},
    "role_data": {},
    "relations": {},
    "stats": {},
    "stats_available": true,
    "activity": {},
    "account": {},
    "actions": {}
  }
}
```

## Règles de périmètre

| Profil appelant | Utilisateurs consultables |
|---|---|
| Superuser | Tous |
| Admin | Utilisateurs du même établissement |
| Responsable | Self + utilisateurs de son département (apprenants, formateurs, parents rattachés, responsables du même département) |
| Formateur | Self + apprenants de ses groupes / cours + parents de ces apprenants |
| Apprenant | Self uniquement |
| Parent | Self + ses enfants |

Un utilisateur hors périmètre renvoie **404**, pour ne pas révéler son existence.
Le endpoint ne retourne jamais `password`, `activation_token` ou jeton d’authentification.

## Contenu agrégé

- identité, rôle, établissement, statut, dates, dernière connexion ;
- données spécifiques au rôle (scolarité, enseignement, département, enfants) ;
- relations (cours, enseignants, groupes, séances, évaluations, classes, filières) ;
- statistiques calculées depuis les inscriptions, progressions, évaluations et participations ;
- activité : `HistoriqueActivite` / `LearningEvent` pour un apprenant, création du compte et dernière connexion pour les autres profils ;
- actions autorisées (`can_edit`, `can_toggle_active`, `can_impersonate`, `can_delete`) ;
- compte et permissions uniquement si l’appelant est Admin ou consulte son propre profil.

## Tests exécutés

```bash
DJANGO_SETTINGS_MODULE=master_backend_api.test_settings \
  python manage.py test users
```

Résultat : **21 tests OK**, dont 12 tests dédiés à la fiche :

- fiche complète d’un apprenant ;
- fiches formateur, responsable et admin ;
- accès Admin inter-établissement refusé ;
- accès non authentifié refusé ;
- Apprenant limité à sa propre fiche ;
- Parent limité à ses enfants ;
- Formateur limité à ses groupes / cours ;
- Responsable limité à son département ;
- données manquantes sérialisables ;
- absence de données sensibles ;
- nombre de requêtes SQL borné (moins de 60 requêtes).

## Limites connues

- Il n’existe pas encore de journal global des actions administratives (création/modification de cours, changement de statut, etc.). La fiche affiche uniquement les sources réellement disponibles et l’indique explicitement.
- La page `/utilisateurs/:id` reste accessible depuis l’espace d’administration ; l’API applique néanmoins le périmètre pour les autres rôles.
- Les champs `sexe` et `adresse` ne sont pas présents dans le modèle `User` ; ils ne sont pas inventés.
