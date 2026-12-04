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


class FormatNoteTests(SimpleTestCase):
    def test_deux_decimales_virgule(self):
        self.assertEqual([_nombre(v) for v in (7.666666, 20.0, 12.5, 0)], ['7,67', '20', '12,5', '0'])
