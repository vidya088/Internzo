"""Comprehensive tests for Youth Profile & Discovery Module (1BCP308)."""

from __future__ import annotations

import copy
import sys
import types
import unittest
from dataclasses import dataclass
from datetime import date, timedelta
from unittest.mock import patch

# Allow running tests in environments where firebase-admin is not yet installed
if "firebase_admin" not in sys.modules:
    fb_mod = types.ModuleType("firebase_admin")
    fb_mod._apps = []
    fb_mod.credentials = types.SimpleNamespace(Certificate=lambda p: p)
    fb_mod.firestore = types.SimpleNamespace(client=lambda: None)
    fb_mod.auth = types.SimpleNamespace()
    fb_mod.initialize_app = lambda cred: None
    sys.modules["firebase_admin"] = fb_mod
    fb_exceptions = types.ModuleType("firebase_admin.exceptions")
    fb_exceptions.FirebaseError = type("FirebaseError", (Exception,), {})
    sys.modules["firebase_admin.exceptions"] = fb_exceptions

from app import create_app
from app.youth.recommendations import (
    USER_FIELDS,
    build_user_profile_payload,
    parse_comma_list,
    recommend_opportunities,
    score_listing,
)
from app.skills.catalog import filter_skill_topics


class EmailAlreadyExistsError(Exception):
    """Simulated Firebase Auth duplicate email error."""


class InvalidIdTokenError(Exception):
    """Simulated Firebase Auth invalid token error."""


@dataclass
class FakeUserRecord:
    uid: str
    email: str
    display_name: str = ""
    disabled: bool = False


class FakeAuthClient:
    """In-memory Firebase Auth double."""

    def __init__(self):
        self.users_by_uid: dict[str, FakeUserRecord] = {}
        self.passwords_by_email: dict[str, str] = {}
        self.tokens: dict[str, dict] = {}
        self._counter = 0

    def create_user(self, email: str, password: str, display_name: str = "") -> FakeUserRecord:
        norm_email = email.strip().lower()
        if norm_email in self.passwords_by_email:
            raise EmailAlreadyExistsError(f"User with email {norm_email} already exists.")
        self._counter += 1
        uid = f"uid_{self._counter}"
        rec = FakeUserRecord(uid=uid, email=norm_email, display_name=display_name)
        self.users_by_uid[uid] = rec
        self.passwords_by_email[norm_email] = password
        self.tokens[f"token_{uid}"] = {
            "uid": uid,
            "email": norm_email,
            "name": display_name,
        }
        return rec

    def delete_user(self, uid: str) -> None:
        rec = self.users_by_uid.pop(uid, None)
        if rec:
            self.passwords_by_email.pop(rec.email, None)

    def get_user(self, uid: str) -> FakeUserRecord:
        return self.users_by_uid[uid]

    def verify_id_token(self, id_token: str) -> dict:
        if id_token not in self.tokens:
            raise InvalidIdTokenError("Invalid token")
        return copy.deepcopy(self.tokens[id_token])


class FakeDocumentSnapshot:
    def __init__(self, doc_id: str, data: dict | None):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> dict | None:
        return copy.deepcopy(self._data)


class FakeDocumentRef:
    def __init__(self, store: dict[str, dict], doc_id: str):
        self._store = store
        self.id = doc_id

    def get(self) -> FakeDocumentSnapshot:
        return FakeDocumentSnapshot(self.id, self._store.get(self.id))

    def set(self, data: dict) -> None:
        self._store[self.id] = copy.deepcopy(data)

    def delete(self) -> None:
        self._store.pop(self.id, None)


class FakeQuery:
    def __init__(self, store: dict[str, dict], field: str, op: str, value):
        self._store = store
        self._field = field
        self._op = op
        self._value = value

    def stream(self):
        results = []
        for doc_id, data in self._store.items():
            if self._op == "==" and data.get(self._field) == self._value:
                results.append(FakeDocumentSnapshot(doc_id, data))
        return results


class FakeCollectionRef:
    def __init__(self, store: dict[str, dict]):
        self._store = store

    def document(self, doc_id: str) -> FakeDocumentRef:
        return FakeDocumentRef(self._store, doc_id)

    def where(self, field: str, op: str, value):
        return FakeQuery(self._store, field, op, value)

    def add(self, data: dict):
        doc_id = f"auto_{len(self._store) + 1}"
        self._store[doc_id] = copy.deepcopy(data)
        return FakeDocumentRef(self._store, doc_id), FakeDocumentSnapshot(doc_id, data)


class FakeFirestoreDB:
    """In-memory Firestore double restricted to expected collections."""

    def __init__(self):
        self.collections: dict[str, dict[str, dict]] = {
            "users": {},
            "listings": {},
        }

    def collection(self, name: str) -> FakeCollectionRef:
        if name not in self.collections:
            self.collections[name] = {}
        return FakeCollectionRef(self.collections[name])


class RecommendationLogicTests(unittest.TestCase):
    """Unit tests for rule-based recommendation engine and schema builders."""

    def test_skill_courses_match_profile_terms_without_substring_false_positives(self):
        topics = filter_skill_topics(
            user_skills=["Python", "Figma", "Java"],
            user_interests=["Data Science"],
        )
        by_slug = {topic["slug"]: topic for topic in topics}

        self.assertEqual(by_slug["python"]["score"], 23)
        self.assertEqual(by_slug["python"]["resources"][0]["score"], 23)
        self.assertEqual(by_slug["ui-ux-design"]["matched_skills"], ["Figma"])
        self.assertEqual(by_slug["data-science-ml"]["matched_interests"], ["Data Science"])
        self.assertNotIn("Java", by_slug["javascript"]["matched_skills"])

        unpersonalized = filter_skill_topics()
        self.assertIsNone(unpersonalized[0]["score"])

    def test_parse_comma_list_deduplicates_and_cleans(self):
        parsed = parse_comma_list(" Python, flask , python, ,  HTML 5 , ")
        self.assertEqual(parsed, ["Python", "flask", "HTML 5"])

    def test_user_profile_payload_has_exact_seven_fields_and_blocks_admin(self):
        payload = build_user_profile_payload(
            name="Aarav Patel",
            email="AARAV@Example.com",
            role="youth",
            education="Undergraduate / Bachelor's",
            skills="Python, Flask, SQL",
            interests="Web Development, AI",
            preferred_location="Bengaluru",
        )
        self.assertEqual(tuple(payload.keys()), USER_FIELDS)
        self.assertEqual(payload["email"], "aarav@example.com")
        self.assertEqual(payload["skills"], ["Python", "Flask", "SQL"])
        self.assertEqual(payload["interests"], ["Web Development", "AI"])

        with self.assertRaises(ValueError):
            build_user_profile_payload(
                name="Hacker",
                email="hacker@example.com",
                role="admin",
            )

    def test_score_listing_uses_skills_interests_education_and_location(self):
        profile = {
            "name": "Diya Nair",
            "email": "diya@example.com",
            "role": "youth",
            "education": "Undergraduate / Bachelor's",
            "skills": ["Python", "Flask", "SQL"],
            "interests": ["Web Development", "Backend Engineering"],
            "preferredLocation": "Bengaluru",
        }
        strong_listing = {
            "id": "l1",
            "title": "Backend Web Development Internship",
            "description": "Build REST APIs for web applications.",
            "type": "internship",
            "skills": ["Python", "Flask"],
            "eligibility": "Bachelor's degree students",
            "location": "Bengaluru",
            "status": "approved",
        }
        weak_listing = {
            "id": "l2",
            "title": "Mechanical CAD Workshop",
            "description": "Learn AutoCAD drafting.",
            "type": "skill-development",
            "skills": ["AutoCAD", "SolidWorks"],
            "eligibility": "PhD required",
            "location": "Chennai",
            "status": "approved",
        }

        strong = score_listing(profile, strong_listing)
        weak = score_listing(profile, weak_listing)

        self.assertGreater(strong["score"], 80)
        self.assertEqual(strong["matched_skills"], ["Python", "Flask"])
        self.assertTrue(strong["education_matched"])
        self.assertTrue(strong["location_matched"])
        self.assertEqual(weak["score"], 0)

    def test_recommendation_avoids_substring_false_positives(self):
        profile = {
            "name": "Ananya",
            "email": "ananya@example.com",
            "role": "youth",
            "education": "High School / 12th",
            "skills": ["Java", "C", "Go"],
            "interests": ["AI"],
            "preferredLocation": "Pune",
        }
        tricky_listing = {
            "id": "l_tricky",
            "title": "Digital Marketing Training in August",
            "description": "Learn email campaigns and social media.",
            "type": "skill-development",
            "skills": ["JavaScript", "Communication", "MongoDB"],
            "eligibility": "Company requires Postgraduate / Master's",
            "location": "Hyderabad",
            "status": "approved",
        }

        result = score_listing(profile, tricky_listing)
        self.assertEqual(result["matched_skills"], [])
        self.assertEqual(result["matched_interests"], [])
        self.assertFalse(result["education_matched"])
        self.assertFalse(result["location_matched"])
        self.assertEqual(result["score"], 0)

    def test_recommend_opportunities_excludes_unapproved_listings(self):
        profile = {
            "name": "Kabir",
            "email": "kabir@example.com",
            "role": "youth",
            "education": "Undergraduate / Bachelor's",
            "skills": ["Python"],
            "interests": ["Data Science"],
            "preferredLocation": "Remote",
        }
        listings = [
            {
                "id": "approved_1",
                "title": "Data Science Internship",
                "description": "Analyze datasets with Python.",
                "type": "internship",
                "skills": ["Python"],
                "eligibility": "Any student",
                "location": "Remote",
                "status": "approved",
            },
            {
                "id": "pending_1",
                "title": "Pending Python Role",
                "description": "Python Data Science.",
                "type": "internship",
                "skills": ["Python"],
                "eligibility": "Any student",
                "location": "Remote",
                "status": "pending",
            },
            {
                "id": "rejected_1",
                "title": "Rejected Role",
                "description": "Python",
                "type": "internship",
                "skills": ["Python"],
                "eligibility": "Any",
                "location": "Remote",
                "status": "rejected",
            },
            {
                "id": "removed_1",
                "title": "Removed Role",
                "description": "Python",
                "type": "internship",
                "skills": ["Python"],
                "eligibility": "Any",
                "location": "Remote",
                "status": "removed",
            },
        ]

        results = recommend_opportunities(profile, listings)
        self.assertEqual([r["listing"]["id"] for r in results], ["approved_1"])


class YouthModuleIntegrationTests(unittest.TestCase):
    """Flask route integration tests for auth, profile CRUD, dashboard, and discovery."""

    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.app.config["FIREBASE_API_KEY"] = "test-api-key"
        self.client = self.app.test_client()

        self.fake_auth = FakeAuthClient()
        self.fake_db = FakeFirestoreDB()

        # Seed listings with mixed statuses
        self.fake_db.collections["listings"] = {
            "list_py": {
                "providerId": "prov_1",
                "title": "Python & Flask Web Internship",
                "description": "Work on Flask web applications and REST APIs.",
                "type": "internship",
                "skills": ["Python", "Flask", "SQL"],
                "eligibility": "Undergraduate / Bachelor's",
                "duration": "3 months",
                "deadline": "2026-12-31",
                "location": "Bengaluru",
                "status": "approved",
            },
            "list_ui": {
                "providerId": "prov_2",
                "title": "UI/UX Design Bootcamp",
                "description": "Hands-on Figma and design systems.",
                "type": "skill-development",
                "skills": ["Figma", "Wireframing"],
                "eligibility": "Open to all students",
                "duration": "6 weeks",
                "deadline": "2026-12-15",
                "location": "Remote",
                "status": "approved",
            },
            "list_pending": {
                "providerId": "prov_1",
                "title": "Unapproved Pending Secret Listing",
                "description": "Should never be visible to youth.",
                "type": "internship",
                "skills": ["Python"],
                "eligibility": "Any",
                "duration": "2 months",
                "deadline": "2026-12-20",
                "location": "Bengaluru",
                "status": "pending",
            },
        }

        self.patchers = [
            patch("app.auth.routes.get_auth", return_value=self.fake_auth),
            patch("app.auth.routes.get_db", return_value=self.fake_db),
            patch("app.youth.routes.get_auth", return_value=self.fake_auth),
            patch("app.youth.routes.get_db", return_value=self.fake_db),
            patch("app.skills.routes.get_db", return_value=self.fake_db),
            patch("app.provider.services.get_db", return_value=self.fake_db),
        ]
        for p in self.patchers:
            p.start()

    def tearDown(self):
        for p in self.patchers:
            p.stop()

    def test_registration_creates_auth_and_exact_firestore_profile(self):
        resp = self.client.post(
            "/register",
            data={
                "name": "Meera Krishnan",
                "email": "meera@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
                "education": "Undergraduate / Bachelor's",
                "skills": "Python, Flask",
                "interests": "Web Development",
                "preferredLocation": "Bengaluru",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/youth/dashboard", resp.headers["Location"])

        stored_users = self.fake_db.collections["users"]
        self.assertEqual(len(stored_users), 1)
        doc = next(iter(stored_users.values()))
        self.assertEqual(set(doc.keys()), set(USER_FIELDS))
        self.assertEqual(doc["role"], "youth")
        self.assertEqual(doc["skills"], ["Python", "Flask"])
        self.assertEqual(doc["interests"], ["Web Development"])
        self.assertEqual(doc["preferredLocation"], "Bengaluru")

    def test_registration_blocks_admin_self_assignment(self):
        resp = self.client.post(
            "/register",
            data={
                "name": "Malicious User",
                "email": "evil@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "admin",
            },
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn(b"admin", resp.data.lower())
        self.assertEqual(len(self.fake_db.collections["users"]), 0)
        self.assertEqual(len(self.fake_auth.users_by_uid), 0)

    def test_login_with_rest_and_id_token_and_logout(self):
        # Register first
        self.client.post(
            "/register",
            data={
                "name": "Rohan Das",
                "email": "rohan@example.com",
                "password": "secret123",
                "confirm_password": "secret123",
                "role": "youth",
                "education": "Diploma / Polytechnic",
                "skills": "Python",
                "interests": "Web Development",
                "preferredLocation": "Remote",
            },
        )
        self.client.get("/logout")

        # Test password login via mocked Firebase REST -> verify_id_token
        with patch("app.auth.routes._sign_in_with_firebase_rest", return_value="token_uid_1"):
            resp = self.client.post(
                "/login",
                data={"email": "rohan@example.com", "password": "secret123"},
                follow_redirects=False,
            )
            self.assertEqual(resp.status_code, 302)
            self.assertIn("/youth/dashboard", resp.headers["Location"])

        # Logout and test JSON idToken login (Firebase JS SDK flow)
        self.client.get("/logout")
        resp_json = self.client.post(
            "/login",
            json={"idToken": "token_uid_1", "email": "rohan@example.com"},
        )
        self.assertEqual(resp_json.status_code, 200)
        self.assertEqual(resp_json.get_json()["status"], "ok")
        self.assertIn("/youth/dashboard", resp_json.get_json()["redirect"])

        # Test invalid idToken rejected
        self.client.get("/logout")
        resp_bad = self.client.post("/login", json={"idToken": "bad-token"})
        self.assertEqual(resp_bad.status_code, 401)

    def test_auth_user_without_profile_redirects_to_profile_creation(self):
        rec = self.fake_auth.create_user("newbie@example.com", "pass1234", "Newbie")
        resp = self.client.post("/login", json={"idToken": f"token_{rec.uid}"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("/youth/profile/create", resp.get_json()["redirect"])

        # Now submit profile creation
        create_resp = self.client.post(
            "/youth/profile/create",
            data={
                "name": "Newbie Youth",
                "role": "youth",
                "education": "High School / 12th",
                "skills": "HTML, CSS",
                "interests": "Design",
                "preferredLocation": "Remote",
            },
            follow_redirects=False,
        )
        self.assertEqual(create_resp.status_code, 302)
        self.assertIn("/youth/dashboard", create_resp.headers["Location"])

        saved = self.fake_db.collections["users"][rec.uid]
        self.assertEqual(set(saved.keys()), set(USER_FIELDS))
        self.assertEqual(saved["name"], "Newbie Youth")
        self.assertEqual(saved["skills"], ["HTML", "CSS"])

    def test_profile_view_edit_and_role_escalation_protection(self):
        self.client.post(
            "/register",
            data={
                "name": "Sana Ali",
                "email": "sana@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
                "education": "Undergraduate / Bachelor's",
                "skills": "Python",
                "interests": "AI",
                "preferredLocation": "Mumbai",
            },
        )

        # View profile
        view_resp = self.client.get("/youth/profile")
        self.assertEqual(view_resp.status_code, 200)
        self.assertIn(b"Sana Ali", view_resp.data)
        self.assertIn(b"Mumbai", view_resp.data)

        # Attempt role escalation to admin via POST
        escalate_resp = self.client.post(
            "/youth/profile",
            data={
                "name": "Sana Ali",
                "role": "admin",
                "education": "Undergraduate / Bachelor's",
                "skills": "Python",
                "interests": "AI",
                "preferredLocation": "Mumbai",
            },
        )
        self.assertEqual(escalate_resp.status_code, 400)
        self.assertEqual(self.fake_db.collections["users"]["uid_1"]["role"], "youth")

        # Valid profile update
        edit_resp = self.client.post(
            "/youth/profile",
            data={
                "name": "Sana Ali Updated",
                "role": "youth",
                "education": "Postgraduate / Master's",
                "skills": "Python, Flask, SQL",
                "interests": "Web Development",
                "preferredLocation": "Bengaluru",
            },
            follow_redirects=True,
        )
        self.assertEqual(edit_resp.status_code, 200)
        self.assertIn(b"Sana Ali Updated", edit_resp.data)
        self.assertIn(b"Bengaluru", edit_resp.data)

        updated = self.fake_db.collections["users"]["uid_1"]
        self.assertEqual(set(updated.keys()), set(USER_FIELDS))
        self.assertEqual(updated["skills"], ["Python", "Flask", "SQL"])

    def test_dashboard_discovery_and_listing_detail_show_approved_only(self):
        self.client.post(
            "/register",
            data={
                "name": "Vikram Rao",
                "email": "vikram@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
                "education": "Undergraduate / Bachelor's",
                "skills": "Python, Flask",
                "interests": "Web Development",
                "preferredLocation": "Bengaluru",
            },
        )

        dash_resp = self.client.get("/youth/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        self.assertIn(b"Python &amp; Flask Web Internship", dash_resp.data)
        self.assertNotIn(b"Unapproved Pending Secret Listing", dash_resp.data)

        disc_resp = self.client.get("/youth/discover?type=internship")
        self.assertEqual(disc_resp.status_code, 200)
        self.assertIn(b"Python &amp; Flask Web Internship", disc_resp.data)
        self.assertNotIn(b"UI/UX Design Bootcamp", disc_resp.data)
        self.assertNotIn(b"Unapproved Pending Secret Listing", disc_resp.data)

        # Detail of approved listing works
        detail_ok = self.client.get("/youth/listings/list_py")
        self.assertEqual(detail_ok.status_code, 200)
        self.assertIn(b"SQL", detail_ok.data)  # Skill to develop

        # Detail of pending listing is blocked/redirected
        detail_pending = self.client.get("/youth/listings/list_pending", follow_redirects=False)
        self.assertEqual(detail_pending.status_code, 302)
        self.assertIn("/youth/discover", detail_pending.headers["Location"])

    def test_save_apply_tracking_and_dashboard_stats_use_firestore_records(self):
        self.fake_db.collections["listings"]["list_py"]["deadline"] = (
            date.today() + timedelta(days=30)
        ).isoformat()
        self.client.post(
            "/register",
            data={
                "name": "Aarav Patel",
                "email": "aarav@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
                "skills": "Python",
            },
        )
        self.fake_db.collections["listings"]["expired-listing"] = {
            "providerId": "prov_1",
            "title": "Closed Internship",
            "description": "Already closed",
            "type": "internship",
            "skills": ["Python"],
            "eligibility": "Students",
            "duration": "3 months",
            "deadline": "2020-01-01",
            "location": "Remote",
            "status": "approved",
        }

        saved = self.client.post("/youth/save/list_py")
        self.assertEqual(saved.status_code, 302)
        self.assertEqual(len(self.fake_db.collections["saved"]), 1)

        rejected_expired_save = self.client.post("/youth/save/expired-listing")
        self.assertEqual(rejected_expired_save.status_code, 302)
        self.assertEqual(len(self.fake_db.collections["saved"]), 1)

        applied = self.client.post("/youth/apply/list_py")
        self.assertEqual(applied.status_code, 302)
        self.assertEqual(len(self.fake_db.collections["applications"]), 1)
        rejected_expired_application = self.client.post("/youth/apply/expired-listing")
        self.assertEqual(rejected_expired_application.status_code, 302)
        self.assertEqual(len(self.fake_db.collections["applications"]), 1)
        expired_detail = self.client.get("/youth/listings/expired-listing")
        self.assertEqual(expired_detail.status_code, 200)
        self.assertIn(b"This opportunity has closed.", expired_detail.data)
        self.assertNotIn(b"Apply Now", expired_detail.data)
        duplicate = self.client.post("/youth/apply/list_py")
        self.assertEqual(duplicate.status_code, 302)
        self.assertEqual(len(self.fake_db.collections["applications"]), 1)

        dashboard = self.client.get("/youth/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Total Applications", dashboard.data)
        self.assertIn(b"Saved Opportunities", dashboard.data)
        self.assertIn(b"Python &amp; Flask Web Internship", dashboard.data)

        saved_doc_id = next(iter(self.fake_db.collections["saved"]))
        removed = self.client.post(f"/youth/unsave/{saved_doc_id}")
        self.assertEqual(removed.status_code, 302)
        self.assertEqual(self.fake_db.collections["saved"], {})

    def test_disabled_firebase_account_cannot_reuse_youth_session(self):
        self.client.post(
            "/register",
            data={
                "name": "Disabled Youth",
                "email": "disabled@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
            },
        )
        self.fake_auth.users_by_uid["uid_1"].disabled = True
        response = self.client.get("/youth/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])
        with self.client.session_transaction() as session:
            self.assertNotIn("user_id", session)
        login = self.client.post(
            "/login",
            data={"idToken": "token_uid_1", "email": "disabled@example.com"},
        )
        self.assertEqual(login.status_code, 403)
        self.assertIn(b"disabled", login.data.lower())

    def test_skills_catalog_is_public_and_personalizes_course_matches(self):
        public_resp = self.client.get("/skills")
        self.assertEqual(public_resp.status_code, 200)
        self.assertIn(b"Free Courses &amp; Certifications", public_resp.data)
        self.assertIn(b"Python Course", public_resp.data)
        self.assertIn(b"Sign in for Matches", public_resp.data)

        self.client.post(
            "/register",
            data={
                "name": "Learning Youth",
                "email": "learning@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
                "skills": "Python",
                "interests": "Web Development",
            },
        )
        personalized_resp = self.client.get("/skills")
        self.assertEqual(personalized_resp.status_code, 200)
        self.assertIn(b"High match", personalized_resp.data)
        self.assertIn(b"70% match", personalized_resp.data)
        self.assertIn(b"skills: Python", personalized_resp.data)

    def test_duplicate_email_registration_and_unauthenticated_guards(self):
        # Unauthenticated youth routes redirect to /login
        for protected_path in ("/youth/dashboard", "/youth/profile", "/youth/discover", "/youth/profile/create"):
            guard_resp = self.client.get(protected_path, follow_redirects=False)
            self.assertEqual(guard_resp.status_code, 302)
            self.assertIn("/login", guard_resp.headers["Location"])

        # Register once
        self.client.post(
            "/register",
            data={
                "name": "User One",
                "email": "dup@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
                "education": "Undergraduate / Bachelor's",
                "skills": "Python",
                "interests": "Backend",
                "preferredLocation": "Remote",
            },
        )
        self.client.get("/logout")

        # Duplicate registration should fail gracefully
        dup_resp = self.client.post(
            "/register",
            data={
                "name": "User Two",
                "email": "dup@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
            },
        )
        self.assertEqual(dup_resp.status_code, 400)
        self.assertIn(b"already exists", dup_resp.data.lower())

    def test_provider_role_isolation_and_discover_filters(self):
        # Provider registration succeeds and cannot access youth-only routes
        prov_resp = self.client.post(
            "/register",
            data={
                "name": "TechOrg Provider",
                "email": "provider@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "provider",
            },
            follow_redirects=True,
        )
        self.assertEqual(prov_resp.status_code, 200)
        self.assertIn(b"provider", prov_resp.data.lower())

        blocked = self.client.get("/youth/dashboard", follow_redirects=False)
        self.assertEqual(blocked.status_code, 302)
        self.assertNotIn("/youth/dashboard", blocked.headers["Location"])
        self.client.get("/logout")

        # Youth discovery filtering (only_matches & keyword & location)
        self.client.post(
            "/register",
            data={
                "name": "Design Youth",
                "email": "design@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "role": "youth",
                "education": "High School / 12th",
                "skills": "Figma",
                "interests": "Design",
                "preferredLocation": "Remote",
            },
        )

        match_only = self.client.get("/youth/discover?only_matches=1&location=Remote")
        self.assertEqual(match_only.status_code, 200)
        self.assertIn(b"UI/UX Design Bootcamp", match_only.data)
        self.assertNotIn(b"Python &amp; Flask Web Internship", match_only.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
