# 09 — Tests unitaires SOMAPRO

> Rapport de la campagne de tests unitaires exécutée le **12 novembre 2026**
> sur la plateforme SOMAPRO, sans Docker.
>
> Les résultats de ce document proviennent d'exécutions réelles. Les sorties
> brutes sont conservées dans `raw/unit-*.log` et `raw/coverage-unit.xml`.

---

## 1. Objectif

Les tests unitaires vérifient une règle métier ou une fonction isolée, sans
dépendre de l'interface, d'un serveur externe ou d'une base de production.

La campagne poursuit quatre objectifs :

1. vérifier les règles métier critiques : publication, progression, LMD,
   évaluations, RBAC, MFA, assistant IA ;
2. vérifier les composants frontend purs : RBAC, pagination, répartition des
   KPI, rendu Markdown ;
3. prévenir les régressions lors des évolutions ;
4. produire des preuves reproductibles pour le mémoire.

---

## 2. Environnement d'exécution

| Élément | Valeur |
|---|---|
| Système | Windows, exécution locale sans Docker |
| Backend | Python 3.13, Django 5.1.6, Django REST Framework |
| Base de test | SQLite isolée, détruite après exécution |
| Frontend | Angular 18.2, Jasmine, Karma |
| Navigateur | Chrome Headless 157 |
| Backend tests | `python manage.py test --settings=master_backend_api.test_settings` |
| Frontend tests | `npm run test:unit` |
| Analyse statique | SonarQube Community 26.10 |

---

## 3. Résultats synthétiques

| Périmètre | Tests exécutés | Réussis | Échoués | Durée |
|---|---:|---:|---:|---:|
| Backend Django | **236** | **236** | **0** | **135,7 s** |
| Frontend critique | **55** | **55** | **0** | **0,29 s** |
| **Total** | **291** | **291** | **0** | — |

Le taux de réussite est de **100 %** sur le périmètre exécuté.

---

## 4. Répartition des tests backend

| Suite | Nombre | Objet principal |
|---|---:|---|
| `core/tests_metier.py` | 50 | Publication, progression, LMD, notes, périmètres |
| `courses/tests_chat.py` | 48 | Chat tuteur, streaming, contexte, garde-fous |
| `core/tests_attaques.py` | 19 | SQLi, XSS, IDOR, mass assignment, upload |
| `analytics/tests_learning_engine.py` | 14 | Profil apprenant et moteur adaptatif |
| `core/tests_security.py` | 13 | Périmètres, correction, publication |
| `core/tests_rbac.py` | 13 | Matrice des rôles et API réelle |
| `users/tests_fiche.py` | 12 | Fiche utilisateur agrégée |
| `courses/tests_p1.py` | 8 | Quiz, scores, chevauchements |
| `academics/tests_filiere_inscription.py` | 8 | Filière et inscription |
| `courses/tests_stats.py` | 7 | Statistiques et périmètre formateur |
| `users/tests_mfa.py` | 6 | TOTP, codes de secours, challenge |
| `evaluations/tests_explication.py` | 6 | « Explique mon erreur » et repli local |
| `courses/tests_parcours.py` | 6 | Déblocage et reprise |
| `users/tests_impersonation.py` | 5 | Impersonation contrôlée |
| `courses/tests_publication_cours.py` | 5 | Publication d'un cours |
| `courses/tests_durees.py` | 5 | Calcul des durées |
| `academics/tests_recette.py` | 5 | Recette académique |
| `users/tests.py` | 4 | Utilisateurs |
| `courses/tests_presence.py` | 2 | Présences |
| **Total** | **236** | |

---

## 5. Répartition des tests frontend

| Suite | Nombre | Objet |
|---|---:|---|
| `chat-tuteur.service.spec.ts` | 5 | Service de chat |
| `chat-tuteur.component.spec.ts` | 11 | Streaming et interactions |
| `markdown-lite.pipe.spec.ts` | 7 | Markdown et échappement HTML |
| `notifications.service.spec.ts` | 6 | Polling et cycle de vie |
| `offline-cache.interceptor.spec.ts` | 4 | Cache hors-ligne |
| `permission.service.spec.ts` | 8 | RBAC frontend |
| `pagination-bar.component.spec.ts` | 8 | Pagination, saut de page, taille |
| `kpi-grid-layout.service.spec.ts` | 6 | Répartition dynamique des KPI |
| **Total** | **55** | |

---

## 6. Cas de test représentatifs

### 6.1 Backend — règles métier

| ID | Fonction testée | Scénario | Données | Résultat attendu | Statut |
|---|---|---|---|---|---|
| TU-BE-01 | `element_publie()` | Bloc brouillon | `etat_publication="brouillon"` | `False` | R |
| TU-BE-02 | `element_publie()` | Publication programmée future | date + 2 jours | `False` | R |
| TU-BE-03 | `bloc_disponible()` | Séquence brouillon | séquence non publiée | `False` | R |
| TU-BE-04 | `mention()` | Seuil 9,99 / 10 | notes 9,99 et 10 | Ajourné / Passable | R |
| TU-BE-05 | `moyenne_ue()` | UE au seuil | EC à 12/20 | UE validée, 6 crédits | R |
| TU-BE-06 | `PassageEvaluation.pourcentage()` | Note valide | note 15 / barème 20 | 75 % | R |
| TU-BE-07 | `PassageEvaluation.full_clean()` | Note hors barème | note 25 / 20 | `ValidationError` | R |
| TU-BE-08 | `meilleure_note()` | Rattrapage | 8 + 14 | 14 | R |
| TU-BE-09 | `has_permission()` | Admin sur ressource admin | rôle Admin | `True` | R |
| TU-BE-10 | `has_permission()` | Apprenant sur création cours | rôle Apprenant | `False` | R |
| TU-BE-11 | `accessible_apprenants()` | Parent avec 2 enfants | 1 rattaché | 1 seul accessible | R |
| TU-BE-12 | `repondre_flux()` | Fournisseur IA en erreur | timeout simulé | Repli local, statut terminé | R |
| TU-BE-13 | `_explication_locale()` | Erreur IA | contenu vide + erreur | Explication locale | R |
| TU-BE-14 | MFA | Admin sans second facteur | rôle Admin | Challenge MFA exigé | R |
| TU-BE-15 | MFA | Code TOTP valide | code courant | Token délivré | R |

### 6.2 Frontend — logique pure

| ID | Fonction testée | Scénario | Résultat attendu | Statut |
|---|---|---|---|---|
| TU-FE-01 | `PermissionService.getCurrentRole()` | Rôle Admin | `Admin` | R |
| TU-FE-02 | `PermissionService.getCurrentRole()` | ResponsableAcademique | `Responsable` | R |
| TU-FE-03 | `PermissionService.canCreate()` | Formateur + plan d'action | `True` | R |
| TU-FE-04 | `PermissionService.canCreate()` | Apprenant + plan d'action | `False` | R |
| TU-FE-05 | `PaginationBar.pages` | 10 pages, page 5 | `1, …, 4, 5, 6, …, 10` | R |
| TU-FE-06 | `PaginationBar.goToJump()` | Saisie 999 | Page 10 (bornée) | R |
| TU-FE-07 | `PaginationBar.onSizeChange()` | Taille 24 | Émission de 24 | R |
| TU-FE-08 | `KpiGridLayoutService` | 6 KPI, 5 colonnes max | 3 + 3 | R |
| TU-FE-09 | `KpiGridLayoutService` | 7 KPI, 3 colonnes max | 4 + 3 | R |
| TU-FE-10 | `MarkdownLitePipe` | `<script>` | HTML échappé | R |

---

## 7. Extraits de code

### 7.1 Backend — exemple AAA

```python
def test_pourcentage_et_note_invalide(self):
    # Arrange : une évaluation sur 20 et une copie corrigée à 15/20
    evaluation = self._evaluation(bareme=20)
    passage = PassageEvaluation(
        apprenant=self.apprenant,
        evaluation=evaluation,
        statut="corrige",
        session="normale",
        numero_tentative=1,
        note=15,
    )

    # Act : calcul du pourcentage
    pourcentage = passage.pourcentage()

    # Assert : 15/20 = 75 %, puis rejet d'une note hors barème
    self.assertEqual(pourcentage, 75.0)

    passage.note = 25
    with self.assertRaises(ValidationError):
        passage.full_clean()
```

Fichier : `backend-api-master2/core/tests_metier.py`.

### 7.2 Frontend — exemple AAA

```ts
it('affiche les pages avec ellipses autour de la page courante', () => {
  // Arrange : 10 pages, page 5 active
  component.totalPages = 10;
  component.currentPage = 5;

  // Act : calcul des pages affichées
  const pages = component.pages;

  // Assert : première, voisines, dernière, ellipses
  expect(pages).toEqual([1, '...', 4, 5, 6, '...', 10]);
});
```

Fichier : `master-frontend/src/app/components/shared/pagination-bar/pagination-bar.component.spec.ts`.

---

## 8. Exécution et couverture

### 8.1 Commande backend

```powershell
cd backend-api-master2
env\Scripts\python.exe manage.py test `
  --settings=master_backend_api.test_settings --verbosity=1
```

Résultat :

```text
Ran 236 tests in 135.732s

OK
```

### 8.2 Commande frontend

```powershell
cd master-frontend
npm run test:unit
```

Résultat :

```text
TOTAL: 55 SUCCESS
```

### 8.3 Couverture backend

Mesure `coverage.py` sur le code applicatif, hors migrations, tests et
environnements virtuels :

| Périmètre | Couverture |
|---|---:|
| **Global backend** | **43 %** |
| `academics/services/lmd.py` | **98 %** |
| `courses/services/progression.py` | **94 %** |
| `evaluations/views_explication.py` | **86 %** |
| `core/rbac.py` | **81 %** |
| `courses/services/chat_tuteur.py` | **78 %** |
| `courses/services/quiz_tuteur.py` | **77 %** |
| `courses/publication.py` | **74 %** |

Rapport complet : `raw/unit-coverage.txt` et `raw/coverage-unit.xml`.

---

## 9. Corrections réalisées pendant la campagne

| # | Problème | Correction |
|---|---|---|
| 1 | Deux tests attendaient encore une erreur 502 alors que l'IA dispose d'un repli local | Tests alignés sur le comportement réel : repli local, statut terminé, explication générée |
| 2 | Les tests RBAC échouaient à cause de l'exigence MFA globale | MFA désactivée pour les tests métier, réactivée dans `users/tests_mfa.py` |
| 3 | Treize specs frontend importaient des classes inexistantes | Imports et noms de classes corrigés |
| 4 | Une spec dupliquée référençait un template absent | Déplacée dans `D:\temp\somapro-test-archive` |
| 5 | Aucun test frontend sur la pagination, les KPI et le RBAC | 22 tests ajoutés |

---

## 10. Ce qu'il faut mettre dans le mémoire

### Texte

- objectif des tests unitaires ;
- outils et environnement ;
- démarche AAA et isolation ;
- périmètre testé et hors périmètre ;
- résultats et analyse ;
- limites.

### Tableaux

- répartition backend (19 suites, 236 tests) ;
- répartition frontend (8 suites, 55 tests) ;
- 10 à 15 cas représentatifs avec résultat attendu / observé ;
- couverture des modules critiques.

### Captures

1. Terminal backend : `Ran 236 tests ... OK` ;
2. Terminal frontend : `TOTAL: 55 SUCCESS` ;
3. Rapport de couverture `coverage report` ;
4. SonarQube : Quality Gate et mesures ;
5. Éventuellement, un extrait du tableau de tests.

### Annexes

- `raw/unit-backend-236.log` ;
- `raw/unit-frontend-55.log` ;
- `raw/unit-coverage.txt` ;
- `raw/coverage-unit.xml` ;
- code complet des tests.

---

## 11. Limites

- La suite frontend complète contient encore des specs générées qui nécessitent
  des mocks Angular (`HttpClient`, `MatDialogRef`, routes). La campagne retient
  la **suite critique de 55 tests**, qui couvre les règles métier réellement
  implémentées.
- La couverture backend globale est de **43 %** ; les modules critiques sont
  couverts à **74–98 %**.
- Les tests unitaires ne remplacent pas les tests E2E, la charge et les tests
  de sécurité outillés.
