"""Tests de l'authentification multifacteur TOTP."""
from django.test import TestCase, override_settings
from django.core.cache import cache
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
import pyotp

from locations.models import Pays
from users.models import Admin, MfaDevice, UserRole
from academics.models import Institution


@override_settings(MFA_ENFORCED_ROLES=['Admin'])
class MfaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        pays = Pays.objects.create(nom='Sénégal', code='SN')
        cls.inst = Institution.objects.create(nom="Sup'Info", pays=pays)
        cls.admin_role = UserRole.objects.get_or_create(name='Admin')[0]
        cls.admin = Admin.objects.create(
            email='admin.mfa@example.com',
            nom='MFA',
            prenom='Admin',
            role=cls.admin_role,
            institution=cls.inst,
            is_active=True,
            is_staff=True,
        )
        cls.admin.set_password('Mdp-de-test-mfa-1')
        cls.admin.save(update_fields=['password'])

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def _enable_mfa(self):
        setup = self.client.post('/api/v1/mfa/setup/')
        self.assertEqual(setup.status_code, 200, setup.data)
        secret = setup.data['data']['secret']
        enable = self.client.post('/api/v1/mfa/enable/', {'code': pyotp.TOTP(secret).now()}, format='json')
        self.assertEqual(enable.status_code, 200, enable.data)
        return secret, enable.data['data']['recovery_codes']

    def test_setup_et_activation(self):
        secret, recovery_codes = self._enable_mfa()
        status = self.client.get('/api/v1/mfa/status/')
        self.assertEqual(status.status_code, 200, status.data)
        self.assertTrue(status.data['data']['enabled'])
        self.assertTrue(status.data['data']['required'])
        self.assertEqual(len(recovery_codes), 8)
        self.assertTrue(MfaDevice.objects.filter(user=self.admin, is_confirmed=True).exists())

    def test_login_exige_le_second_facteur(self):
        self._enable_mfa()
        self.client.force_authenticate(user=None)
        login = self.client.post(
            '/api/v1/login/',
            {'email': self.admin.email, 'password': 'Mdp-de-test-mfa-1'},
            format='json',
        )
        self.assertEqual(login.status_code, 200, login.data)
        self.assertTrue(login.data['data']['mfa_required'])
        self.assertNotIn('token', login.data['data'])
        self.assertTrue(login.data['data']['challenge'])

    def test_code_invalide_refuse(self):
        self._enable_mfa()
        self.client.force_authenticate(user=None)
        login = self.client.post(
            '/api/v1/login/',
            {'email': self.admin.email, 'password': 'Mdp-de-test-mfa-1'},
            format='json',
        )
        challenge = login.data['data']['challenge']
        verify = self.client.post(
            '/api/v1/mfa/verify/',
            {'challenge': challenge, 'code': '000000'},
            format='json',
        )
        self.assertEqual(verify.status_code, 400, verify.data)

    def test_code_valide_delivre_le_token(self):
        secret, _ = self._enable_mfa()
        # Le code d'activation a déjà marqué le pas TOTP courant : on autorise
        # un nouveau pas pour tester la vérification de connexion.
        MfaDevice.objects.filter(user=self.admin).update(last_used_step=None)
        self.client.force_authenticate(user=None)
        login = self.client.post(
            '/api/v1/login/',
            {'email': self.admin.email, 'password': 'Mdp-de-test-mfa-1'},
            format='json',
        )
        challenge = login.data['data']['challenge']
        verify = self.client.post(
            '/api/v1/mfa/verify/',
            {'challenge': challenge, 'code': pyotp.TOTP(secret).now()},
            format='json',
        )
        self.assertEqual(verify.status_code, 200, verify.data)
        self.assertEqual(verify.data['data']['token'], Token.objects.get(user=self.admin).key)

    def test_code_de_secours_est_a_usage_unique(self):
        _, recovery_codes = self._enable_mfa()
        self.client.force_authenticate(user=None)
        login = self.client.post(
            '/api/v1/login/',
            {'email': self.admin.email, 'password': 'Mdp-de-test-mfa-1'},
            format='json',
        )
        challenge = login.data['data']['challenge']
        verify = self.client.post(
            '/api/v1/mfa/verify/',
            {'challenge': challenge, 'recovery_code': recovery_codes[0]},
            format='json',
        )
        self.assertEqual(verify.status_code, 200, verify.data)

        login = self.client.post(
            '/api/v1/login/',
            {'email': self.admin.email, 'password': 'Mdp-de-test-mfa-1'},
            format='json',
        )
        challenge = login.data['data']['challenge']
        verify = self.client.post(
            '/api/v1/mfa/verify/',
            {'challenge': challenge, 'recovery_code': recovery_codes[0]},
            format='json',
        )
        self.assertEqual(verify.status_code, 400, verify.data)

    def test_desactivation_interdite_pour_role_obligatoire(self):
        secret, _ = self._enable_mfa()
        MfaDevice.objects.filter(user=self.admin).update(last_used_step=None)
        response = self.client.post(
            '/api/v1/mfa/disable/',
            {'password': 'mauvais', 'code': pyotp.TOTP(secret).now()},
            format='json',
        )
        self.assertEqual(response.status_code, 403, response.data)
        self.assertTrue(MfaDevice.objects.filter(user=self.admin).exists())
