"""Tests for production and Render deployment configuration."""

from __future__ import annotations

import json
import os
import unittest
from unittest.mock import patch

from app import create_app
from app.firebase_config import get_firebase_web_config, init_firebase


class DeploymentConfigTests(unittest.TestCase):
    def test_production_requires_explicit_flask_secret(self):
        with patch.dict(
            os.environ,
            {"APP_ENV": "production", "FLASK_SECRET_KEY": "", "SECRET_KEY": ""},
            clear=True,
        ), patch("app.init_firebase") as firebase_init:
            with self.assertRaisesRegex(RuntimeError, "FLASK_SECRET_KEY"):
                create_app()
        firebase_init.assert_not_called()

    def test_production_requires_firebase_web_config(self):
        env = {
            "APP_ENV": "production",
            "FLASK_SECRET_KEY": "test-secret",
            "FIREBASE_API_KEY": "",
            "FIREBASE_AUTH_DOMAIN": "",
            "FIREBASE_PROJECT_ID": "",
        }
        with patch.dict(os.environ, env, clear=True), patch("app.init_firebase") as firebase_init:
            with self.assertRaisesRegex(RuntimeError, "FIREBASE_API_KEY"):
                create_app()
        firebase_init.assert_not_called()

    def test_production_sets_secure_session_cookie_and_uses_web_config_env(self):
        env = {
            "APP_ENV": "production",
            "FLASK_SECRET_KEY": "test-secret",
            "FIREBASE_API_KEY": "test-api-key",
            "FIREBASE_AUTH_DOMAIN": "test-project.firebaseapp.com",
            "FIREBASE_PROJECT_ID": "test-project",
            "FIREBASE_APP_ID": "test-app-id",
            "FIREBASE_MESSAGING_SENDER_ID": "123456",
            "FIREBASE_STORAGE_BUCKET": "test-project.firebasestorage.app",
        }
        with patch.dict(os.environ, env, clear=True), patch("app.init_firebase"):
            app = create_app()

        self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
        self.assertTrue(app.config["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertEqual(
            app.config["FIREBASE_WEB_CONFIG"],
            {
                "apiKey": "test-api-key",
                "authDomain": "test-project.firebaseapp.com",
                "projectId": "test-project",
                "appId": "test-app-id",
                "messagingSenderId": "123456",
                "storageBucket": "test-project.firebasestorage.app",
            },
        )

    def test_firebase_web_config_is_absent_when_required_values_are_missing(self):
        with patch.dict(
            os.environ,
            {"FIREBASE_API_KEY": "", "FIREBASE_AUTH_DOMAIN": "", "FIREBASE_PROJECT_ID": ""},
            clear=True,
        ):
            self.assertIsNone(get_firebase_web_config())

    def test_admin_sdk_accepts_service_account_json_from_environment(self):
        service_account = {
            "type": "service_account",
            "project_id": "test-project",
            "private_key_id": "test-key-id",
            "private_key": "test-private-key",
            "client_email": "firebase-admin@test-project.iam.gserviceaccount.com",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
        firebase_app = object()
        env = {"FIREBASE_SERVICE_ACCOUNT_JSON": json.dumps(service_account)}
        with patch.dict(os.environ, env, clear=True), \
             patch("app.firebase_config.firebase_admin.get_app", side_effect=ValueError), \
             patch("app.firebase_config.credentials.Certificate") as certificate, \
             patch("app.firebase_config.firebase_admin.initialize_app", return_value=firebase_app), \
             patch("app.firebase_config.firestore.client") as firestore_client, \
             patch("app.firebase_config._db", None), \
             patch("app.firebase_config._auth", None):
            init_firebase()

        certificate.assert_called_once_with(service_account)
        firestore_client.assert_called_once_with(app=firebase_app)


if __name__ == "__main__":
    unittest.main()
