"""Service layer for provider authentication, organization profiles, and listings.

All Firestore writes strictly adhere to the shared schema:
- ``providers`` collection: organizationName, contact, location, verificationStatus
- ``listings`` collection: providerId, title, description, type, skills,
  eligibility, duration, deadline, location, status
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from typing import Any

from firebase_admin import auth as firebase_auth_module
from firebase_admin.exceptions import FirebaseError

from app.firebase_config import get_auth, get_db

try:
    from google.api_core.exceptions import GoogleAPIError
except ImportError:  # pragma: no cover - fallback when google.api_core is absent
    GoogleAPIError = FirebaseError

try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:  # pragma: no cover - fallback when firestore_v1 is absent
    FieldFilter = None


# Exact Firestore field contracts (do not add extra fields)
PROVIDER_FIELDS = (
    "organizationName",
    "contact",
    "location",
    "verificationStatus",
)

LISTING_FIELDS = (
    "providerId",
    "title",
    "description",
    "type",
    "skills",
    "eligibility",
    "duration",
    "deadline",
    "location",
    "status",
)

ALLOWED_OPPORTUNITY_TYPES = (
    ("internship", "Internship"),
    ("apprenticeship", "Apprenticeship"),
    ("workshop", "Workshop"),
    ("skill-development", "Skill-Development Course"),
)
OPPORTUNITY_TYPE_VALUES = {value for value, _ in ALLOWED_OPPORTUNITY_TYPES}
OPPORTUNITY_TYPE_LABELS = dict(ALLOWED_OPPORTUNITY_TYPES)

ALLOWED_VERIFICATION_STATUSES = ("pending", "verified", "rejected")
ALLOWED_LISTING_STATUSES = ("pending", "approved", "rejected", "removed")

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ProviderServiceError(Exception):
    """Domain error raised for validation, auth, or configuration failures."""


def get_firebase_web_config() -> dict[str, str]:
    """Return optional Firebase Web SDK config from environment variables."""
    api_key = os.environ.get("FIREBASE_WEB_API_KEY", "").strip()
    auth_domain = os.environ.get("FIREBASE_AUTH_DOMAIN", "").strip()
    project_id = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
    app_id = os.environ.get("FIREBASE_APP_ID", "").strip()
    if not (api_key and auth_domain and project_id):
        return {}
    config = {
        "apiKey": api_key,
        "authDomain": auth_domain,
        "projectId": project_id,
    }
    if app_id:
        config["appId"] = app_id
    return config


def _clean_text(value: Any) -> str:
    """Normalize form string input by stripping surrounding whitespace."""
    if value is None:
        return ""
    return str(value).strip()


def validate_email(email: str) -> str:
    """Validate and normalize an email address."""
    cleaned = _clean_text(email).lower()
    if not cleaned or not EMAIL_PATTERN.match(cleaned):
        raise ProviderServiceError("Please enter a valid email address.")
    return cleaned


def validate_organization_details(
    organization_name: str,
    contact: str,
    location: str,
) -> dict[str, str]:
    """Validate and return normalized organization profile input."""
    org_name = _clean_text(organization_name)
    org_contact = _clean_text(contact)
    org_location = _clean_text(location)

    if not org_name or len(org_name) < 2:
        raise ProviderServiceError("Organization name must be at least 2 characters.")
    if not org_contact or len(org_contact) < 5:
        raise ProviderServiceError(
            "Please provide a valid official contact email or phone number."
        )
    if not org_location or len(org_location) < 2:
        raise ProviderServiceError("Please enter the organization location.")

    return {
        "organizationName": org_name,
        "contact": org_contact,
        "location": org_location,
    }


def parse_skills(skills_input: Any) -> list[str]:
    """Parse comma-separated or list skills into a deduplicated list."""
    if isinstance(skills_input, list):
        raw_items = [str(item) for item in skills_input]
    else:
        raw_items = _clean_text(skills_input).split(",")

    skills: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        skill = item.strip()
        if skill and skill.lower() not in seen:
            skills.append(skill)
            seen.add(skill.lower())

    if not skills:
        raise ProviderServiceError("Please enter at least one required skill.")
    return skills


def parse_deadline(deadline_raw: str) -> datetime:
    """Parse YYYY-MM-DD deadline input into a UTC datetime for Firestore timestamp."""
    cleaned = _clean_text(deadline_raw)
    if not cleaned:
        raise ProviderServiceError("Please select an application deadline.")

    try:
        parsed_date = datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ProviderServiceError("Deadline must be a valid date (YYYY-MM-DD).") from exc

    if parsed_date < date.today():
        raise ProviderServiceError("Application deadline cannot be in the past.")

    return datetime(
        parsed_date.year,
        parsed_date.month,
        parsed_date.day,
        23,
        59,
        59,
        tzinfo=timezone.utc,
    )


def format_deadline_input(deadline_val: Any) -> str:
    """Format a Firestore timestamp, datetime, or string as YYYY-MM-DD."""
    if deadline_val is None:
        return ""
    if hasattr(deadline_val, "to_datetime"):
        deadline_val = deadline_val.to_datetime()
    if isinstance(deadline_val, datetime):
        return deadline_val.strftime("%Y-%m-%d")
    if isinstance(deadline_val, date):
        return deadline_val.strftime("%Y-%m-%d")
    text = str(deadline_val).strip()
    return text[:10] if len(text) >= 10 else text


def format_deadline_display(deadline_val: Any) -> str:
    """Format a deadline value into a human-readable date string."""
    iso_date = format_deadline_input(deadline_val)
    if not iso_date:
        return "Not specified"
    try:
        parsed = datetime.strptime(iso_date, "%Y-%m-%d")
        return parsed.strftime("%d %b %Y")
    except ValueError:
        return iso_date


def _normalize_provider_doc(data: dict[str, Any] | None) -> dict[str, str] | None:
    """Return a provider dict containing strictly the allowed schema fields."""
    if not data:
        return None
    status = data.get("verificationStatus", "pending")
    if status not in ALLOWED_VERIFICATION_STATUSES:
        status = "pending"
    return {
        "organizationName": _clean_text(data.get("organizationName")),
        "contact": _clean_text(data.get("contact")),
        "location": _clean_text(data.get("location")),
        "verificationStatus": status,
    }


def _normalize_listing_doc(listing_id: str, data: dict[str, Any]) -> dict[str, Any]:
    """Return a listing dict with exact schema fields plus view helpers."""
    skills = data.get("skills") or []
    if not isinstance(skills, list):
        skills = [str(skills)]

    listing_type = _clean_text(data.get("type"))
    status = _clean_text(data.get("status")) or "pending"
    deadline_raw = data.get("deadline")

    return {
        "id": listing_id,
        "providerId": _clean_text(data.get("providerId")),
        "title": _clean_text(data.get("title")),
        "description": _clean_text(data.get("description")),
        "type": listing_type,
        "typeLabel": OPPORTUNITY_TYPE_LABELS.get(
            listing_type, listing_type.replace("-", " ").title()
        ),
        "skills": [str(skill).strip() for skill in skills if str(skill).strip()],
        "eligibility": _clean_text(data.get("eligibility")),
        "duration": _clean_text(data.get("duration")),
        "deadline": deadline_raw,
        "deadlineInput": format_deadline_input(deadline_raw),
        "deadlineDisplay": format_deadline_display(deadline_raw),
        "location": _clean_text(data.get("location")),
        "status": status if status in ALLOWED_LISTING_STATUSES else "pending",
    }


def register_provider_account(
    email: str,
    password: str,
    confirm_password: str,
    organization_name: str,
    contact: str,
    location: str,
) -> tuple[str, dict[str, str]]:
    """Register a Firebase Auth user with provider role and create providers/{uid}."""
    cleaned_email = validate_email(email)
    if not password or len(password) < 6:
        raise ProviderServiceError("Password must be at least 6 characters long.")
    if password != confirm_password:
        raise ProviderServiceError("Passwords do not match.")

    org_details = validate_organization_details(organization_name, contact, location)

    auth_client = get_auth()
    db = get_db()

    try:
        user_record = auth_client.create_user(
            email=cleaned_email,
            password=password,
            display_name=org_details["organizationName"],
        )
    except firebase_auth_module.EmailAlreadyExistsError as exc:
        raise ProviderServiceError(
            "An account with this email address already exists."
        ) from exc
    except FirebaseError as exc:
        raise ProviderServiceError(f"Registration failed: {exc}") from exc
    except ValueError as exc:
        raise ProviderServiceError(f"Invalid registration details: {exc}") from exc

    provider_payload = {
        "organizationName": org_details["organizationName"],
        "contact": org_details["contact"],
        "location": org_details["location"],
        "verificationStatus": "pending",
    }

    try:
        # Tag the Firebase Auth user with the provider role claim for cross-module auth.
        auth_client.set_custom_user_claims(user_record.uid, {"role": "provider"})
        # Use uid as the Firestore document ID so no extra userId field is needed.
        db.collection("providers").document(user_record.uid).set(provider_payload)
    except Exception as exc:
        # Clean up the newly created Auth user if profile persistence fails.
        try:
            auth_client.delete_user(user_record.uid)
        except Exception:
            pass
        raise ProviderServiceError(
            "Could not save organization profile. Please try again."
        ) from exc

    return user_record.uid, provider_payload


def _verify_provider_identity(uid: str, decoded_token: dict[str, Any]) -> dict[str, str] | None:
    """Verify the authenticated Firebase user is a provider or has a provider profile."""
    profile = get_provider_profile(uid)
    token_role = decoded_token.get("role")

    if profile is None and token_role != "provider":
        # Also inspect Auth custom claims in case a freshly issued token has not refreshed.
        try:
            user_record = get_auth().get_user(uid)
            claims = getattr(user_record, "custom_claims", None) or {}
            token_role = claims.get("role")
        except Exception:
            token_role = None

    if profile is None and token_role != "provider":
        raise ProviderServiceError(
            "This account is not registered as a provider. Please register as a provider first."
        )

    return profile


def authenticate_with_id_token(id_token: str) -> tuple[str, str, dict[str, str] | None]:
    """Verify a Firebase ID token and confirm provider access."""
    token = _clean_text(id_token)
    if not token:
        raise ProviderServiceError("Authentication token is required.")

    auth_client = get_auth()
    try:
        decoded = auth_client.verify_id_token(token)
    except (
        firebase_auth_module.InvalidIdTokenError,
        firebase_auth_module.ExpiredIdTokenError,
        firebase_auth_module.RevokedIdTokenError,
    ) as exc:
        raise ProviderServiceError(
            "Your authentication session is invalid or expired. Please log in again."
        ) from exc
    except FirebaseError as exc:
        raise ProviderServiceError(f"Authentication verification failed: {exc}") from exc

    uid = decoded.get("uid") or decoded.get("sub")
    if not uid:
        raise ProviderServiceError("Unable to determine authenticated user identity.")

    email = _clean_text(decoded.get("email"))
    profile = _verify_provider_identity(uid, decoded)
    return uid, email, profile


def _sign_in_via_firebase_rest(email: str, password: str, api_key: str) -> str:
    """Sign in via Firebase Auth REST API and return the Firebase ID token."""
    url = (
        "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
        f"?key={api_key}"
    )
    payload = json.dumps(
        {
            "email": email,
            "password": password,
            "returnSecureToken": True,
        }
    ).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        error_code = ""
        try:
            err_body = json.loads(exc.read().decode("utf-8"))
            error_code = err_body.get("error", {}).get("message", "")
        except Exception:
            pass

        if error_code in {
            "EMAIL_NOT_FOUND",
            "INVALID_PASSWORD",
            "INVALID_LOGIN_CREDENTIALS",
        }:
            raise ProviderServiceError("Invalid email or password.") from exc
        if error_code == "USER_DISABLED":
            raise ProviderServiceError("This provider account has been disabled.") from exc
        if error_code.startswith("TOO_MANY_ATTEMPTS"):
            raise ProviderServiceError(
                "Too many failed login attempts. Please wait and try again."
            ) from exc
        raise ProviderServiceError("Unable to sign in with Firebase Authentication.") from exc
    except urllib.error.URLError as exc:
        raise ProviderServiceError(
            "Could not reach Firebase Authentication service. Check network connectivity."
        ) from exc

    id_token = body.get("idToken")
    if not id_token:
        raise ProviderServiceError("Firebase Authentication did not return an ID token.")
    return id_token


def authenticate_with_email_password(
    email: str, password: str
) -> tuple[str, str, dict[str, str] | None]:
    """Authenticate a provider with email and password via Firebase Auth."""
    cleaned_email = validate_email(email)
    if not password:
        raise ProviderServiceError("Please enter your password.")

    api_key = os.environ.get("FIREBASE_WEB_API_KEY", "").strip()
    if not api_key:
        raise ProviderServiceError(
            "Firebase Web API key (FIREBASE_WEB_API_KEY) is not configured in .env "
            "for email/password sign-in."
        )

    id_token = _sign_in_via_firebase_rest(cleaned_email, password, api_key)
    return authenticate_with_id_token(id_token)


def get_provider_profile(uid: str) -> dict[str, str] | None:
    """Fetch the provider profile document from providers/{uid}."""
    try:
        db = get_db()
        snapshot = db.collection("providers").document(uid).get()
    except (FirebaseError, GoogleAPIError) as exc:
        raise ProviderServiceError(
            "Unable to load organization profile from Firestore."
        ) from exc
    if not snapshot.exists:
        return None
    return _normalize_provider_doc(snapshot.to_dict())


def save_provider_profile(
    uid: str,
    organization_name: str,
    contact: str,
    location: str,
) -> dict[str, str]:
    """Create or update providers/{uid} without allowing self-verification."""
    org_details = validate_organization_details(organization_name, contact, location)
    existing = get_provider_profile(uid)

    # Providers cannot approve/verify themselves; rejected profiles re-enter pending review.
    if existing and existing["verificationStatus"] == "verified":
        verification_status = "verified"
    else:
        verification_status = "pending"

    payload = {
        "organizationName": org_details["organizationName"],
        "contact": org_details["contact"],
        "location": org_details["location"],
        "verificationStatus": verification_status,
    }

    try:
        get_db().collection("providers").document(uid).set(payload)
    except (FirebaseError, GoogleAPIError) as exc:
        raise ProviderServiceError(
            "Unable to save organization profile to Firestore."
        ) from exc
    return payload


def _validate_listing_input(form_data: dict[str, Any]) -> dict[str, Any]:
    """Validate opportunity form inputs and return normalized listing fields."""
    title = _clean_text(form_data.get("title"))
    description = _clean_text(form_data.get("description"))
    opportunity_type = _clean_text(form_data.get("type")).lower()
    eligibility = _clean_text(form_data.get("eligibility"))
    duration = _clean_text(form_data.get("duration"))
    location = _clean_text(form_data.get("location"))

    if not title or len(title) < 3:
        raise ProviderServiceError("Opportunity title must be at least 3 characters.")
    if not description or len(description) < 10:
        raise ProviderServiceError("Description must be at least 10 characters.")
    if opportunity_type not in OPPORTUNITY_TYPE_VALUES:
        raise ProviderServiceError("Please select a valid opportunity type.")

    skills = parse_skills(form_data.get("skills"))

    if not eligibility:
        raise ProviderServiceError("Please specify eligibility criteria.")
    if not duration:
        raise ProviderServiceError("Please specify the duration.")

    deadline = parse_deadline(form_data.get("deadline", ""))

    if not location:
        raise ProviderServiceError("Please specify the opportunity location.")

    return {
        "title": title,
        "description": description,
        "type": opportunity_type,
        "skills": skills,
        "eligibility": eligibility,
        "duration": duration,
        "deadline": deadline,
        "location": location,
    }


def create_listing(provider_id: str, form_data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Create a new opportunity in listings with server-enforced pending status."""
    if not get_provider_profile(provider_id):
        raise ProviderServiceError(
            "Please complete your organization profile before posting an opportunity."
        )

    validated = _validate_listing_input(form_data)
    # Enforce server-side providerId and pending status; providers cannot self-approve.
    listing_payload = {
        "providerId": provider_id,
        "title": validated["title"],
        "description": validated["description"],
        "type": validated["type"],
        "skills": validated["skills"],
        "eligibility": validated["eligibility"],
        "duration": validated["duration"],
        "deadline": validated["deadline"],
        "location": validated["location"],
        "status": "pending",
    }

    try:
        doc_ref = get_db().collection("listings").document()
        doc_ref.set(listing_payload)
    except (FirebaseError, GoogleAPIError) as exc:
        raise ProviderServiceError(
            "Unable to submit opportunity to Firestore. Please try again."
        ) from exc
    return doc_ref.id, listing_payload


def _query_listings_by_provider(provider_id: str):
    """Query listings owned by provider_id with FieldFilter fallback for mocks."""
    collection = get_db().collection("listings")
    if FieldFilter is not None:
        try:
            return collection.where(filter=FieldFilter("providerId", "==", provider_id)).stream()
        except TypeError:
            pass
    return collection.where("providerId", "==", provider_id).stream()


def get_provider_listings(
    provider_id: str,
    status_filter: str = "",
    type_filter: str = "",
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Fetch all listings submitted by provider_id along with status summary counts."""
    counts = {
        "total": 0,
        "pending": 0,
        "approved": 0,
        "rejected": 0,
        "removed": 0,
    }
    all_listings: list[dict[str, Any]] = []

    try:
        docs = list(_query_listings_by_provider(provider_id))
    except (FirebaseError, GoogleAPIError) as exc:
        raise ProviderServiceError(
            "Unable to load your submitted opportunities from Firestore."
        ) from exc

    for doc in docs:
        raw = doc.to_dict() or {}
        normalized = _normalize_listing_doc(doc.id, raw)
        all_listings.append(normalized)
        counts["total"] += 1
        status_key = normalized["status"]
        if status_key in counts:
            counts[status_key] += 1

    # Sort newest/soonest deterministically by deadlineInput then title.
    all_listings.sort(
        key=lambda item: (item["deadlineInput"] or "9999-99-99", item["title"].lower())
    )

    clean_status = _clean_text(status_filter).lower()
    clean_type = _clean_text(type_filter).lower()

    filtered = [
        item
        for item in all_listings
        if (not clean_status or item["status"] == clean_status)
        and (not clean_type or item["type"] == clean_type)
    ]
    return filtered, counts


def get_provider_listing(provider_id: str, listing_id: str) -> dict[str, Any] | None:
    """Fetch a single listing and verify it belongs to the authenticated provider."""
    try:
        doc = get_db().collection("listings").document(listing_id).get()
    except (FirebaseError, GoogleAPIError) as exc:
        raise ProviderServiceError(
            "Unable to load opportunity details from Firestore."
        ) from exc
    if not doc.exists:
        return None
    data = doc.to_dict() or {}
    if _clean_text(data.get("providerId")) != provider_id:
        return None
    return _normalize_listing_doc(doc.id, data)


def update_provider_listing(
    provider_id: str, listing_id: str, form_data: dict[str, Any]
) -> dict[str, Any]:
    """Update an owned listing and reset its status to pending for admin re-review."""
    existing = get_provider_listing(provider_id, listing_id)
    if existing is None:
        raise ProviderServiceError("Opportunity not found or access denied.")
    if existing["status"] == "removed":
        raise ProviderServiceError("Removed opportunities cannot be edited.")

    validated = _validate_listing_input(form_data)
    # Any edit returns the listing to pending administrative review.
    updated_payload = {
        "providerId": provider_id,
        "title": validated["title"],
        "description": validated["description"],
        "type": validated["type"],
        "skills": validated["skills"],
        "eligibility": validated["eligibility"],
        "duration": validated["duration"],
        "deadline": validated["deadline"],
        "location": validated["location"],
        "status": "pending",
    }

    try:
        get_db().collection("listings").document(listing_id).set(updated_payload)
    except (FirebaseError, GoogleAPIError) as exc:
        raise ProviderServiceError(
            "Unable to update opportunity in Firestore."
        ) from exc
    return _normalize_listing_doc(listing_id, updated_payload)


def remove_provider_listing(provider_id: str, listing_id: str) -> None:
    """Mark an owned listing as removed without permitting self-approval."""
    existing = get_provider_listing(provider_id, listing_id)
    if existing is None:
        raise ProviderServiceError("Opportunity not found or access denied.")

    try:
        get_db().collection("listings").document(listing_id).update({"status": "removed"})
    except (FirebaseError, GoogleAPIError) as exc:
        raise ProviderServiceError(
            "Unable to remove opportunity in Firestore."
        ) from exc
