"""Rule-based opportunity recommendation engine and profile schema helpers."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

USER_FIELDS = (
    "name",
    "email",
    "role",
    "education",
    "skills",
    "interests",
    "preferredLocation",
)

ALLOWED_SELF_ROLES = ("youth", "provider")
VALID_ROLES = ("youth", "provider", "admin")

_REMOTE_KEYWORDS = {"remote", "online", "virtual", "work from home", "wfh", "anywhere"}

_EDUCATION_LEVELS: list[tuple[int, tuple[str, ...]]] = [
    (5, ("phd", "doctorate", "doctoral")),
    (4, ("master", "postgraduate", "post-graduate", "pg", "m.tech", "mtech", "mca", "msc", "mba", "m.e")),
    (3, ("bachelor", "undergraduate", "under-graduate", "ug", "b.tech", "btech", "b.e", "be ", "bca", "bsc", "b.sc", "b.com", "bcom", "ba ", "graduate", "degree")),
    (2, ("diploma", "polytechnic", "iti", "vocational", "certificate", "bootcamp")),
    (1, ("high school", "higher secondary", "12th", "10+2", "hsc", "10th", "ssc", "secondary", "school")),
]

_OPEN_ELIGIBILITY_KEYWORDS = (
    "any",
    "all students",
    "open to all",
    "anyone",
    "all backgrounds",
    "everyone",
    "no restriction",
)

_STOP_WORDS = {"a", "an", "and", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"}


def parse_comma_list(raw_value: Any) -> list[str]:
    """Convert a comma-separated string or iterable into a clean deduplicated list."""
    if raw_value is None:
        return []

    if isinstance(raw_value, str):
        items = raw_value.split(",")
    elif isinstance(raw_value, (list, tuple, set)):
        items = [str(item) for item in raw_value]
    else:
        return []

    cleaned: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = " ".join(str(item).strip().split())
        if not text:
            continue
        key = text.casefold()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


def build_user_profile_payload(
    name: str,
    email: str,
    role: str = "youth",
    education: str = "",
    skills: Any = None,
    interests: Any = None,
    preferred_location: str = "",
    *,
    allow_admin: bool = False,
) -> dict[str, Any]:
    """Build a Firestore `users` document containing strictly the 7 allowed fields."""
    normalized_role = (role or "youth").strip().lower()
    allowed = VALID_ROLES if allow_admin else ALLOWED_SELF_ROLES
    if normalized_role not in allowed:
        raise ValueError("Invalid role assignment. Self-registration as admin is not allowed.")

    return {
        "name": (name or "").strip(),
        "email": (email or "").strip().lower(),
        "role": normalized_role,
        "education": (education or "").strip(),
        "skills": parse_comma_list(skills),
        "interests": parse_comma_list(interests),
        "preferredLocation": (preferred_location or "").strip(),
    }


def normalize_profile_doc(doc_data: dict[str, Any] | None) -> dict[str, Any]:
    """Return a normalized dict with all 7 expected user fields present."""
    data = doc_data or {}
    return {
        "name": str(data.get("name") or "").strip(),
        "email": str(data.get("email") or "").strip(),
        "role": str(data.get("role") or "youth").strip().lower(),
        "education": str(data.get("education") or "").strip(),
        "skills": parse_comma_list(data.get("skills")),
        "interests": parse_comma_list(data.get("interests")),
        "preferredLocation": str(data.get("preferredLocation") or "").strip(),
    }


def calculate_profile_completeness(profile: dict[str, Any]) -> dict[str, Any]:
    """Compute profile completeness percentage and missing field labels."""
    checks = [
        ("Name", bool(profile.get("name"))),
        ("Email", bool(profile.get("email"))),
        ("Education", bool(profile.get("education"))),
        ("Skills", bool(profile.get("skills"))),
        ("Interests", bool(profile.get("interests"))),
        ("Preferred Location", bool(profile.get("preferredLocation"))),
    ]
    completed = sum(1 for _, ok in checks if ok)
    missing = [label for label, ok in checks if not ok]
    percent = round((completed / len(checks)) * 100)
    return {
        "percent": percent,
        "completed": completed,
        "total": len(checks),
        "missing": missing,
    }


def _tokenize(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[a-z0-9\+\#\.]+", text.casefold()) if tok}


def _contains_whole_phrase(phrase: str, text: str) -> bool:
    escaped = re.escape(phrase.strip().casefold())
    if not escaped:
        return False
    return bool(re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", text.casefold()))


def _term_matches_text(term: str, haystack: str, haystack_tokens: set[str]) -> bool:
    norm_term = term.strip().casefold()
    if not norm_term:
        return False
    if _contains_whole_phrase(norm_term, haystack):
        return True
    term_tokens = _tokenize(norm_term)
    if not term_tokens:
        return False
    return term_tokens.issubset(haystack_tokens)


def _extract_education_level(text: str) -> int | None:
    lowered = text.strip().casefold()
    if not lowered:
        return None
    for rank, keywords in _EDUCATION_LEVELS:
        for kw in keywords:
            if _contains_whole_phrase(kw.strip(), lowered):
                return rank
    return None


def _match_education(user_education: str, listing: dict[str, Any]) -> bool:
    if not user_education.strip():
        return False

    eligibility = str(listing.get("eligibility") or "").strip()
    combined_listing = " ".join(
        [
            eligibility,
            str(listing.get("title") or ""),
            str(listing.get("description") or ""),
        ]
    ).casefold()

    if not eligibility and not combined_listing.strip():
        return False

    eligibility_lower = eligibility.casefold()
    if any(_contains_whole_phrase(kw, eligibility_lower) for kw in _OPEN_ELIGIBILITY_KEYWORDS):
        return True

    user_lower = user_education.strip().casefold()
    if user_lower in eligibility_lower or (eligibility_lower and eligibility_lower in user_lower):
        return True

    user_rank = _extract_education_level(user_education)
    req_rank = _extract_education_level(eligibility or combined_listing)

    if user_rank is not None and req_rank is not None:
        return user_rank >= req_rank

    user_tokens = _tokenize(user_lower) - _STOP_WORDS
    elig_tokens = _tokenize(eligibility_lower or combined_listing) - _STOP_WORDS
    return bool(user_tokens and elig_tokens and (user_tokens & elig_tokens))


def _is_remote(location_text: str) -> bool:
    lowered = location_text.strip().casefold()
    return any(kw in lowered for kw in _REMOTE_KEYWORDS)


def _match_location(preferred_location: str, listing_location: str) -> tuple[bool, int]:
    pref = preferred_location.strip().casefold()
    loc = listing_location.strip().casefold()
    if not loc:
        return False, 0

    if pref and (pref == loc or pref in loc or loc in pref):
        return True, 15

    if _is_remote(loc):
        if pref and _is_remote(pref):
            return True, 15
        return True, 12

    if pref:
        pref_tokens = _tokenize(pref) - _STOP_WORDS
        loc_tokens = _tokenize(loc) - _STOP_WORDS
        if pref_tokens & loc_tokens:
            return True, 15

    return False, 0


def score_listing(user_profile: dict[str, Any], listing: dict[str, Any]) -> dict[str, Any]:
    """Score a single approved listing against a youth profile (0-100 scale)."""
    user_skills = parse_comma_list(user_profile.get("skills"))
    user_interests = parse_comma_list(user_profile.get("interests"))
    user_education = str(user_profile.get("education") or "").strip()
    preferred_location = str(user_profile.get("preferredLocation") or "").strip()

    listing_skills = parse_comma_list(listing.get("skills"))
    listing_title = str(listing.get("title") or "")
    listing_desc = str(listing.get("description") or "")
    listing_type = str(listing.get("type") or "")
    listing_location = str(listing.get("location") or "")

    listing_text = f"{listing_title} {listing_desc} {listing_type}".casefold()
    listing_tokens = _tokenize(listing_text)

    # 1. Skills matching (max 45 points)
    matched_skills: list[str] = []
    missing_skills: list[str] = []

    if listing_skills:
        user_skill_pairs = [(s, s.casefold(), _tokenize(s)) for s in user_skills]
        for req_skill in listing_skills:
            req_lower = req_skill.casefold()
            req_tokens = _tokenize(req_lower)
            matched = any(
                u_lower == req_lower
                or (
                    u_tokens
                    and req_tokens
                    and (
                        u_tokens == req_tokens
                        or req_tokens.issubset(u_tokens)
                        or u_tokens.issubset(req_tokens)
                    )
                )
                for _, u_lower, u_tokens in user_skill_pairs
            )
            if matched:
                matched_skills.append(req_skill)
            else:
                missing_skills.append(req_skill)

        skill_score = round((len(matched_skills) / len(listing_skills)) * 45)
    else:
        for u_skill in user_skills:
            if _term_matches_text(u_skill, listing_text, listing_tokens):
                matched_skills.append(u_skill)
        skill_score = min(15, len(matched_skills) * 5) if matched_skills else 0

    # 2. Interests matching (max 25 points)
    matched_interests: list[str] = []
    interest_haystack = f"{listing_text} {' '.join(listing_skills)}".casefold()
    interest_tokens = _tokenize(interest_haystack)

    for interest in user_interests:
        if _term_matches_text(interest, interest_haystack, interest_tokens):
            matched_interests.append(interest)

    if user_interests:
        interest_score = round((len(matched_interests) / len(user_interests)) * 25)
    else:
        interest_score = 0

    # 3. Education matching (max 15 points)
    education_matched = _match_education(user_education, listing)
    education_score = 15 if education_matched else 0

    # 4. Preferred location matching (max 15 points)
    location_matched, location_score = _match_location(preferred_location, listing_location)

    total_score = min(100, skill_score + interest_score + education_score + location_score)

    reasons: list[str] = []
    if matched_skills:
        reasons.append(f"Skills match: {', '.join(matched_skills)}")
    if matched_interests:
        reasons.append(f"Interests match: {', '.join(matched_interests)}")
    if education_matched:
        reasons.append("Matches your education eligibility")
    if location_matched:
        if _is_remote(listing_location) and not _is_remote(preferred_location):
            reasons.append("Remote opportunity")
        else:
            reasons.append(f"Location match: {listing_location}")

    return {
        "listing": listing,
        "score": total_score,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "matched_interests": matched_interests,
        "education_matched": education_matched,
        "location_matched": location_matched,
        "reasons": reasons,
    }


def format_deadline(deadline_value: Any) -> str:
    """Format Firestore Timestamp, datetime, or string deadline cleanly."""
    if deadline_value is None or deadline_value == "":
        return "Open / Not specified"
    if hasattr(deadline_value, "strftime"):
        return deadline_value.strftime("%d %b %Y")
    if isinstance(deadline_value, str):
        stripped = deadline_value.strip()
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y"):
            try:
                return datetime.strptime(stripped[:19], fmt).strftime("%d %b %Y")
            except ValueError:
                continue
        return stripped
    return str(deadline_value)


def _deadline_sort_key(listing: dict[str, Any]) -> tuple[int, str]:
    val = listing.get("deadline")
    if val is None or val == "":
        return (1, "9999-12-31")
    if hasattr(val, "isoformat"):
        return (0, val.isoformat())
    return (0, str(val))


def recommend_opportunities(
    user_profile: dict[str, Any],
    listings: list[dict[str, Any]],
    *,
    search_query: str = "",
    listing_type: str = "all",
    location_filter: str = "",
    only_matches: bool = False,
    sort_by: str = "recommended",
) -> list[dict[str, Any]]:
    """Filter approved listings and rank them using rule-based profile matching."""
    query_lower = (search_query or "").strip().casefold()
    type_lower = (listing_type or "all").strip().lower()
    loc_lower = (location_filter or "").strip().casefold()

    results: list[dict[str, Any]] = []

    for listing in listings:
        # Enforce approved-only discovery
        if str(listing.get("status") or "").strip().lower() != "approved":
            continue

        if type_lower and type_lower != "all":
            if str(listing.get("type") or "").strip().lower() != type_lower:
                continue

        if loc_lower:
            listing_loc = str(listing.get("location") or "").casefold()
            if loc_lower not in listing_loc:
                continue

        if query_lower:
            searchable = " ".join(
                [
                    str(listing.get("title") or ""),
                    str(listing.get("description") or ""),
                    str(listing.get("eligibility") or ""),
                    str(listing.get("location") or ""),
                    " ".join(parse_comma_list(listing.get("skills"))),
                ]
            ).casefold()
            if query_lower not in searchable:
                continue

        scored = score_listing(user_profile, listing)
        if only_matches and scored["score"] <= 0:
            continue

        results.append(scored)

    if sort_by == "deadline":
        results.sort(key=lambda item: (_deadline_sort_key(item["listing"]), -item["score"]))
    elif sort_by == "title":
        results.sort(key=lambda item: str(item["listing"].get("title") or "").casefold())
    else:
        results.sort(
            key=lambda item: (
                -item["score"],
                -len(item["matched_skills"]),
                str(item["listing"].get("title") or "").casefold(),
            )
        )

    return results
