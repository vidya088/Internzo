"""Tests for the Catalogue & Listing Module (routes, filters, and Firestore integration)."""

import os
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import MagicMock, patch

from app import create_app


class _FakeDoc:
    """Minimal Firestore DocumentSnapshot test double."""

    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _FakeQuery:
    """Minimal Firestore Query test double supporting FieldFilter('status', '==', 'approved')."""

    def __init__(self, docs):
        self._docs = docs

    def where(self, field_path=None, op_string=None, value=None, filter=None):
        if filter is not None:
            field_path = filter.field_path
            op_string = filter.op_string
            value = filter.value
        if op_string == "==":
            filtered = [
                d for d in self._docs
                if d.to_dict() and d.to_dict().get(field_path) == value
            ]
            return _FakeQuery(filtered)
        return self

    def stream(self):
        return iter(self._docs)


class _FakeDocumentRef:
    """Minimal Firestore DocumentReference test double."""

    def __init__(self, doc_id, docs_map):
        self._doc_id = doc_id
        self._docs_map = docs_map

    def get(self):
        return _FakeDoc(self._doc_id, self._docs_map.get(self._doc_id))


class _FakeCollection:
    """Minimal Firestore CollectionReference test double."""

    def __init__(self, docs_map):
        self._docs_map = docs_map

    def where(self, *args, **kwargs):
        all_docs = [_FakeDoc(doc_id, data) for doc_id, data in self._docs_map.items()]
        return _FakeQuery(all_docs).where(*args, **kwargs)

    def document(self, doc_id):
        return _FakeDocumentRef(doc_id, self._docs_map)


class _FakeFirestoreDB:
    """Minimal Firestore client test double."""

    def __init__(self, collections):
        self._collections = collections

    def collection(self, name):
        return _FakeCollection(self._collections.get(name, {}))


class ListingsModuleTestCase(unittest.TestCase):
    """Verify catalogue display, detail view, search/filtering, and Firestore integration."""

    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

        future_deadline = datetime.now(timezone.utc) + timedelta(days=15)
        past_deadline = datetime.now(timezone.utc) - timedelta(days=3)

        self.fake_listings = {
            "lst-1": {
                "providerId": "prov-1",
                "title": "Backend Python Internship",
                "description": "Build Flask APIs and work with cloud databases.",
                "type": "internship",
                "skills": ["Python", "Flask", "SQL"],
                "eligibility": "Undergraduate CS/IT",
                "duration": "3 months",
                "deadline": future_deadline,
                "location": "Remote",
                "status": "approved",
            },
            "lst-2": {
                "providerId": "prov-2",
                "title": "Electrical Engineering Apprenticeship",
                "description": "Hands-on industrial maintenance apprenticeship.",
                "type": "apprenticeship",
                "skills": ["Circuit Analysis", "Safety"],
                "eligibility": "Diploma Holders",
                "duration": "6 months",
                "deadline": future_deadline,
                "location": "Pune",
                "status": "approved",
            },
            "lst-3": {
                "providerId": "prov-1",
                "title": "UI/UX Design Workshop",
                "description": "Weekend design sprint for youth creators.",
                "type": "workshop",
                "skills": ["Figma", "Wireframing"],
                "eligibility": "Open to all youth",
                "duration": "2 days",
                "deadline": past_deadline,
                "location": "Bengaluru",
                "status": "approved",
            },
            "lst-4": {
                "providerId": "prov-2",
                "title": "Full-Stack Web Skill Course",
                "description": "Structured course covering HTML, CSS, JS, and Flask.",
                "type": "skill-development",
                "skills": ["HTML", "CSS", "JavaScript", "Python"],
                "eligibility": "High School Graduate",
                "duration": "8 weeks",
                "deadline": future_deadline,
                "location": "Hybrid - Mumbai",
                "status": "approved",
            },
            "lst-pending": {
                "providerId": "prov-1",
                "title": "Unapproved Pending Role",
                "description": "Should never appear to youth users.",
                "type": "internship",
                "skills": ["Python"],
                "eligibility": "Any",
                "duration": "1 month",
                "deadline": future_deadline,
                "location": "Remote",
                "status": "pending",
            },
            "lst-rejected": {
                "providerId": "prov-1",
                "title": "Rejected Role",
                "description": "Should never appear to youth users.",
                "type": "workshop",
                "skills": ["Java"],
                "eligibility": "Any",
                "duration": "1 day",
                "deadline": future_deadline,
                "location": "Delhi",
                "status": "rejected",
            },
            "lst-removed": {
                "providerId": "prov-1",
                "title": "Removed Role",
                "description": "Should never appear to youth users.",
                "type": "apprenticeship",
                "skills": ["CAD"],
                "eligibility": "Any",
                "duration": "1 year",
                "deadline": future_deadline,
                "location": "Chennai",
                "status": "removed",
            },
        }

        self.fake_providers = {
            "prov-1": {
                "organizationName": "TechBridge Youth Foundation",
                "contact": "hello@techbridge.example",
                "location": "Bengaluru",
                "verificationStatus": "verified",
            }
        }

        self.fake_db = _FakeFirestoreDB({
            "listings": self.fake_listings,
            "providers": self.fake_providers,
        })

    def test_home_route_is_unique_from_catalogue(self):
        root_routes = [rule for rule in self.app.url_map.iter_rules() if rule.rule == "/"]
        self.assertEqual(len(root_routes), 1)

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)

    def test_homepage_featured_listings_exclude_expired_opportunities(self):
        featured = [
            {"title": "Expired Opportunity", "is_expired": True},
            {"title": "Active Opportunity", "is_expired": False},
        ]
        with patch("app.auth.routes.get_approved_listings", return_value=(featured, None)):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Active Opportunity", response.data)
        self.assertNotIn(b"Expired Opportunity", response.data)

    def test_catalogue_shows_only_approved_listings(self):
        with patch("app.listings.services.get_db", return_value=self.fake_db):
            response = self.client.get("/listings")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)

        # Approved listings appear
        self.assertIn("Backend Python Internship", html)
        self.assertIn("Electrical Engineering Apprenticeship", html)
        self.assertIn("UI/UX Design Workshop", html)
        self.assertIn("Full-Stack Web Skill Course", html)

        # Non-approved listings do not appear
        self.assertNotIn("Unapproved Pending Role", html)
        self.assertNotIn("Rejected Role", html)
        self.assertNotIn("Removed Role", html)

    def test_search_and_individual_filters(self):
        with patch("app.listings.services.get_db", return_value=self.fake_db):
            # Keyword search
            resp_q = self.client.get("/listings?q=Flask")
            html_q = resp_q.get_data(as_text=True)
            self.assertIn("Backend Python Internship", html_q)
            self.assertIn("Full-Stack Web Skill Course", html_q)
            self.assertNotIn("Electrical Engineering Apprenticeship", html_q)

            # Location filter
            resp_loc = self.client.get("/listings?location=Pune")
            html_loc = resp_loc.get_data(as_text=True)
            self.assertIn("Electrical Engineering Apprenticeship", html_loc)
            self.assertNotIn("Backend Python Internship", html_loc)

            # Opportunity type filter
            resp_type = self.client.get("/listings?type=workshop")
            html_type = resp_type.get_data(as_text=True)
            self.assertIn("UI/UX Design Workshop", html_type)
            self.assertNotIn("Backend Python Internship", html_type)

            # Skills filter
            resp_skill = self.client.get("/listings?skills=Figma")
            html_skill = resp_skill.get_data(as_text=True)
            self.assertIn("UI/UX Design Workshop", html_skill)
            self.assertNotIn("Backend Python Internship", html_skill)

            # Eligibility filter
            resp_elig = self.client.get("/listings?eligibility=Diploma")
            html_elig = resp_elig.get_data(as_text=True)
            self.assertIn("Electrical Engineering Apprenticeship", html_elig)
            self.assertNotIn("Full-Stack Web Skill Course", html_elig)

            # Duration filter
            resp_dur = self.client.get("/listings?duration=8+weeks")
            html_dur = resp_dur.get_data(as_text=True)
            self.assertIn("Full-Stack Web Skill Course", html_dur)
            self.assertNotIn("Backend Python Internship", html_dur)

            # Combined filters
            resp_combo = self.client.get("/listings?type=internship&location=Remote&skills=Python")
            html_combo = resp_combo.get_data(as_text=True)
            self.assertIn("Backend Python Internship", html_combo)
            self.assertNotIn("Full-Stack Web Skill Course", html_combo)

    def test_detail_page_displays_approved_listing_and_blocks_non_approved(self):
        with patch("app.listings.services.get_db", return_value=self.fake_db):
            ok_resp = self.client.get("/listings/lst-1")
            self.assertEqual(ok_resp.status_code, 200)
            ok_html = ok_resp.get_data(as_text=True)
            self.assertIn("Backend Python Internship", ok_html)
            self.assertIn("TechBridge Youth Foundation", ok_html)
            self.assertIn("Undergraduate CS/IT", ok_html)
            self.assertIn("3 months", ok_html)
            self.assertIn("Remote", ok_html)
            self.assertIn("approved", ok_html.lower())

            # Non-approved or missing listings must return 404
            for hidden_id in ("lst-pending", "lst-rejected", "lst-removed", "does-not-exist"):
                hidden_resp = self.client.get(f"/listings/{hidden_id}")
                self.assertEqual(hidden_resp.status_code, 404)

    def test_api_listings_returns_approved_json(self):
        with patch("app.listings.services.get_db", return_value=self.fake_db):
            resp = self.client.get("/api/listings?type=skill-development")
            self.assertEqual(resp.status_code, 200)
            payload = resp.get_json()
            self.assertEqual(payload["count"], 1)
            self.assertEqual(payload["listings"][0]["id"], "lst-4")
            self.assertEqual(payload["listings"][0]["status"], "approved")

    def test_missing_service_account_key_handled_gracefully(self):
        # Exercises real app.firebase_config.get_db() when serviceAccountKey.json is absent
        isfile = os.path.isfile

        def isfile_without_service_account(path):
            if str(path).endswith("serviceAccountKey.json"):
                return False
            return isfile(path)

        with patch.dict("os.environ", {"FIREBASE_SERVICE_ACCOUNT_JSON": ""}), \
             patch(
                 "app.firebase_config.os.path.isfile",
                 side_effect=isfile_without_service_account,
             ), \
             patch("app.firebase_config._db", None), \
             patch("app.firebase_config.firebase_admin._apps", {}):
            resp = self.client.get("/listings")
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            self.assertIn("serviceAccountKey.json not found", html)

            api_resp = self.client.get("/api/listings")
            self.assertEqual(api_resp.status_code, 503)

    def test_static_assets_accessible(self):
        for path in (
            "/static/css/style.css",
            "/static/css/listings.css",
            "/static/js/listings.js",
        ):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200)
            resp.close()

    def test_type_alias_normalization_and_active_chip(self):
        with patch("app.listings.services.get_db", return_value=self.fake_db):
            resp = self.client.get("/listings?type=Skill+Development+Course")
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            self.assertIn("Full-Stack Web Skill Course", html)
            self.assertIn("Type: Skill-Development Course", html)

    def test_date_only_deadline_today_not_marked_expired(self):
        from app.listings.services import normalize_listing

        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        normalized = normalize_listing("lst-today", {
            "providerId": "prov-1",
            "title": "Deadline Today Listing",
            "description": "Open until end of today.",
            "type": "workshop",
            "skills": ["Testing"],
            "eligibility": "All",
            "duration": "1 day",
            "deadline": today_str,
            "location": "Remote",
            "status": "approved",
        })
        self.assertFalse(normalized["is_expired"])

    def test_provider_lookup_error_does_not_break_detail_page(self):
        broken_provider_collection = MagicMock()
        broken_provider_collection.document.return_value.get.side_effect = RuntimeError("Permission denied")

        original_collection = self.fake_db.collection

        def custom_collection(name):
            if name == "providers":
                return broken_provider_collection
            return original_collection(name)

        with patch.object(self.fake_db, "collection", side_effect=custom_collection), \
             patch("app.listings.services.get_db", return_value=self.fake_db):
            resp = self.client.get("/listings/lst-1")
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            self.assertIn("Backend Python Internship", html)
            self.assertIn("prov-1", html)

    def test_resolve_db_fallback_when_get_db_returns_none(self):
        with patch("app.listings.services.get_db", return_value=None), \
             patch("app.listings.services.fb_firestore.client", return_value=self.fake_db):
            resp = self.client.get("/listings")
            self.assertEqual(resp.status_code, 200)
            self.assertIn("Backend Python Internship", resp.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
