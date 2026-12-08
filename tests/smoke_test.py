"""Lightweight Flask smoke tests. Uses mocked DB calls; does not alter the user's MySQL database."""
from __future__ import annotations
import importlib
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('JWT_SECRET', 'local-smoke-test-secret-32-characters-minimum')
os.environ.setdefault('MYSQLHOST', '127.0.0.1')
os.environ.setdefault('MYSQLDATABASE', 'athlora')
sys.path.insert(0, str(ROOT / 'backend'))

app_module = importlib.import_module('app')


class AthloraSmokeTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config.update(TESTING=True)
        self.client = app_module.app.test_client()

    def test_homepage_serves(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Find your next', response.data)

    def test_local_image_serves(self):
        response = self.client.get('/assets/hero-yoga.webp')
        self.assertEqual(response.status_code, 200)
        self.assertGreater(len(response.data), 1000)

    def test_health_uses_database_probe(self):
        with patch.object(app_module, 'query', return_value={'ok': 1}):
            response = self.client.get('/api/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['database'], 'connected')

    def test_health_reports_database_unavailable(self):
        with patch.object(app_module, 'query', side_effect=RuntimeError('db offline')):
            response = self.client.get('/api/health')
        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.get_json()['ok'])

    def test_jwt_subject_is_string_and_me_route_authenticates(self):
        token = app_module.token_for(42)
        decoded = app_module.jwt.decode(token, app_module.SECRET, algorithms=['HS256'])
        self.assertEqual(decoded['sub'], '42')
        user = {
            'id': 42, 'full_name': 'Sample Account', 'email': 'account@example.test',
            'password_hash': 'not-returned', 'account_type': 'dual', 'active_mode': 'trainee',
            'latitude': None, 'longitude': None,
        }
        with patch.object(app_module, 'query', return_value=user):
            response = self.client.get('/api/me', headers={'Authorization': f'Bearer {token}'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['id'], 42)
        self.assertNotIn('password_hash', response.get_json())

    def test_me_requires_authentication(self):
        response = self.client.get('/api/me')
        self.assertEqual(response.status_code, 401)

    def test_integrations_status_does_not_expose_secrets(self):
        response = self.client.get('/api/integrations/status')
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn('payments', body)
        serialized = str(body)
        self.assertNotIn(os.getenv('RAZORPAY_KEY_SECRET', '__not_present__'), serialized)


if __name__ == '__main__':
    unittest.main(verbosity=2)
