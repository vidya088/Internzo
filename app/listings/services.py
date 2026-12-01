"""Service layer for retrieving and filtering Firestore listings."""

from datetime import date, datetime, time, timezone
from firebase_admin import firestore as fb_firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from app.firebase_config import get_db

# Allowed status values defined by the project specification
ALLOWED_STATUSES = ("pending", "approved", "rejected", "removed")

# Canonical opportunity types supported by the catalogue UI
OPPORTUNITY_TYPES = [
    ("internship", "Internship"),
    ("apprenticeship", "Apprenticeship"),
    ("workshop", "Workshop"),
    ("skill-development", "Skill-Development Course"),
]

_CANONICAL_TYPE_ALIASES = {
    "internship": "internship",
    "internships": "internship",
    "apprenticeship": "apprenticeship",
    "apprenticeships": "apprenticeship",
    "workshop": "workshop",
    "workshops": "workshop",
    "skill-development": "skill-development",
    "skill-development-course": "skill-development",
    "skill-development-courses": "skill-development",
    "skill-course": "skill-development",
    "skill-courses": "skill-development",
}

_TYPE_LABELS = dict(OPPORTUNITY_TYPES)


def normalize_type_key(value):
    """Normalize an opportunity type string to its canonical key where applicable."""
    if not value:
        return ""
    slug = str(value).strip().lower().replace("_", "-").replace(" ", "-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return _CANONICAL_TYPE_ALIASES.get(slug, slug)


def format_type_label(value):
    """Return a human-readable label for a listing's type field."""
    if not value:
        return "Opportunity"
    key = normalize_type_key(value)
    if key in _TYPE_LABELS:
        return _TYPE_LABELS[key]
    return str(value).strip().replace("-", " ").title()


def _parse_skills(raw_skills):
    """Normalize skills (Firestore array or fallback string) into a list of strings."""
    if isinstance(raw_skills, list):
        return [str(s).strip() for s in raw_skills if str(s).strip()]
    if isinstance(raw_skills, str):
        return [s.strip() for s in raw_skills.split(",") if s.strip()]
    return []


def _parse_deadline(raw_deadline):
    """Convert a Firestore timestamp, datetime, date, or string into formatted metadata."""
    if not raw_deadline:
        return {
            "deadline_display": "Not specified",
            "deadline_iso": "",
            "is_expired": False,
        }

    dt = None
    is_date_only = False

    if isinstance(raw_deadline, datetime):
        dt = raw_deadline
    elif isinstance(raw_deadline, date):
        dt = datetime.combine(raw_deadline, time.max, tzinfo=timezone.utc)
        is_date_only = True
    elif hasattr(raw_deadline, "to_datetime"):
        dt = raw_deadline.to_datetime()
    elif isinstance(raw_deadline, str):
        text = raw_deadline.strip()
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
            try:
                parsed = datetime.strptime(text, fmt)
                if fmt == "%Y-%m-%d":
                    # Treat date-only deadlines as open until the end of that day (UTC)
                    dt = parsed.replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
                    is_date_only = True
                else:
                    dt = parsed
                break
            except ValueError:
                continue
        if dt is None:
            try:
                dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                return {
                    "deadline_display": text,
                    "deadline_iso": text,
                    "is_expired": False,
                }

    if dt is None:
        return {
            "deadline_display": str(raw_deadline),
            "deadline_iso": "",
            "is_expired": False,
        }

    if dt.tzinfo is None:
        dt_utc = dt.replace(tzinfo=timezone.utc)
    else:
        dt_utc = dt.astimezone(timezone.utc)

    now_utc = datetime.now(timezone.utc)
    if is_date_only:
        is_expired = dt_utc.date() < now_utc.date()
    else:
        is_expired = dt_utc < now_utc

    return {
        "deadline_display": dt.strftime("%d %b %Y"),
        "deadline_iso": dt.strftime("%Y-%m-%d"),
        "is_expired": is_expired,
    }


def _resolve_db():
    """Return the Firestore client, handling cases where another module initialized Firebase first."""
    db = get_db()
    if db is None:
        db = fb_firestore.client()
    return db


def normalize_listing(doc_id, data):
    """Build a template-safe dictionary from an existing Firestore listings document."""
    data = data or {}
    raw_status = str(data.get("status", "pending")).strip().lower()
    status = raw_status if raw_status in ALLOWED_STATUSES else "pending"
    deadline_info = _parse_deadline(data.get("deadline"))

    return {
        "id": doc_id,
        "providerId": str(data.get("providerId", "") or "").strip(),
        "title": str(data.get("title", "Untitled Opportunity") or "Untitled Opportunity").strip(),
        "description": str(data.get("description", "") or "").strip(),
        "type": str(data.get("type", "") or "").strip(),
        "type_key": normalize_type_key(data.get("type", "")),
        "type_label": format_type_label(data.get("type", "")),
        "skills": _parse_skills(data.get("skills")),
        "eligibility": str(data.get("eligibility", "") or "").strip(),
        "duration": str(data.get("duration", "") or "").strip(),
        "deadline": data.get("deadline"),
        "deadline_display": deadline_info["deadline_display"],
        "deadline_iso": deadline_info["deadline_iso"],
        "is_expired": deadline_info["is_expired"],
        "location": str(data.get("location", "") or "").strip(),
        "status": status,
    }


def get_approved_listings():
    """Fetch all listings with status == 'approved' from Firestore.

    Returns:
        tuple[list[dict], str | None]: Normalized approved listings and an optional error message.
    """
    try:
        db = _resolve_db()
        query = db.collection("listings").where(
            filter=FieldFilter("status", "==", "approved")
        )
        docs = query.stream()
        results = []
        for doc in docs:
            item = normalize_listing(doc.id, doc.to_dict())
            if item["status"] == "approved":
                results.append(item)

        # Sort by nearest upcoming deadline first, placing unspecified/expired items cleanly
        results.sort(
            key=lambda x: (
                x["is_expired"],
                x["deadline_iso"] or "9999-12-31",
                x["title"].lower(),
            )
        )
        return results, None
    except FileNotFoundError as exc:
        return [], str(exc)
    except Exception as exc:
        return [], f"Unable to load listings from Firestore: {exc}"


def get_approved_listing_by_id(listing_id):
    """Fetch a single approved listing and optional provider profile by document ID.

    Returns:
        tuple[dict | None, dict | None, str | None]:
            (listing_dict, provider_dict, error_message)
    """
    try:
        db = _resolve_db()
        doc = db.collection("listings").document(listing_id).get()
        if not doc.exists:
            return None, None, None

        listing = normalize_listing(doc.id, doc.to_dict())
        # Enforce visibility rule: youth users only see approved listings
        if listing["status"] != "approved":
            return None, None, None

        provider = None
        if listing["providerId"]:
            try:
                provider_doc = db.collection("providers").document(listing["providerId"]).get()
                if provider_doc.exists:
                    provider = provider_doc.to_dict()
            except Exception:
                # Optional provider profile failure must not hide an approved listing
                provider = None

        return listing, provider, None
    except FileNotFoundError as exc:
        return None, None, str(exc)
    except Exception as exc:
        return None, None, f"Unable to load listing details from Firestore: {exc}"


def _matches_type(item_type_key, selected_type):
    """Match listing type against selected filter value using canonical type keys."""
    if not selected_type:
        return True
    target = normalize_type_key(selected_type)
    return item_type_key == target or target in item_type_key


def filter_listings(
    listings,
    query="",
    location="",
    opp_type="",
    skill="",
    eligibility="",
    duration="",
):
    """Filter approved listings by keyword search and individual criteria."""
    q = (query or "").strip().lower()
    loc = (location or "").strip().lower()
    t_filter = (opp_type or "").strip().lower()
    skill_tokens = [s.strip().lower() for s in (skill or "").split(",") if s.strip()]
    elig = (eligibility or "").strip().lower()
    dur = (duration or "").strip().lower()

    filtered = []
    for item in listings:
        # Keyword search across title, description, skills, location, eligibility, type
        if q:
            haystack = " ".join([
                item["title"],
                item["description"],
                item["location"],
                item["eligibility"],
                item["duration"],
                item["type_label"],
                " ".join(item["skills"]),
            ]).lower()
            if q not in haystack:
                continue

        # Location filter (case-insensitive substring match)
        if loc and loc not in item["location"].lower():
            continue

        # Opportunity type filter
        if t_filter and not _matches_type(item["type_key"], t_filter):
            continue

        # Skills filter (supports one or comma-separated skills)
        if skill_tokens:
            item_skills_lower = [s.lower() for s in item["skills"]]
            if not all(
                any(token in s for s in item_skills_lower)
                for token in skill_tokens
            ):
                continue

        # Eligibility filter
        if elig and elig not in item["eligibility"].lower():
            continue

        # Duration filter
        if dur and dur not in item["duration"].lower():
            continue

        filtered.append(item)

    return filtered


def extract_filter_options(listings):
    """Build dynamic dropdown filter options from the retrieved approved listings."""
    locations = sorted({item["location"] for item in listings if item["location"]}, key=str.lower)
    eligibilities = sorted({item["eligibility"] for item in listings if item["eligibility"]}, key=str.lower)
    durations = sorted({item["duration"] for item in listings if item["duration"]}, key=str.lower)
    skills = sorted({s for item in listings for s in item["skills"] if s}, key=str.lower)

    # Preserve standard 4 opportunity types and append any additional types found in Firestore
    known_keys = {key for key, _ in OPPORTUNITY_TYPES}
    types = list(OPPORTUNITY_TYPES)
    for item in listings:
        if item["type_key"] and item["type_key"] not in known_keys:
            known_keys.add(item["type_key"])
            types.append((item["type_key"], item["type_label"]))

    return {
        "locations": locations,
        "types": types,
        "skills": skills,
        "eligibilities": eligibilities,
        "durations": durations,
    }
