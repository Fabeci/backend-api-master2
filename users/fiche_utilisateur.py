"""Construction de la fiche utilisateur agrégée.

Ce module est volontairement séparé des ViewSets : il centralise la lecture
des relations (rôle, établissement, scolarité, enseignement, famille) et les
règles de périmètre.  L'API ne doit jamais exposer un utilisateur hors du
périmètre de l'appelant, même si son identifiant est deviné.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from django.db.models import Avg, Q, Sum
from django.utils import timezone

from core.rbac import display_role
from core.tenant import default_institution_id

from .models import (
    Admin,
    Apprenant,
    Formateur,
    Parent,
    ResponsableAcademique,
    SuperAdmin,
    User,
)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de sérialisation
# ─────────────────────────────────────────────────────────────────────────────

def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return timezone.localtime(value).isoformat() if timezone.is_aware(value) else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _text(value: Any) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _photo_url(target: User, request=None) -> str | None:
    photo = getattr(target, "photo", None)
    if not photo:
        return None
    try:
        url = photo.url
    except Exception:
        return None
    return request.build_absolute_uri(url) if request is not None else url


def _pays_ref(pays) -> dict | None:
    if not pays:
        return None
    return {
        "id": pays.pk,
        "nom": getattr(pays, "nom", None),
        "code": getattr(pays, "code", None),
    }


def _institution_ref(inst) -> dict | None:
    if not inst:
        return None
    return {
        "id": inst.pk,
        "nom": getattr(inst, "nom", None),
        "ville": getattr(inst, "ville", None),
        "type_institution": getattr(inst, "type_institution", None),
    }


def _annee_ref(annee) -> dict | None:
    if not annee:
        return None
    return {
        "id": annee.pk,
        "libelle": getattr(annee, "annee_format_classique", None) or str(annee),
        "date_debut": _iso(getattr(annee, "date_debut", None)),
        "date_fin": _iso(getattr(annee, "date_fin", None)),
    }


def _classe_ref(classe) -> dict | None:
    if not classe:
        return None
    return {
        "id": classe.pk,
        "nom": getattr(classe, "nom", None),
        "annee_scolaire": _annee_ref(getattr(classe, "annee_scolaire", None)),
    }


def _filiere_ref(filiere) -> dict | None:
    if not filiere:
        return None
    dept = getattr(filiere, "departement", None)
    return {
        "id": filiere.pk,
        "nom": getattr(filiere, "nom", None),
        "departement": {"id": dept.pk, "nom": dept.nom} if dept else None,
    }


def _groupe_ref(groupe) -> dict | None:
    if not groupe:
        return None
    return {
        "id": groupe.pk,
        "nom": getattr(groupe, "nom", None),
        "classe": _classe_ref(getattr(groupe, "classe", None)),
    }


def _user_ref(user) -> dict | None:
    if not user:
        return None
    return {
        "id": user.pk,
        "nom": getattr(user, "nom", None),
        "prenom": getattr(user, "prenom", None),
        "email": getattr(user, "email", None),
        "telephone": getattr(user, "telephone", None),
        "role": display_role(user) or getattr(getattr(user, "role", None), "name", None),
    }


def _matiere_ref(matiere) -> dict | None:
    if not matiere:
        return None
    return {"id": matiere.pk, "nom": getattr(matiere, "nom", None)}


def _cours_ref(cours, progression=None) -> dict:
    groupe = getattr(cours, "groupe", None)
    return {
        "id": cours.pk,
        "titre": getattr(cours, "titre", None) or f"Cours {getattr(cours, 'id', '')}",
        "matiere": _matiere_ref(getattr(cours, "matiere", None)),
        "groupe": _groupe_ref(groupe),
        "enseignant": _user_ref(getattr(cours, "enseignant", None)),
        "statut": getattr(cours, "statut", None),
        "date_debut": _iso(getattr(cours, "date_debut", None)),
        "date_fin": _iso(getattr(cours, "date_fin", None)),
        "progression_pct": (
            round(float(progression.pourcentage_completion), 2)
            if progression is not None and getattr(progression, "pourcentage_completion", None) is not None
            else None
        ),
        "progression_statut": getattr(progression, "statut", None) if progression else None,
    }


def _activity_item(date_value, label: str, description: str = "", source: str = "compte") -> dict | None:
    if not date_value:
        return None
    return {
        "date": _iso(date_value),
        "label": label,
        "description": description or "",
        "source": source,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Chargement et périmètre
# ─────────────────────────────────────────────────────────────────────────────

def _load_target(user_id: int) -> tuple[User | None, str | None]:
    """Charge l'utilisateur dans son modèle de rôle (multi-table inheritance)."""
    base = (
        User.objects.select_related("role", "institution", "pays_residence", "annee_scolaire_active")
        .filter(pk=user_id)
        .first()
    )
    if base is None:
        return None, None

    role = display_role(base)
    model = {
        "Admin": Admin,
        "Apprenant": Apprenant,
        "Formateur": Formateur,
        "Parent": Parent,
        "Responsable": ResponsableAcademique,
        "SuperAdmin": SuperAdmin,
    }.get(role or "")

    if not model:
        return base, role

    queryset = model.objects.select_related(
        "role", "institution", "pays_residence", "annee_scolaire_active"
    )
    if model is Apprenant:
        queryset = queryset.select_related("groupe", "groupe__classe", "tuteur")
    elif model is Formateur:
        queryset = queryset.prefetch_related("institutions", "specialites", "groupes", "groupes__classe")
    elif model is ResponsableAcademique:
        queryset = queryset.select_related("departement")

    target = queryset.filter(pk=user_id).first()
    return (target or base), role


def _effective_institution_id(user) -> int | None:
    return getattr(user, "institution_id", None) or default_institution_id()


def _same_institution(requester, target) -> bool:
    if getattr(requester, "is_superuser", False):
        return True
    rid = _effective_institution_id(requester)
    tid = getattr(target, "institution_id", None)
    return bool(rid and tid and rid == tid)


def _responsable_department_id(user) -> int | None:
    return (
        ResponsableAcademique.objects.filter(pk=user.pk)
        .values_list("departement_id", flat=True)
        .first()
    )


def _formateur_course_ids(user) -> list[int]:
    from courses.models import Cours

    return list(
        Cours.objects.filter(
            Q(enseignant=user) | Q(groupe__enseignants=user)
        ).values_list("id", flat=True).distinct()
    )


def _is_assigned_apprenant(user, apprenant) -> bool:
    from courses.models import InscriptionCours

    if not isinstance(apprenant, Apprenant):
        return False
    if apprenant.groupe_id and Formateur.objects.filter(
        pk=user.pk, groupes__id=apprenant.groupe_id
    ).exists():
        return True
    course_ids = _formateur_course_ids(user)
    if not course_ids:
        return False
    return InscriptionCours.objects.filter(
        apprenant_id=apprenant.pk, cours_id__in=course_ids
    ).exists()


def can_view_fiche(requester, target) -> bool:
    """Applique le périmètre de consultation de la fiche."""
    if not requester or not getattr(requester, "is_authenticated", False) or target is None:
        return False
    if requester.pk == target.pk or getattr(requester, "is_superuser", False):
        return True

    role = display_role(requester)
    if role == "Admin":
        return _same_institution(requester, target)

    if role == "Responsable":
        if isinstance(target, (Admin, SuperAdmin)):
            return False
        dept_id = _responsable_department_id(requester)
        if dept_id and isinstance(target, Apprenant):
            return Apprenant.objects.filter(pk=target.pk).filter(
                Q(groupe__classe__filieres__departement_id=dept_id)
                | Q(groupe__classe__filieres__domaine_etude__departement_id=dept_id)
                | Q(inscription_scolaire__classe__filieres__departement_id=dept_id)
                | Q(inscription_scolaire__classe__filieres__domaine_etude__departement_id=dept_id)
            ).exists()
        if dept_id and isinstance(target, Formateur):
            return Formateur.objects.filter(pk=target.pk).filter(
                Q(groupes__classe__filieres__departement_id=dept_id)
                | Q(groupes__classe__filieres__domaine_etude__departement_id=dept_id)
            ).exists()
        if dept_id and isinstance(target, Parent):
            return Apprenant.objects.filter(tuteur=target).filter(
                Q(groupe__classe__filieres__departement_id=dept_id)
                | Q(groupe__classe__filieres__domaine_etude__departement_id=dept_id)
            ).exists()
        if dept_id and isinstance(target, ResponsableAcademique):
            return _responsable_department_id(target) == dept_id
        # Un responsable sans département conserve le repli établissement,
        # cohérent avec les ViewSets existants. S'il a un département, son
        # périmètre est strictement limité à celui-ci.
        if dept_id:
            return False
        return _same_institution(requester, target)

    if role == "Formateur":
        if isinstance(target, Apprenant):
            return _is_assigned_apprenant(requester, target)
        if isinstance(target, Parent):
            from courses.models import InscriptionCours
            group_ids = list(
                Formateur.objects.filter(pk=requester.pk).values_list("groupes__id", flat=True)
            )
            course_ids = _formateur_course_ids(requester)
            children = Apprenant.objects.filter(tuteur=target)
            return children.filter(
                Q(groupe_id__in=group_ids) | Q(inscriptions_cours__cours_id__in=course_ids)
            ).exists()
        return False

    if role == "Parent":
        return isinstance(target, Apprenant) and target.tuteur_id == requester.pk

    # Apprenant : uniquement sa propre fiche (déjà traitée plus haut).
    return False


# ─────────────────────────────────────────────────────────────────────────────
# Construction des blocs
# ─────────────────────────────────────────────────────────────────────────────

def _identity(target, role: str, request=None) -> dict:
    institution = getattr(target, "institution", None)
    if not institution and isinstance(target, Formateur):
        institution = target.institutions.first()
    return {
        "id": target.pk,
        "nom": _text(getattr(target, "nom", None)),
        "prenom": _text(getattr(target, "prenom", None)),
        "nom_complet": f"{getattr(target, 'prenom', '') or ''} {getattr(target, 'nom', '') or ''}".strip() or "—",
        "email": getattr(target, "email", None),
        "telephone": _text(getattr(target, "telephone", None)),
        "photo": _photo_url(target, request),
        "ville": _text(getattr(target, "ville", None)),
        "pays_residence": _pays_ref(getattr(target, "pays_residence", None)),
        "role": getattr(getattr(target, "role", None), "name", None) or role,
        "role_label": role or "—",
        "institution": _institution_ref(institution),
        "statut": "Actif" if getattr(target, "is_active", False) else "Bloqué",
        "is_active": bool(getattr(target, "is_active", False)),
        "date_joined": _iso(getattr(target, "date_joined", None)),
        "last_login": _iso(getattr(target, "last_login", None)),
        "annee_scolaire": _annee_ref(getattr(target, "annee_scolaire_active", None)),
        "matricule": _text(getattr(target, "matricule", None)),
        "date_naissance": _iso(getattr(target, "date_naissance", None)),
    }


def _apprenant_data(apprenant: Apprenant) -> tuple[dict, dict]:
    from academics.models import Inscription
    from courses.models import InscriptionCours, Participation
    from progress.models import ProgressionApprenant

    inscription = (
        Inscription.objects.filter(apprenant=apprenant)
        .select_related("classe", "filiere", "annee_scolaire")
        .order_by("-id")
        .first()
    )
    classe = getattr(inscription, "classe", None) or getattr(getattr(apprenant, "groupe", None), "classe", None)
    filieres = list(classe.filieres.select_related("departement").all()) if classe else []
    if inscription and getattr(inscription, "filiere", None):
        filieres = [inscription.filiere] + [f for f in filieres if f.pk != inscription.filiere_id]

    inscriptions_cours = list(
        InscriptionCours.objects.filter(apprenant=apprenant)
        .select_related("cours__matiere", "cours__groupe__classe", "cours__enseignant")
        .order_by("-date_inscription")
    )
    progressions = {
        p.cours_id: p
        for p in ProgressionApprenant.objects.filter(apprenant=apprenant).only(
            "cours_id", "pourcentage_completion", "statut", "note_moyenne_evaluations"
        )
    }

    courses = [_cours_ref(i.cours, progressions.get(i.cours_id)) for i in inscriptions_cours[:12]]
    teachers = []
    seen_teachers = set()
    for inscription_cours in inscriptions_cours:
        teacher = getattr(inscription_cours.cours, "enseignant", None)
        if teacher and teacher.pk not in seen_teachers:
            seen_teachers.add(teacher.pk)
            teachers.append(_user_ref(teacher))

    participations = list(
        Participation.objects.filter(apprenant=apprenant)
        .select_related("session__cours")
        .order_by("-session__date_debut")[:8]
    )
    sessions = [
        {
            "id": p.session_id,
            "titre": getattr(p.session, "titre", None),
            "cours": getattr(getattr(p.session, "cours", None), "titre", None),
            "date_debut": _iso(getattr(p.session, "date_debut", None)),
            "statut_presence": p.statut,
        }
        for p in participations
    ]

    tuteur = getattr(apprenant, "tuteur", None)
    role_data = {
        "matricule": _text(getattr(apprenant, "matricule", None)),
        "date_naissance": _iso(getattr(apprenant, "date_naissance", None)),
        "groupe": _groupe_ref(getattr(apprenant, "groupe", None)),
        "classe": _classe_ref(classe),
        "filieres": [_filiere_ref(f) for f in filieres],
        "tuteur": _user_ref(tuteur),
        "inscription": {
            "id": inscription.pk,
            "annee_scolaire": _annee_ref(getattr(inscription, "annee_scolaire", None)),
            "statut": getattr(inscription, "statut", None),
            "statut_paiement": getattr(inscription, "statut_paiement", None),
        } if inscription else None,
    }
    relations = {
        "courses": courses,
        "teachers": teachers,
        "children": [],
        "groups": [_groupe_ref(getattr(apprenant, "groupe", None))] if getattr(apprenant, "groupe", None) else [],
        "sessions": sessions,
    }
    return role_data, relations


def _apprenant_stats(apprenant: Apprenant) -> dict:
    from courses.models import InscriptionCours, Participation
    from progress.models import ProgressionApprenant
    from evaluations.models import PassageEvaluation

    inscriptions = InscriptionCours.objects.filter(apprenant=apprenant)
    nb_cours = inscriptions.count()
    nb_termines = inscriptions.filter(statut="termine").count()
    nb_en_cours = inscriptions.filter(statut="en_cours").count()

    progressions = ProgressionApprenant.objects.filter(apprenant=apprenant)
    progress_agg = progressions.aggregate(
        moyenne=Avg("pourcentage_completion"),
        note=Avg("note_moyenne_evaluations"),
        temps=Sum("temps_total_minutes"),
    )
    passages = PassageEvaluation.objects.filter(
        apprenant=apprenant, statut__in=("soumis", "corrige")
    )
    nb_evaluations = passages.values("evaluation_id").distinct().count()
    participations = Participation.objects.filter(apprenant=apprenant)
    nb_sessions = participations.count()
    nb_presences = participations.filter(statut__in=("present", "retard")).count()

    return {
        "nb_cours": nb_cours,
        "cours_termines": nb_termines,
        "cours_en_cours": nb_en_cours,
        "progression_moyenne": round(float(progress_agg["moyenne"]), 2) if progress_agg["moyenne"] is not None else None,
        "moyenne_generale": round(float(progress_agg["note"]), 2) if progress_agg["note"] is not None else None,
        "nb_evaluations": nb_evaluations,
        "nb_sessions": nb_sessions,
        "nb_presences": nb_presences,
        "taux_presence": round((nb_presences / nb_sessions) * 100, 2) if nb_sessions else None,
        "temps_total_minutes": int(progress_agg["temps"] or 0),
    }


def _formateur_data(formateur: Formateur) -> tuple[dict, dict]:
    from courses.models import Cours, Session
    from evaluations.models import Evaluation

    institutions = [_institution_ref(i) for i in formateur.institutions.all()]
    specialites = [{"id": s.pk, "nom": s.nom} for s in formateur.specialites.all()]
    groupes = [_groupe_ref(g) for g in formateur.groupes.all()]

    courses_qs = (
        Cours.objects.filter(enseignant=formateur)
        .select_related("matiere", "groupe__classe", "enseignant")
        .order_by("-date_debut")
    )
    sessions_qs = (
        Session.objects.filter(formateur=formateur)
        .select_related("cours")
        .order_by("-date_debut")
    )
    evaluations_qs = (
        Evaluation.objects.filter(enseignant=formateur)
        .select_related("cours")
        .order_by("-date_creation")
    )

    role_data = {
        "institutions": institutions,
        "specialites": specialites,
        "groupes": groupes,
    }
    relations = {
        "courses": [_cours_ref(c) for c in courses_qs[:10]],
        "groups": groupes,
        "sessions": [
            {
                "id": s.pk,
                "titre": s.titre,
                "cours": getattr(s.cours, "titre", None),
                "date_debut": _iso(s.date_debut),
                "date_fin": _iso(s.date_fin),
                "statut": s.statut,
            }
            for s in sessions_qs[:8]
        ],
        "evaluations": [
            {
                "id": e.pk,
                "titre": e.titre,
                "cours": getattr(e.cours, "titre", None),
                "statut": "Publiée" if e.est_publiee else "Brouillon",
                "date_creation": _iso(e.date_creation),
            }
            for e in evaluations_qs[:8]
        ],
        "children": [],
    }
    return role_data, relations


def _formateur_stats(formateur: Formateur) -> dict:
    from courses.models import Cours, InscriptionCours, Module, Sequence, Session
    from evaluations.models import Evaluation

    courses = Cours.objects.filter(enseignant=formateur)
    course_ids = list(courses.values_list("id", flat=True))
    return {
        "nb_cours": len(course_ids),
        "nb_apprenants": InscriptionCours.objects.filter(cours_id__in=course_ids).values("apprenant_id").distinct().count() if course_ids else 0,
        "nb_modules": Module.objects.filter(cours_id__in=course_ids).count() if course_ids else 0,
        "nb_sequences": Sequence.objects.filter(module__cours_id__in=course_ids).count() if course_ids else 0,
        "nb_sessions": Session.objects.filter(formateur=formateur).count(),
        "nb_evaluations": Evaluation.objects.filter(enseignant=formateur).count(),
        "nb_groupes": formateur.groupes.count(),
    }


def _responsable_data(responsable: ResponsableAcademique) -> tuple[dict, dict, dict]:
    from academics.models import Classe, Filiere
    from courses.models import Cours
    from .models import Apprenant as ApprenantModel, Formateur as FormateurModel

    dept = getattr(responsable, "departement", None)
    dept_id = getattr(responsable, "departement_id", None)
    filieres = list(Filiere.objects.filter(departement_id=dept_id).select_related("departement")) if dept_id else []
    classes = (
        Classe.objects.filter(Q(filieres__departement_id=dept_id) | Q(filieres__domaine_etude__departement_id=dept_id))
        .select_related("annee_scolaire")
        .distinct()
        if dept_id
        else Classe.objects.none()
    )
    formateurs = (
        FormateurModel.objects.filter(
            Q(groupes__classe__filieres__departement_id=dept_id)
            | Q(groupes__classe__filieres__domaine_etude__departement_id=dept_id)
        ).distinct()
        if dept_id
        else FormateurModel.objects.none()
    )
    apprenants = (
        ApprenantModel.objects.filter(
            Q(groupe__classe__filieres__departement_id=dept_id)
            | Q(groupe__classe__filieres__domaine_etude__departement_id=dept_id)
            | Q(inscription_scolaire__classe__filieres__departement_id=dept_id)
            | Q(inscription_scolaire__classe__filieres__domaine_etude__departement_id=dept_id)
        ).distinct()
        if dept_id
        else ApprenantModel.objects.none()
    )
    cours = Cours.objects.filter(
        Q(departement_id=dept_id) | Q(groupe__classe__filieres__departement_id=dept_id)
    ).distinct() if dept_id else Cours.objects.none()

    role_data = {
        "departement": {"id": dept.pk, "nom": dept.nom, "description": getattr(dept, "description", None)} if dept else None,
        "filieres": [_filiere_ref(f) for f in filieres],
        "classes": [_classe_ref(c) for c in classes],
    }
    relations = {
        "departements": [role_data["departement"]] if role_data["departement"] else [],
        "filieres": role_data["filieres"],
        "classes": role_data["classes"],
        "formateurs": [_user_ref(f) for f in formateurs[:12]],
        "apprenants": [_user_ref(a) for a in apprenants[:12]],
        "courses": [
            _cours_ref(c)
            for c in cours.select_related("matiere", "groupe__classe", "enseignant").order_by("-date_debut")[:10]
        ],
        "children": [],
    }
    stats = {
        "nb_filieres": len(filieres),
        "nb_classes": classes.count(),
        "nb_formateurs": formateurs.count(),
        "nb_apprenants": apprenants.count(),
        "nb_cours": cours.count(),
    }
    return role_data, relations, stats


def _parent_data(parent: Parent) -> tuple[dict, dict, dict]:
    children = list(
        Apprenant.objects.filter(tuteur=parent)
        .select_related("institution", "groupe__classe", "annee_scolaire_active")
    )
    child_refs = []
    for child in children:
        groupe = getattr(child, "groupe", None)
        child_refs.append({
            "id": child.pk,
            "nom": child.nom,
            "prenom": child.prenom,
            "nom_complet": f"{child.prenom or ''} {child.nom or ''}".strip() or "—",
            "matricule": getattr(child, "matricule", None),
            "email": getattr(child, "email", None),
            "statut": "Actif" if child.is_active else "Bloqué",
            "classe": _classe_ref(getattr(groupe, "classe", None)),
            "groupe": _groupe_ref(groupe),
            "institution": _institution_ref(getattr(child, "institution", None)),
            "annee_scolaire": _annee_ref(getattr(child, "annee_scolaire_active", None)),
        })
    return (
        {"children": child_refs},
        {"children": child_refs},
        {"nb_enfants": len(child_refs)},
    )


def _admin_data(admin: Admin) -> tuple[dict, dict]:
    return (
        {
            "date_entree": _iso(getattr(admin, "date_entree", None)),
            "permissions_count": len(getattr(admin, "permissions", None) or []),
        },
        {"children": []},
    )


def _activity(target, role: str) -> dict:
    from progress.models import HistoriqueActivite

    items: list[dict] = []
    created = _activity_item(getattr(target, "date_joined", None), "Création du compte")
    if created:
        items.append(created)
    last_login = _activity_item(getattr(target, "last_login", None), "Dernière connexion")
    if last_login:
        items.append(last_login)

    note = ""
    if role == "Apprenant":
        history = list(
            HistoriqueActivite.objects.filter(apprenant_id=target.pk)
            .order_by("-date_activite")[:15]
        )
        for item in history:
            items.append({
                "date": _iso(item.date_activite),
                "label": item.get_type_activite_display(),
                "description": item.description or "",
                "source": "historique_apprenant",
            })

        # Repli sur les événements analytiques lorsque l'historique historique
        # n'est pas encore alimenté (les deux sources ne sont pas additionnées
        # pour éviter les doublons d'affichage).
        if not history:
            try:
                from analytics.models import LearningEvent
                events = LearningEvent.objects.filter(apprenant_id=target.pk).order_by("-ts")[:15]
                for event in events:
                    items.append({
                        "date": _iso(event.ts),
                        "label": event.get_event_type_display(),
                        "description": (event.payload or {}).get("description", "") if isinstance(event.payload, dict) else "",
                        "source": "analytics",
                    })
            except Exception:
                pass
        note = "Historique d’apprentissage issu des activités réellement enregistrées."
    else:
        note = "Seules la création du compte et la dernière connexion sont disponibles pour ce profil. Aucun journal global des actions administratives n’est encore alimenté."

    items = [i for i in items if i.get("date")]
    items.sort(key=lambda i: i["date"], reverse=True)
    return {
        "available": bool(items),
        "source": "historique_apprenant" if role == "Apprenant" and len(items) > 2 else "compte",
        "note": note,
        "items": items[:20],
    }


def _account(target, requester, role: str) -> dict | None:
    requester_role = display_role(requester)
    allowed = (
        getattr(requester, "is_superuser", False)
        or requester.pk == target.pk
        or requester_role == "Admin"
    )
    if not allowed:
        return None
    return {
        "id": target.pk,
        "role": getattr(getattr(target, "role", None), "name", None) or role,
        "role_label": role,
        "is_active": bool(getattr(target, "is_active", False)),
        "is_staff": bool(getattr(target, "is_staff", False)),
        "is_superuser": bool(getattr(target, "is_superuser", False)),
        "date_joined": _iso(getattr(target, "date_joined", None)),
        "last_login": _iso(getattr(target, "last_login", None)),
        "permissions": list(getattr(target, "permissions", None) or []),
        "groups": list(target.groups.values_list("name", flat=True)),
    }


def _actions(target, requester) -> dict:
    requester_role = display_role(requester)
    is_self = requester.pk == target.pk
    is_admin = bool(getattr(requester, "is_superuser", False) or requester_role == "Admin")
    target_is_admin = isinstance(target, (Admin, SuperAdmin)) or bool(getattr(target, "is_superuser", False))
    same_inst = _same_institution(requester, target)

    return {
        "can_edit": bool(is_admin and same_inst and not getattr(target, "is_superuser", False)),
        "can_toggle_active": bool(is_admin and same_inst and not is_self and not getattr(target, "is_superuser", False)),
        "can_impersonate": bool(
            is_admin
            and same_inst
            and not is_self
            and getattr(target, "is_active", False)
            and not target_is_admin
        ),
        "can_delete": bool(is_admin and same_inst and not is_self and not getattr(target, "is_superuser", False)),
        "can_view_account": bool(is_admin or is_self),
    }


def build_fiche(requester, target, role: str, request=None) -> dict:
    identity = _identity(target, role, request)
    role_data: dict = {}
    relations: dict = {"children": []}
    stats: dict = {}

    if isinstance(target, Apprenant):
        role_data, relations = _apprenant_data(target)
        stats = _apprenant_stats(target)
        if getattr(target, "groupe", None) and target.groupe.classe:
            identity["annee_scolaire"] = _annee_ref(target.groupe.classe.annee_scolaire) or identity["annee_scolaire"]
    elif isinstance(target, Formateur):
        role_data, relations = _formateur_data(target)
        stats = _formateur_stats(target)
    elif isinstance(target, ResponsableAcademique):
        role_data, relations, stats = _responsable_data(target)
    elif isinstance(target, Parent):
        role_data, relations, stats = _parent_data(target)
    elif isinstance(target, (Admin, SuperAdmin)):
        role_data, relations = _admin_data(target)

    return {
        "identity": identity,
        "role_data": role_data,
        "relations": relations,
        "stats": stats,
        "stats_available": bool(stats),
        "activity": _activity(target, role),
        "account": _account(target, requester, role),
        "actions": _actions(target, requester),
    }
