"""Tests de la fiche utilisateur agrégée (API + périmètre)."""
from datetime import date, timedelta
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from academics.models import (
    AnneeScolaire, Classe, Departement, Filiere, Groupe, Institution, Matiere,
)
from courses.models import Cours, InscriptionCours
from locations.models import Pays
from progress.models import HistoriqueActivite, ProgressionApprenant
from users.models import (
    Admin, Apprenant, Formateur, Parent, ResponsableAcademique, UserRole,
)


@override_settings(DEFAULT_INSTITUTION_ID=999999)
class FicheUtilisateurTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.pays = Pays.objects.create(nom='Sénégal', code='SN', iso2='SN')
        cls.inst = Institution.objects.create(nom="Sup'Info", pays=cls.pays)
        cls.autre_inst = Institution.objects.create(nom='Autre établissement', pays=cls.pays)
        cls.annee = AnneeScolaire.objects.create(
            institution=cls.inst,
            annee_format_classique='2025-2026',
            date_debut=date(2025, 10, 1),
            date_fin=date(2026, 7, 31),
            est_active=True,
        )
        cls.annee2 = AnneeScolaire.objects.create(
            institution=cls.inst,
            annee_format_classique='2026-2027',
            date_debut=date(2026, 10, 1),
            date_fin=date(2027, 7, 31),
        )

        cls.role_admin = UserRole.objects.get_or_create(name='Admin')[0]
        cls.role_appr = UserRole.objects.get_or_create(name='Apprenant')[0]
        cls.role_form = UserRole.objects.get_or_create(name='Formateur')[0]
        cls.role_parent = UserRole.objects.get_or_create(name='Parent')[0]
        cls.role_resp = UserRole.objects.get_or_create(name='ResponsableAcademique')[0]

        cls.admin = Admin.objects.create(
            email='admin.fiche@example.com', nom='Admin', prenom='Fiche',
            role=cls.role_admin, institution=cls.inst, is_active=True, is_staff=True,
        )
        cls.admin_autre = Admin.objects.create(
            email='admin.autre@example.com', nom='Autre', prenom='Admin',
            role=cls.role_admin, institution=cls.autre_inst, is_active=True, is_staff=True,
        )

        cls.dept = Departement.objects.create(nom='Informatique', institution=cls.inst)
        cls.dept2 = Departement.objects.create(nom='Gestion', institution=cls.inst)
        cls.filiere = Filiere.objects.create(nom='Génie logiciel', institution=cls.inst, departement=cls.dept)
        cls.filiere2 = Filiere.objects.create(nom='Comptabilité', institution=cls.inst, departement=cls.dept2)

        cls.classe = Classe.objects.create(
            nom='L3 GL', institution=cls.inst, annee_scolaire=cls.annee,
        )
        cls.classe.filieres.add(cls.filiere)
        cls.classe2 = Classe.objects.create(
            nom='L3 Compta', institution=cls.inst, annee_scolaire=cls.annee,
        )
        cls.classe2.filieres.add(cls.filiere2)

        cls.groupe = Groupe.objects.create(
            nom='Groupe A', institution=cls.inst, annee_scolaire=cls.annee, classe=cls.classe,
        )
        cls.groupe2 = Groupe.objects.create(
            nom='Groupe B', institution=cls.inst, annee_scolaire=cls.annee, classe=cls.classe2,
        )

        cls.parent = Parent.objects.create(
            email='parent.fiche@example.com', nom='Parent', prenom='Test',
            role=cls.role_parent, institution=cls.inst, is_active=True,
        )
        cls.enfant = Apprenant.objects.create(
            email='enfant.fiche@example.com', nom='Enfant', prenom='Test',
            role=cls.role_appr, institution=cls.inst, is_active=True,
            matricule='MAT-001', date_naissance=date(2004, 5, 12),
            groupe=cls.groupe, tuteur=cls.parent,
        )
        cls.apprenant_autre_dept = Apprenant.objects.create(
            email='enfant.dept2@example.com', nom='Autre', prenom='Département',
            role=cls.role_appr, institution=cls.inst, is_active=True,
            matricule='MAT-002', groupe=cls.groupe2,
        )
        cls.autre_apprenant = Apprenant.objects.create(
            email='enfant.autre@example.com', nom='Autre', prenom='Établissement',
            role=cls.role_appr, institution=cls.autre_inst, is_active=True,
            matricule='MAT-003',
        )

        cls.formateur = Formateur.objects.create(
            email='formateur.fiche@example.com', nom='Formateur', prenom='Test',
            role=cls.role_form, institution=cls.inst, is_active=True,
        )
        cls.formateur.groupes.add(cls.groupe)
        cls.formateur.institutions.add(cls.inst)

        cls.responsable = ResponsableAcademique.objects.create(
            email='resp.fiche@example.com', nom='Responsable', prenom='Test',
            role=cls.role_resp, institution=cls.inst, is_active=True,
            departement=cls.dept,
        )

        cls.matiere = Matiere.objects.create(nom='Développement web', institution=cls.inst)
        cls.cours = Cours.objects.create(
            titre='Développement web avancé', groupe=cls.groupe, enseignant=cls.formateur,
            matiere=cls.matiere, institution=cls.inst, annee_scolaire=cls.annee,
            date_debut=date.today() - timedelta(days=20), date_fin=date.today() + timedelta(days=20),
        )
        cls.inscription_cours = InscriptionCours.objects.create(
            apprenant=cls.enfant, cours=cls.cours, statut='en_cours',
        )
        cls.progression = ProgressionApprenant.objects.create(
            apprenant=cls.enfant, cours=cls.cours, pourcentage_completion=65.0,
            statut='en_cours', note_moyenne_evaluations=14.5,
        )
        HistoriqueActivite.objects.create(
            apprenant=cls.enfant, type_activite='consultation_cours',
            objet_type='cours', objet_id=cls.cours.pk, description='Consultation du cours',
        )

    def setUp(self):
        self.client = APIClient()

    def _url(self, user):
        return f'/api/v1/users/{user.pk}/fiche/'

    def test_admin_voit_la_fiche_complete_d_un_apprenant(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self._url(self.enfant))
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data['data']
        self.assertEqual(data['identity']['id'], self.enfant.pk)
        self.assertEqual(data['identity']['role_label'], 'Apprenant')
        self.assertEqual(data['role_data']['matricule'], 'MAT-001')
        self.assertEqual(data['role_data']['classe']['nom'], 'L3 GL')
        self.assertEqual(data['stats']['nb_cours'], 1)
        self.assertEqual(data['stats']['progression_moyenne'], 65.0)
        self.assertTrue(data['actions']['can_edit'])
        self.assertTrue(data['actions']['can_toggle_active'])
        self.assertTrue(data['activity']['available'])
        self.assertNotIn('password', str(data))
        self.assertNotIn('activation_token', str(data))

    def test_admin_ne_voit_pas_un_utilisateur_d_un_autre_etablissement(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self._url(self.autre_apprenant))
        self.assertEqual(response.status_code, 404, response.data)

    def test_non_authentifie_refuse(self):
        response = self.client.get(self._url(self.enfant))
        self.assertIn(response.status_code, (401, 403), response.data)

    def test_apprenant_voit_sa_fiche_mais_pas_celle_d_un_autre(self):
        self.client.force_authenticate(user=self.enfant)
        self.assertEqual(self.client.get(self._url(self.enfant)).status_code, 200)
        self.assertEqual(self.client.get(self._url(self.autre_apprenant)).status_code, 404)

    def test_parent_voit_son_enfant_mais_pas_un_autre(self):
        self.client.force_authenticate(user=self.parent)
        self.assertEqual(self.client.get(self._url(self.enfant)).status_code, 200)
        self.assertEqual(self.client.get(self._url(self.apprenant_autre_dept)).status_code, 404)

    def test_formateur_voit_un_apprenant_de_son_groupe(self):
        self.client.force_authenticate(user=self.formateur)
        self.assertEqual(self.client.get(self._url(self.enfant)).status_code, 200)
        self.assertEqual(self.client.get(self._url(self.apprenant_autre_dept)).status_code, 404)

    def test_responsable_est_limite_a_son_departement(self):
        self.client.force_authenticate(user=self.responsable)
        self.assertEqual(self.client.get(self._url(self.enfant)).status_code, 200)
        self.assertEqual(self.client.get(self._url(self.apprenant_autre_dept)).status_code, 404)

    def test_fiche_parent_expose_les_enfants_sans_les_melanger(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self._url(self.parent))
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data['data']
        self.assertEqual(data['identity']['role_label'], 'Parent')
        self.assertEqual(len(data['role_data']['children']), 1)
        self.assertEqual(data['role_data']['children'][0]['id'], self.enfant.pk)
        self.assertEqual(data['stats']['nb_enfants'], 1)

    def test_donnees_manquantes_restent_serialisables(self):
        apprenant_vide = Apprenant.objects.create(
            email='vide.fiche@example.com', nom='Vide', prenom='Test',
            role=self.role_appr, institution=self.inst, is_active=True,
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self._url(apprenant_vide))
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data['data']
        self.assertIsNone(data['role_data']['classe'])
        self.assertEqual(data['stats']['nb_cours'], 0)
        self.assertIsNone(data['stats']['progression_moyenne'])
        self.assertEqual(data['activity']['items'][0]['label'], 'Création du compte')


    def test_admin_voit_les_fiches_formateur_responsable_et_admin(self):
        self.client.force_authenticate(user=self.admin)

        formateur_response = self.client.get(self._url(self.formateur))
        self.assertEqual(formateur_response.status_code, 200, formateur_response.data)
        formateur_data = formateur_response.data['data']
        self.assertEqual(formateur_data['identity']['role_label'], 'Formateur')
        self.assertEqual(formateur_data['stats']['nb_cours'], 1)
        self.assertEqual(formateur_data['role_data']['institutions'][0]['id'], self.inst.pk)

        responsable_response = self.client.get(self._url(self.responsable))
        self.assertEqual(responsable_response.status_code, 200, responsable_response.data)
        responsable_data = responsable_response.data['data']
        self.assertEqual(responsable_data['identity']['role_label'], 'Responsable')
        self.assertEqual(responsable_data['role_data']['departement']['id'], self.dept.pk)
        self.assertEqual(responsable_data['stats']['nb_apprenants'], 1)

        admin_response = self.client.get(self._url(self.admin))
        self.assertEqual(admin_response.status_code, 200, admin_response.data)
        admin_data = admin_response.data['data']
        self.assertEqual(admin_data['identity']['role_label'], 'Admin')
        self.assertIn('date_entree', admin_data['role_data'])
        self.assertIsNotNone(admin_data['account'])

    def test_formateur_ne_peut_pas_voir_un_autre_formateur(self):
        autre_formateur = Formateur.objects.create(
            email='autre.formateur@example.com', nom='Autre', prenom='Formateur',
            role=self.role_form, institution=self.inst, is_active=True,
        )
        self.client.force_authenticate(user=self.formateur)
        self.assertEqual(self.client.get(self._url(autre_formateur)).status_code, 404)

    def test_nombre_de_requetes_borne(self):
        self.client.force_authenticate(user=self.admin)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self._url(self.enfant))
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(queries), 60, [q['sql'] for q in queries])
