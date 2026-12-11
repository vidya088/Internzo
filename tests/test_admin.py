"""Focused tests for admin dashboards and moderation actions."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import create_app


class FakeSnapshot:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = dict(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class FakeDocument:
    def __init__(self, store, doc_id):
        self.store = store
        self.id = doc_id

    def get(self):
        return FakeSnapshot(self.id, self.store.get(self.id))

    def update(self, values):
        self.store[self.id].update(values)


class FakeQuery:
    def __init__(self, store, field, value):
        self.store = store
        self.field = field
        self.value = value

    def stream(self):
        return [
            FakeSnapshot(doc_id, data)
            for doc_id, data in self.store.items()
            if data.get(self.field) == self.value
        ]


class FakeCollection:
    def __init__(self, store):
        self.store = store

    def document(self, doc_id):
        return FakeDocument(self.store, doc_id)

    def where(self, field, operator, value):
        if operator != "==":
            raise AssertionError(f"Unexpected operator: {operator}")
        return FakeQuery(self.store, field, value)

    def stream(self):
        return [FakeSnapshot(doc_id, data) for doc_id, data in self.store.items()]


class FakeFirestore:
    def __init__(self):
        self.collections = {
            "listings": {
                "listing-1": {
                    "title": "Python Internship",
                    "status": "pending",
                    "providerId": "provider-1",
                    "deadline": "2026-12-31",
                },
            },
            "providers": {
                "provider-1": {
                    "organizationName": "SkillHub",
                    "contact": "team@example.org",
                    "location": "Remote",
                    "verificationStatus": "pending",
                },
            },
            "users": {
                "youth-1": {
                    "name": "Youth One",
                    "email": "youth@example.org",
                    "role": "youth",
                    "education": "Undergraduate",
                    "preferredLocation": "Remote",
                },
            },
            "applications": {
                "application-1": {
                    "userId": "youth-1",
                    "listingId": "listing-1",
                    "appliedOn": "2026-04-01",
                    "status": "pending",
                },
            },
        }

    def collection(self, name):
        return FakeCollection(self.collections[name])


class FakeFirebaseAuth:
    def __init__(self):
        self.disabled = {}

    def get_user(self, uid):
        return SimpleNamespace(uid=uid, disabled=self.disabled.get(uid, False))

    def update_user(self, uid, disabled):
        self.disabled[uid] = disabled


class AdminDashboardTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeFirestore()
        self.patcher = patch("app.admin.get_db", return_value=self.db)
        self.auth = FakeFirebaseAuth()
        self.auth_patcher = patch("app.admin.get_auth", return_value=self.auth)
        self.patcher.start()
        self.auth_patcher.start()
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["role"] = "admin"

    def tearDown(self):
        self.patcher.stop()
        self.auth_patcher.stop()

    def test_admin_pages_show_profiles_applications_and_provider_actions(self):
        users = self.client.get("/admin/users")
        applications = self.client.get("/admin/applications")
        providers = self.client.get("/admin/providers")
        dashboard = self.client.get("/admin/dashboard")

        self.assertEqual(users.status_code, 200)
        self.assertIn(b"youth@example.org", users.data)
        self.assertIn(b"Disable", users.data)
        self.assertEqual(applications.status_code, 200)
        self.assertIn(b"Python Internship", applications.data)
        self.assertIn(b"Youth One", applications.data)
        self.assertEqual(providers.status_code, 200)
        self.assertIn(b"SkillHub", providers.data)
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Track Applications", dashboard.data)

    def test_provider_verification_action_updates_existing_status_field(self):
        response = self.client.post(
            "/admin/providers/provider-1/verification",
            data={"status": "verified"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.db.collections["providers"]["provider-1"]["verificationStatus"],
            "verified",
        )

    def test_admin_can_disable_and_reenable_youth_auth_without_profile_mutation(self):
        response = self.client.post(
            "/admin/users/youth-1/access",
            data={"action": "disable"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.auth.disabled["youth-1"])
        self.assertEqual(
            self.db.collections["users"]["youth-1"]["role"],
            "youth",
        )

        response = self.client.post(
            "/admin/users/youth-1/access",
            data={"action": "enable"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.auth.disabled["youth-1"])


if __name__ == "__main__":
    unittest.main()
