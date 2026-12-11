"""Automated tests for the Provider Registration & Opportunity Posting Module."""

from __future__ import annotations

import os
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from firebase_admin import auth as firebase_auth_module

from app import create_app
from app.provider.services import LISTING_FIELDS, PROVIDER_FIELDS


class FakeDocSnapshot:
    """In-memory Firestore document snapshot."""

    def __init__(self, doc_id: str, data: dict | None):
        self.id = doc_id
        self._data = dict(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class FakeDocRef:
    """In-memory Firestore document reference."""

    def __init__(self, store: dict[str, dict], doc_id: str):
        self._store = store
        self.id = doc_id

    def get(self):
        return FakeDocSnapshot(self.id, self._store.get(self.id))

    def set(self, data: dict):
        self._store[self.id] = dict(data)

    def update(self, updates: dict):
        if self.id not in self._store:
            raise KeyError(self.id)
        self._store[self.id].update(updates)


class FakeQuery:
    """In-memory Firestore query supporting positional and FieldFilter queries."""

    def __init__(self, store: dict[str, dict], field: str, op: str, value):
        self._store = store
        self._field = field
        self._op = op
        self._value = value

    def stream(self):
        results = []
        for doc_id, data in self._store.items():
            if self._op == "==" and data.get(self._field) == self._value:
                results.append(FakeDocSnapshot(doc_id, data))
        return results


class FakeCollection:
    """In-memory Firestore collection."""

    def __init__(self, store: dict[str, dict]):
        self._store = store
        self._counter = 0

    def document(self, doc_id: str | None = None):
        if doc_id is None:
            self._counter += 1
            doc_id = f"listing-{self._counter}"
        return FakeDocRef(self._store, doc_id)

    def where(self, *args, **kwargs):
        if "filter" in kwargs and kwargs["filter"] is not None:
            flt = kwargs["filter"]
            return FakeQuery(self._store, flt.field_path, flt.op_string, flt.value)
        field, op, value = args
        return FakeQuery(self._store, field, op, value)


class FakeFirestoreDB:
    """In-memory Firestore database restricted to providers and listings."""

    def __init__(self):
        self.collections: dict[str, dict[str, dict]] = {
            "providers": {},
            "listings": {},
            "applications": {},
            "users": {},
        }
        self._collection_objs = {
            name: FakeCollection(store)
            for name, store in self.collections.items()
        }

    def collection(self, name: str):
        if name not in self._collection_objs:
            raise AssertionError(f"Unexpected collection accessed: {name}")
        return self._collection_objs[name]


class FakeFirebaseAuth:
    """In-memory Firebase Auth Admin mock."""

    def __init__(self):
        self.users_by_uid: dict[str, dict] = {}
        self.uids_by_email: dict[str, str] = {}
        self.tokens: dict[str, dict] = {}
        self._counter = 0

    def create_user(self, email: str, password: str, display_name: str = ""):
        if email in self.uids_by_email:
            raise firebase_auth_module.EmailAlreadyExistsError(
                "Email already exists", cause=None, http_response=None
            )
        self._counter += 1
        uid = f"uid-{self._counter}"
        self.users_by_uid[uid] = {
            "uid": uid,
            "email": email,
            "password": password,
            "display_name": display_name,
            "custom_claims": {},
        }
        self.uids_by_email[email] = uid
        return SimpleNamespace(uid=uid, email=email, display_name=display_name)

    def set_custom_user_claims(self, uid: str, claims: dict):
        self.users_by_uid[uid]["custom_claims"] = dict(claims)

    def delete_user(self, uid: str):
        user = self.users_by_uid.pop(uid, None)
        if user:
            self.uids_by_email.pop(user["email"], None)

    def get_user(self, uid: str):
        user = self.users_by_uid[uid]
        return SimpleNamespace(
            uid=uid,
            email=user["email"],
            custom_claims=user["custom_claims"],
        )

    def verify_id_token(self, id_token: str):
        if id_token not in self.tokens:
            raise firebase_auth_module.InvalidIdTokenError(
                "Invalid ID token", cause=None
            )
        return dict(self.tokens[id_token])


class ProviderModuleTestCase(unittest.TestCase):
    """Test suite for provider auth, profile, verification, and opportunity listings."""

    def setUp(self):
        self.fake_db = FakeFirestoreDB()
        self.fake_auth = FakeFirebaseAuth()

        self.db_patcher = patch(
            "app.provider.services.get_db", return_value=self.fake_db
        )
        self.routes_db_patcher = patch(
            "app.provider.routes.get_db", return_value=self.fake_db
        )
        self.auth_patcher = patch(
            "app.provider.services.get_auth", return_value=self.fake_auth
        )
        self.db_patcher.start()
        self.routes_db_patcher.start()
        self.auth_patcher.start()

        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        self.future_deadline = (date.today() + timedelta(days=30)).strftime("%Y-%m-%d")

    def tearDown(self):
        self.db_patcher.stop()
        self.routes_db_patcher.stop()
        self.auth_patcher.stop()

    def _register_default_provider(self):
        return self.client.post(
            "/provider/register",
            data={
                "email": "org@skillhub.org",
                "password": "password123",
                "confirm_password": "password123",
                "organizationName": "SkillHub Foundation",
                "contact": "+91-9876543210",
                "location": "Bengaluru, India",
            },
            follow_redirects=False,
        )

    def test_provider_registration_creates_auth_and_exact_provider_fields(self):
        response = self._register_default_provider()
        self.assertEqual(response.status_code, 302)
        self.assertIn("/provider/dashboard", response.location)

        uid = "uid-1"
        self.assertIn(uid, self.fake_auth.users_by_uid)
        self.assertEqual(
            self.fake_auth.users_by_uid[uid]["custom_claims"], {"role": "provider"}
        )

        provider_doc = self.fake_db.collections["providers"][uid]
        self.assertEqual(set(provider_doc.keys()), set(PROVIDER_FIELDS))
        self.assertEqual(provider_doc["organizationName"], "SkillHub Foundation")
        self.assertEqual(provider_doc["contact"], "+91-9876543210")
        self.assertEqual(provider_doc["location"], "Bengaluru, India")
        self.assertEqual(provider_doc["verificationStatus"], "pending")

        with self.client.session_transaction() as sess:
            self.assertEqual(sess["uid"], uid)
            self.assertEqual(sess["role"], "provider")

    def test_applicant_tracking_is_limited_to_provider_owned_listings(self):
        self.fake_db.collections["listings"].update({
            "owned-listing": {
                "providerId": "provider-1",
                "title": "Owned Internship",
                "description": "Owned role",
                "type": "internship",
                "skills": ["Python"],
                "eligibility": "Students",
                "duration": "3 months",
                "deadline": "2026-12-31",
                "location": "Remote",
                "status": "approved",
            },
            "other-listing": {
                "providerId": "provider-2",
                "title": "Other Provider Listing",
                "description": "Private to another provider",
                "type": "internship",
                "skills": ["Design"],
                "eligibility": "Students",
                "duration": "2 months",
                "deadline": "2026-12-31",
                "location": "Remote",
                "status": "approved",
            },
        })
        self.fake_db.collections["applications"].update({
            "owned-application": {
                "userId": "youth-1",
                "listingId": "owned-listing",
                "appliedOn": "2026-04-01",
                "status": "pending",
            },
            "other-application": {
                "userId": "youth-2",
                "listingId": "other-listing",
                "appliedOn": "2026-04-02",
                "status": "pending",
            },
        })
        self.fake_db.collections["users"].update({
            "youth-1": {
                "name": "Youth One",
                "email": "youth@example.org",
                "education": "Undergraduate",
                "skills": ["Python"],
            },
            "youth-2": {"name": "Youth Two", "email": "other@example.org"},
        })
        with self.client.session_transaction() as sess:
            sess["uid"] = "provider-1"
            sess["user_id"] = "provider-1"
            sess["role"] = "provider"

        response = self.client.get("/provider/applicants")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Youth One", response.data)
        self.assertIn(b"Owned Internship", response.data)
        self.assertNotIn(b"Youth Two", response.data)
        self.assertNotIn(b"Other Provider Listing", response.data)

    def test_registration_validation_and_duplicate_email(self):
        bad_pw = self.client.post(
            "/provider/register",
            data={
                "email": "org@skillhub.org",
                "password": "password123",
                "confirm_password": "mismatch",
                "organizationName": "SkillHub Foundation",
                "contact": "org@skillhub.org",
                "location": "Bengaluru",
            },
        )
        self.assertEqual(bad_pw.status_code, 200)
        self.assertIn(b"Passwords do not match", bad_pw.data)
        self.assertEqual(self.fake_db.collections["providers"], {})

        self._register_default_provider()
        self.client.get("/provider/logout")

        dup = self.client.post(
            "/provider/register",
            data={
                "email": "org@skillhub.org",
                "password": "password123",
                "confirm_password": "password123",
                "organizationName": "Duplicate Org",
                "contact": "dup@skillhub.org",
                "location": "Delhi",
            },
        )
        self.assertEqual(dup.status_code, 200)
        self.assertIn(b"already exists", dup.data)

    def test_provider_login_via_id_token_and_session_endpoint(self):
        self._register_default_provider()
        self.client.get("/provider/logout")

        self.fake_auth.tokens["valid-provider-token"] = {
            "uid": "uid-1",
            "email": "org@skillhub.org",
            "role": "provider",
        }

        resp = self.client.post(
            "/provider/login",
            data={"id_token": "valid-provider-token"},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/provider/dashboard", resp.location)

        self.client.get("/provider/logout")
        json_resp = self.client.post(
            "/provider/session",
            json={"idToken": "valid-provider-token"},
        )
        self.assertEqual(json_resp.status_code, 200)
        self.assertEqual(json_resp.get_json()["uid"], "uid-1")

        # Reject non-provider user without provider profile or role claim
        self.fake_auth.users_by_uid["youth-1"] = {
            "uid": "youth-1",
            "email": "youth@example.com",
            "custom_claims": {"role": "youth"},
        }
        self.fake_auth.tokens["youth-token"] = {
            "uid": "youth-1",
            "email": "youth@example.com",
            "role": "youth",
        }
        self.client.get("/provider/logout")
        denied = self.client.post(
            "/provider/session",
            json={"idToken": "youth-token"},
        )
        self.assertEqual(denied.status_code, 401)

    def test_provider_login_via_email_password_rest_api(self):
        self._register_default_provider()
        self.client.get("/provider/logout")

        self.fake_auth.tokens["rest-token"] = {
            "uid": "uid-1",
            "email": "org@skillhub.org",
            "role": "provider",
        }

        with patch.dict(os.environ, {"FIREBASE_API_KEY": "fake-api-key"}):
            with patch(
                "app.provider.services._sign_in_via_firebase_rest",
                return_value="rest-token",
            ) as mock_rest:
                resp = self.client.post(
                    "/provider/login",
                    data={
                        "email": "org@skillhub.org",
                        "password": "password123",
                    },
                    follow_redirects=False,
                )
        mock_rest.assert_called_once_with(
            "org@skillhub.org", "password123", "fake-api-key"
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/provider/dashboard", resp.location)

    def test_dashboard_requires_authentication_and_renders_org_and_stats(self):
        unauth = self.client.get("/provider/dashboard", follow_redirects=False)
        self.assertEqual(unauth.status_code, 302)
        self.assertIn("/provider/login", unauth.location)

        self._register_default_provider()
        dash = self.client.get("/provider/dashboard")
        self.assertEqual(dash.status_code, 200)
        self.assertIn(b"SkillHub Foundation", dash.data)
        self.assertIn(b"Verification: pending", dash.data)

    def test_organization_profile_update_prevents_self_verification(self):
        self._register_default_provider()

        # Provider tries to tamper verificationStatus to 'verified'
        update_resp = self.client.post(
            "/provider/profile",
            data={
                "organizationName": "SkillHub India",
                "contact": "verify@skillhub.org",
                "location": "Pune, Maharashtra",
                "verificationStatus": "verified",
            },
            follow_redirects=True,
        )
        self.assertEqual(update_resp.status_code, 200)
        provider_doc = self.fake_db.collections["providers"]["uid-1"]
        self.assertEqual(set(provider_doc.keys()), set(PROVIDER_FIELDS))
        self.assertEqual(provider_doc["organizationName"], "SkillHub India")
        self.assertEqual(provider_doc["verificationStatus"], "pending")

        # If admin verified it, updating profile preserves 'verified'
        self.fake_db.collections["providers"]["uid-1"]["verificationStatus"] = "verified"
        self.client.post(
            "/provider/profile",
            data={
                "organizationName": "SkillHub India Pvt",
                "contact": "verify@skillhub.org",
                "location": "Pune, Maharashtra",
            },
        )
        self.assertEqual(
            self.fake_db.collections["providers"]["uid-1"]["verificationStatus"],
            "verified",
        )

        # If admin rejected it, updating profile resets to 'pending' for re-review
        self.fake_db.collections["providers"]["uid-1"]["verificationStatus"] = "rejected"
        self.client.post(
            "/provider/profile",
            data={
                "organizationName": "SkillHub India Verified",
                "contact": "official@skillhub.org",
                "location": "Pune, Maharashtra",
            },
        )
        self.assertEqual(
            self.fake_db.collections["providers"]["uid-1"]["verificationStatus"],
            "pending",
        )

    def test_submit_all_four_opportunity_types_and_enforce_pending_status(self):
        self._register_default_provider()

        opportunity_types = [
            ("internship", "Flask Backend Intern"),
            ("apprenticeship", "Cloud Support Apprentice"),
            ("workshop", "Resume & Git Workshop"),
            ("skill-development", "Full-Stack Python Bootcamp"),
        ]

        for opp_type, title in opportunity_types:
            resp = self.client.post(
                "/provider/listings/new",
                data={
                    "title": title,
                    "description": "Hands-on youth learning program with mentorship.",
                    "type": opp_type,
                    "skills": "Python, Flask, python, SQL",
                    "eligibility": "College students & recent graduates",
                    "duration": "8 weeks",
                    "deadline": self.future_deadline,
                    "location": "Remote",
                    # Attempted tampering: must be ignored
                    "status": "approved",
                    "providerId": "other-provider",
                },
                follow_redirects=False,
            )
            self.assertEqual(resp.status_code, 302)
            self.assertIn("/provider/listings", resp.location)

        listings_store = self.fake_db.collections["listings"]
        self.assertEqual(len(listings_store), 4)

        for doc in listings_store.values():
            self.assertEqual(set(doc.keys()), set(LISTING_FIELDS))
            self.assertEqual(doc["providerId"], "uid-1")
            self.assertEqual(doc["status"], "pending")
            self.assertEqual(doc["skills"], ["Python", "Flask", "SQL"])
            self.assertIsInstance(doc["deadline"], datetime)
            self.assertEqual(doc["deadline"].tzinfo, timezone.utc)

    def test_view_filter_edit_and_remove_listings_with_ownership_checks(self):
        self._register_default_provider()

        # Seed listings with all 4 statuses + another provider's listing
        self.fake_db.collections["listings"]["l-pending"] = {
            "providerId": "uid-1",
            "title": "Pending Internship",
            "description": "Pending internship description text.",
            "type": "internship",
            "skills": ["Python"],
            "eligibility": "18+",
            "duration": "3 months",
            "deadline": datetime(2030, 1, 15, tzinfo=timezone.utc),
            "location": "Bengaluru",
            "status": "pending",
        }
        self.fake_db.collections["listings"]["l-approved"] = {
            "providerId": "uid-1",
            "title": "Approved Workshop",
            "description": "Approved workshop description text.",
            "type": "workshop",
            "skills": ["Git"],
            "eligibility": "All youth",
            "duration": "2 days",
            "deadline": datetime(2030, 2, 10, tzinfo=timezone.utc),
            "location": "Online",
            "status": "approved",
        }
        self.fake_db.collections["listings"]["l-rejected"] = {
            "providerId": "uid-1",
            "title": "Rejected Course",
            "description": "Rejected course description text.",
            "type": "skill-development",
            "skills": ["HTML"],
            "eligibility": "High school",
            "duration": "4 weeks",
            "deadline": datetime(2030, 3, 1, tzinfo=timezone.utc),
            "location": "Mumbai",
            "status": "rejected",
        }
        self.fake_db.collections["listings"]["l-other"] = {
            "providerId": "uid-other",
            "title": "Other Provider Opportunity",
            "description": "Belongs to another provider.",
            "type": "apprenticeship",
            "skills": ["Java"],
            "eligibility": "Graduates",
            "duration": "6 months",
            "deadline": datetime(2030, 4, 1, tzinfo=timezone.utc),
            "location": "Chennai",
            "status": "approved",
        }

        # Viewing all shows owned listings and excludes other provider
        all_resp = self.client.get("/provider/listings")
        self.assertEqual(all_resp.status_code, 200)
        self.assertIn(b"Pending Internship", all_resp.data)
        self.assertIn(b"Approved Workshop", all_resp.data)
        self.assertIn(b"Rejected Course", all_resp.data)
        self.assertNotIn(b"Other Provider Opportunity", all_resp.data)

        # Filtering by status=approved shows only approved listing
        filtered = self.client.get("/provider/listings?status=approved")
        self.assertEqual(filtered.status_code, 200)
        self.assertIn(b"Approved Workshop", filtered.data)
        self.assertNotIn(b"Pending Internship", filtered.data)

        # Editing an approved listing resets its status to pending
        edit_resp = self.client.post(
            "/provider/listings/l-approved/edit",
            data={
                "title": "Updated Approved Workshop",
                "description": "Updated workshop details for youth.",
                "type": "workshop",
                "skills": "Git, GitHub",
                "eligibility": "All youth",
                "duration": "3 days",
                "deadline": self.future_deadline,
                "location": "Online",
                "status": "approved",
            },
            follow_redirects=False,
        )
        self.assertEqual(edit_resp.status_code, 302)
        updated = self.fake_db.collections["listings"]["l-approved"]
        self.assertEqual(set(updated.keys()), set(LISTING_FIELDS))
        self.assertEqual(updated["status"], "pending")
        self.assertEqual(updated["title"], "Updated Approved Workshop")

        # Removing an owned listing sets status='removed'
        rem_resp = self.client.post(
            "/provider/listings/l-pending/remove", follow_redirects=False
        )
        self.assertEqual(rem_resp.status_code, 302)
        self.assertEqual(
            self.fake_db.collections["listings"]["l-pending"]["status"], "removed"
        )

        # Attempting to edit/remove another provider's listing is denied
        other_edit = self.client.post(
            "/provider/listings/l-other/remove", follow_redirects=True
        )
        self.assertIn(b"not found or access denied", other_edit.data)
        self.assertEqual(
            self.fake_db.collections["listings"]["l-other"]["status"], "approved"
        )

    def test_home_route_and_profile_verification_page(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b"Provider Login", home.data)

        self._register_default_provider()
        profile_page = self.client.get("/provider/profile")
        self.assertEqual(profile_page.status_code, 200)
        self.assertIn(b"Verification Information", profile_page.data)
        self.assertIn(b"uid-1", profile_page.data)
        self.assertIn(b"org@skillhub.org", profile_page.data)

        home_logged_in = self.client.get("/")
        self.assertEqual(home_logged_in.status_code, 200)
        self.assertIn(b"Go to Provider Dashboard", home_logged_in.data)

        # /provider/ redirects authenticated providers to dashboard
        provider_root_auth = self.client.get("/provider/", follow_redirects=False)
        self.assertEqual(provider_root_auth.status_code, 302)
        self.assertIn("/provider/dashboard", provider_root_auth.location)

        self.client.get("/provider/logout")
        provider_root_unauth = self.client.get("/provider/", follow_redirects=False)
        self.assertEqual(provider_root_unauth.status_code, 302)
        self.assertIn("/provider/login", provider_root_unauth.location)

    def test_session_cleared_on_login_and_firestore_errors_handled(self):
        self._register_default_provider()
        self.client.get("/provider/logout")

        with self.client.session_transaction() as sess:
            sess["role"] = "youth"
            sess["youth_marker"] = "stale"

        self.fake_auth.tokens["provider-token"] = {
            "uid": "uid-1",
            "email": "org@skillhub.org",
            "role": "provider",
        }
        login_resp = self.client.post(
            "/provider/login",
            data={"id_token": "provider-token"},
            follow_redirects=False,
        )
        self.assertEqual(login_resp.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertEqual(sess["role"], "provider")
            self.assertNotIn("youth_marker", sess)

        from firebase_admin.exceptions import FirebaseError

        with patch.object(
            self.fake_db,
            "collection",
            side_effect=FirebaseError("UNAVAILABLE", "Firestore unavailable"),
        ):
            dash_err = self.client.get("/provider/dashboard")
            self.assertEqual(dash_err.status_code, 200)
            self.assertIn(b"Unable to load organization profile", dash_err.data)


if __name__ == "__main__":
    unittest.main()
