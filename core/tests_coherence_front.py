"""Cohérence entre ce que l'API annonce au frontend et ce qu'elle applique."""
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APIClient

from courses import parcours_engine
from courses.models import BlocProgress
from courses.tests_parcours import _Base
from evaluations.models import PassageQuiz, Quiz
from notifications.signals import _nombre
from parametres.models import ParametresInstitution
from progress.models import ProgressionApprenant
from users.models import Parent, ResponsableAcademique, UserRole


class ValidationConcurrenteTests(_Base):
    def test_valider_n_ecrase_pas_est_termine(self):
        a = self.learner()
        BlocProgress.objects.create(apprenant=a, bloc=self.b1, est_termine=False)
        reel = parcours_engine.bloc_est_valide

        def termine_entre_temps(*args, **kwargs):
            BlocProgress.objects.filter(apprenant=a, bloc=self.b1).update(est_termine=True)
            return reel(*args, **kwargs)

        with patch.object(parcours_engine, 'bloc_est_valide', termine_entre_temps):
            parcours_engine.validate_block(a, self.b1)
        self.assertTrue(BlocProgress.objects.get(apprenant=a, bloc=self.b1).est_termine)


class TentativesQuizTests(_Base):
    def test_plafond_annonce_et_applique_identiques(self):
        ParametresInstitution.objects.create(institution=self.inst, evaluation_tentatives_max=4)
        a = self.learner()
        a.role = UserRole.objects.get_or_create(name='Apprenant')[0]
        a.save()
        quiz = Quiz.objects.create(titre='Q', sequence=self.s1)
        for _ in range(3):
            PassageQuiz.objects.create(apprenant=a, quiz=quiz)
        c = APIClient()
        c.force_authenticate(a)

        annonce = c.get(f'/api/v1/quiz/?sequence={self.s1.pk}').json()['data']
        self.assertEqual([q['tentatives_max'] for q in annonce], [4])
        corps = {'apprenant': a.pk, 'quiz': quiz.pk}
        with patch('courses.publication.cours_commence', return_value=True):
            self.assertEqual(c.post('/api/v1/passages-quiz/', corps, format='json').status_code, 201)
            self.assertEqual(c.post('/api/v1/passages-quiz/', corps, format='json').status_code, 400)


class FichePersonnelleTests(_Base):
    def _verifier(self, modele, role, url):
        r = UserRole.objects.get_or_create(name=role)[0]
        moi, autre = [
            modele.objects.create(email=f'{n}@t.com', nom=n, prenom=n, role=r, institution=self.inst)
            for n in ('moi', 'autre')
        ]
        c = APIClient()
        c.force_authenticate(moi)
        self.assertEqual(c.get(f'/api/v1/{url}/{moi.pk}/').status_code, 200)
        self.assertEqual(c.get(f'/api/v1/{url}/{autre.pk}/').status_code, 403)
        self.assertEqual(c.get(f'/api/v1/{url}/').status_code, 403)
        self.assertEqual(c.delete(f'/api/v1/{url}/{moi.pk}/').status_code, 403)

    def test_parent(self):
        self._verifier(Parent, 'Parent', 'parents')

    def test_responsable(self):
        self._verifier(ResponsableAcademique, 'ResponsableAcademique', 'responsables-academiques')


class SuiviFormateurTests(_Base):
    def setUp(self):
        self.formateur.role = UserRole.objects.get_or_create(name='Formateur')[0]
        self.formateur.save()
        self.a, self.b = self.learner('a@t.com'), self.learner('b@t.com')
        ProgressionApprenant.objects.create(apprenant=self.a, cours=self.cours, pourcentage_completion=50)
        self.api = APIClient()
        self.api.force_authenticate(self.formateur)

    def lister(self, params=''):
        return self.api.get(f'/api/v1/progressions-apprenants/{params}').json()['data']

    def test_inscrit_non_commence_visible_sans_ecriture(self):
        lignes = {l['apprenant']: l for l in self.lister()}
        self.assertEqual(set(lignes), {self.a.pk, self.b.pk})
        b = lignes[self.b.pk]
        self.assertEqual((b['id'], b['statut'], b['pourcentage_completion'], b['date_derniere_activite']),
                         (None, 'non_commence', 0.0, None))
        self.assertEqual(set(b), set(lignes[self.a.pk]))
        self.assertEqual(ProgressionApprenant.objects.count(), 1)

    def test_filtres(self):
        self.assertEqual([l['apprenant'] for l in self.lister('?statut=non_commence')], [self.b.pk])
        self.assertEqual([l['apprenant'] for l in self.lister('?statut=en_cours')], [self.a.pk])
        self.assertEqual([l['apprenant'] for l in self.lister(f'?apprenant={self.b.pk}')], [self.b.pk])
        self.assertEqual(self.lister('?cours=999999'), [])

    def test_tableau_de_bord_meme_moyenne(self):
        kpis = self.api.get('/api/v1/dashboard/formateur/').json()
        kpis = kpis.get('data', kpis)['kpis']
        self.assertEqual({k['label']: k['value'] for k in kpis}['Taux de complétion'], '25%')

    def test_apprenants_actifs(self):
        for email, statut in (('t@t.com', 'termine'), ('x@t.com', 'abandonne')):
            self.learner(email).inscriptions_cours.update(statut=statut)
        data = self.api.get('/api/v1/dashboard/formateur/').json()
        kpis = {k['label']: k['value'] for k in data.get('data', data)['kpis']}
        self.assertEqual(kpis['Apprenants actifs'], 2)

    def test_perimetre(self):
        autre = type(self.formateur).objects.create(
            email='autre.f@t.com', nom='X', prenom='X', role=self.formateur.role)
        self.api.force_authenticate(autre)
        self.assertEqual(self.lister(), [])
        self.b.role = UserRole.objects.get_or_create(name='Apprenant')[0]
        self.b.save()
        self.api.force_authenticate(self.b)
        self.assertEqual(self.lister(), [])


class RecommandationsTests(_Base):
    def recommander(self, apprenant):
        from analytics.services.recommendation_engine import RecommendationEngine
        return RecommendationEngine(apprenant).analyser_et_recommander()

    def ouvrir(self, apprenant, bloc):
        from analytics.models import BlocAnalytics
        BlocAnalytics.objects.create(
            apprenant=apprenant, bloc=bloc, sequence=bloc.sequence,
            module=bloc.sequence.module, cours=self.cours)

    def test_sequence_commencee_non_validee(self):
        a = self.learner()
        self.assertEqual(self.recommander(a), [])  # rien d'ouvert : rien à reprendre
        self.ouvrir(a, self.b1)
        self.ouvrir(a, self.b3)  # séquence encore verrouillée
        recos = self.recommander(a)
        self.assertEqual([r.sequence_cible_id for r in recos], [self.s1.pk])
        self.assertIn('Vous avez commencé', recos[0].message)
        self.assertEqual(self.recommander(a), [])

    def test_cours_abandonne_ignore(self):
        a = self.learner()
        self.ouvrir(a, self.b1)
        a.inscriptions_cours.update(statut='abandonne')
        self.assertEqual(self.recommander(a), [])


class FormatNoteTests(SimpleTestCase):
    def test_deux_decimales_virgule(self):
        self.assertEqual([_nombre(v) for v in (7.666666, 20.0, 12.5, 0)], ['7,67', '20', '12,5', '0'])
