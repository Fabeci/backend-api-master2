"""Tests de la supervision minimale : healthcheck et corrélation de requêtes."""
import json
import logging

from django.test import TestCase, override_settings

from core.logging import JsonFormatter, RequestIDFilter
from core.request_context import request_id_var


class HealthcheckTests(TestCase):
    def test_healthz_repond_ok(self):
        response = self.client.get('/healthz/')
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload['status'], 'ok')
        self.assertEqual(payload['checks']['database'], 'ok')
        self.assertEqual(payload['checks']['cache'], 'ok')
        self.assertTrue(response['X-Request-ID'])

    def test_request_id_est_propage(self):
        response = self.client.get('/healthz/', HTTP_X_REQUEST_ID='test-request-123')
        self.assertEqual(response['X-Request-ID'], 'test-request-123')


class StructuredLoggingTests(TestCase):
    def test_formatter_json_contient_request_id(self):
        token = request_id_var.set('req-test')
        try:
            record = logging.LogRecord(
                name='somapro.test', level=logging.INFO, pathname=__file__,
                lineno=10, msg='Message de test', args=(), exc_info=None,
            )
            RequestIDFilter().filter(record)
            payload = json.loads(JsonFormatter().format(record))
            self.assertEqual(payload['request_id'], 'req-test')
            self.assertEqual(payload['level'], 'INFO')
            self.assertEqual(payload['message'], 'Message de test')
        finally:
            request_id_var.reset(token)


class CspReportTests(TestCase):
    def test_csp_report_accepte_un_rapport(self):
        response = self.client.post(
            '/api/v1/security/csp-report/',
            data=json.dumps({
                'csp-report': {
                    'document-uri': 'https://somapro.example/',
                    'violated-directive': 'script-src',
                    'blocked-uri': 'https://evil.example/x.js',
                    'disposition': 'report',
                }
            }),
            content_type='application/csp-report',
        )
        self.assertEqual(response.status_code, 202, response.content)
        self.assertTrue(response.json()['received'])

    def test_csp_report_refuse_un_corps_trop_gros(self):
        response = self.client.post(
            '/api/v1/security/csp-report/',
            data='x' * (65 * 1024),
            content_type='application/csp-report',
        )
        self.assertEqual(response.status_code, 413)
