"""Routes for the Skills & Free Courses / Certifications hub."""

from flask import current_app, flash, render_template, request, session

from app.firebase_config import get_db
from app.skills import skills
from app.skills.catalog import filter_skill_topics, get_skill_categories
from app.youth.recommendations import normalize_profile_doc


def _load_youth_profile_if_signed_in() -> dict | None:
    """Return a normalized signed-in youth profile, or None for other visitors."""
    if session.get("role") != "youth" or not session.get("user_id"):
        return None
    doc = get_db().collection("users").document(session["user_id"]).get()
    if not doc.exists:
        return None
    return normalize_profile_doc(doc.to_dict())


@skills.route("/skills")
def index():
    """Display free courses and certifications grouped by skill/topic."""
    topic_query = (request.args.get("topic") or request.args.get("q") or "").strip()
    category_filter = (request.args.get("category") or "").strip()
    profile = None
    profile_load_error = False
    if session.get("role") == "youth" and session.get("user_id"):
        try:
            profile = _load_youth_profile_if_signed_in()
        except Exception:
            profile_load_error = True
            current_app.logger.exception("Unable to load youth profile for skills matching")
            flash("Your profile could not be loaded, so course matches are unavailable.", "warning")

    topics = filter_skill_topics(
        query=topic_query,
        category=category_filter,
        user_skills=profile["skills"] if profile else [],
        user_interests=profile["interests"] if profile else [],
    )
    categories = get_skill_categories()

    return render_template(
        "skills/index.html",
        topics=topics,
        categories=categories,
        topic_query=topic_query,
        category_filter=category_filter,
        profile=profile,
        profile_load_error=profile_load_error,
        role=session.get("role"),
    )
