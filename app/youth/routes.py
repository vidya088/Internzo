"""Youth profile management, dashboard, and rule-based opportunity discovery routes."""

from __future__ import annotations

from functools import wraps
from typing import Any

from flask import flash, redirect, render_template, request, session, url_for

from app.firebase_config import get_db
from app.youth import youth
from app.youth.recommendations import (
    build_user_profile_payload,
    calculate_profile_completeness,
    format_deadline,
    normalize_profile_doc,
    parse_comma_list,
    recommend_opportunities,
    score_listing,
)


def _youth_required(view_func):
    """Ensure the current user is authenticated and holds the `youth` role."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to access your youth dashboard and profile.", "warning")
            return redirect(url_for("auth.login"))
        if session.get("role") != "youth":
            flash("This section is available to youth accounts only.", "danger")
            return redirect(url_for("auth.index"))
        return view_func(*args, **kwargs)

    return wrapped


def _load_youth_profile(uid: str) -> dict[str, Any] | None:
    db = get_db()
    doc = db.collection("users").document(uid).get()
    if not doc.exists:
        return None
    return normalize_profile_doc(doc.to_dict())


def _query_approved_listings() -> list[dict[str, Any]]:
    """Fetch only `approved` opportunities from Firestore `listings` collection."""
    db = get_db()
    collection_ref = db.collection("listings")
    try:
        from google.cloud.firestore_v1.base_query import FieldFilter

        docs = collection_ref.where(filter=FieldFilter("status", "==", "approved")).stream()
    except (ImportError, TypeError):
        docs = collection_ref.where("status", "==", "approved").stream()

    listings: list[dict[str, Any]] = []
    for doc in docs:
        data = dict(doc.to_dict() or {})
        if str(data.get("status") or "").strip().lower() != "approved":
            continue
        data["id"] = doc.id
        data["skills"] = parse_comma_list(data.get("skills"))
        data["formatted_deadline"] = format_deadline(data.get("deadline"))
        listings.append(data)
    return listings


@youth.route("/dashboard")
@_youth_required
def dashboard():
    """Youth dashboard displaying profile summary and top rule-based recommendations."""
    uid = session["user_id"]
    try:
        profile = _load_youth_profile(uid)
        if profile is None:
            flash("Please create your youth profile to view personalized recommendations.", "info")
            return redirect(url_for("youth.create_profile"))

        approved_listings = _query_approved_listings()
    except FileNotFoundError as exc:
        flash(str(exc), "danger")
        return render_template(
            "youth/dashboard.html",
            profile=normalize_profile_doc({"name": session.get("name", ""), "email": session.get("email", ""), "role": "youth"}),
            completeness={"percent": 0, "completed": 0, "total": 6, "missing": []},
            recommendations=[],
            stats={"total_approved": 0, "matched_count": 0, "skills_count": 0, "interests_count": 0},
        )
    except Exception as exc:
        flash(f"Unable to load dashboard data: {exc}", "danger")
        return redirect(url_for("auth.index"))

    ranked = recommend_opportunities(profile, approved_listings)
    matched_count = sum(1 for item in ranked if item["score"] > 0)
    completeness = calculate_profile_completeness(profile)

    stats = {
        "total_approved": len(approved_listings),
        "matched_count": matched_count,
        "skills_count": len(profile["skills"]),
        "interests_count": len(profile["interests"]),
    }

    return render_template(
        "youth/dashboard.html",
        profile=profile,
        completeness=completeness,
        recommendations=ranked[:6],
        stats=stats,
    )


@youth.route("/profile/create", methods=["GET", "POST"])
def create_profile():
    """Create or complete the Firestore `users` document for a youth user."""
    if not session.get("user_id"):
        flash("Please log in first to create your profile.", "warning")
        return redirect(url_for("auth.login"))

    if session.get("role") and session.get("role") != "youth":
        flash("Only youth accounts can create a youth profile.", "danger")
        return redirect(url_for("auth.index"))

    uid = session["user_id"]
    existing_profile = None
    try:
        existing_profile = _load_youth_profile(uid)
    except Exception:
        existing_profile = None

    initial = existing_profile or normalize_profile_doc(
        {
            "name": session.get("name", ""),
            "email": session.get("email", ""),
            "role": "youth",
        }
    )

    if request.method == "GET":
        return render_template(
            "youth/profile_create.html",
            profile=initial,
            skills_str=", ".join(initial["skills"]),
            interests_str=", ".join(initial["interests"]),
        )

    requested_role = (request.form.get("role") or "youth").strip().lower()
    if requested_role != "youth":
        flash("Role cannot be changed or elevated to admin.", "danger")
        return (
            render_template(
                "youth/profile_create.html",
                profile=initial,
                skills_str=request.form.get("skills", ""),
                interests_str=request.form.get("interests", ""),
            ),
            400,
        )

    name = (request.form.get("name") or "").strip()
    education = (request.form.get("education") or "").strip()
    skills_raw = request.form.get("skills") or ""
    interests_raw = request.form.get("interests") or ""
    preferred_location = (request.form.get("preferredLocation") or "").strip()
    email = (initial["email"] or session.get("email") or "").strip().lower()

    if not name:
        flash("Full name is required.", "danger")
        initial["education"] = education
        initial["preferredLocation"] = preferred_location
        return (
            render_template(
                "youth/profile_create.html",
                profile=initial,
                skills_str=skills_raw,
                interests_str=interests_raw,
            ),
            400,
        )

    payload = build_user_profile_payload(
        name=name,
        email=email,
        role="youth",
        education=education,
        skills=skills_raw,
        interests=interests_raw,
        preferred_location=preferred_location,
        allow_admin=False,
    )

    try:
        db = get_db()
        db.collection("users").document(uid).set(payload)
    except Exception as exc:
        flash(f"Could not save profile: {exc}", "danger")
        return (
            render_template(
                "youth/profile_create.html",
                profile=initial,
                skills_str=skills_raw,
                interests_str=interests_raw,
            ),
            500,
        )

    session["name"] = payload["name"]
    session["email"] = payload["email"]
    session["role"] = "youth"

    flash("Youth profile saved! Here are opportunities matched to your profile.", "success")
    return redirect(url_for("youth.dashboard"))


@youth.route("/profile", methods=["GET", "POST"])
@_youth_required
def profile():
    """View and update the logged-in youth user's Firestore profile."""
    uid = session["user_id"]

    try:
        user_profile = _load_youth_profile(uid)
    except Exception as exc:
        flash(f"Unable to load profile: {exc}", "danger")
        return redirect(url_for("youth.dashboard"))

    if user_profile is None:
        return redirect(url_for("youth.create_profile"))

    if request.method == "POST":
        requested_role = (request.form.get("role") or "youth").strip().lower()
        if requested_role != "youth":
            flash("Unauthorized role change. Users cannot assign themselves admin or another role.", "danger")
            return (
                render_template(
                    "youth/profile.html",
                    profile=user_profile,
                    completeness=calculate_profile_completeness(user_profile),
                    skills_str=", ".join(user_profile["skills"]),
                    interests_str=", ".join(user_profile["interests"]),
                    edit_mode=True,
                ),
                400,
            )

        name = (request.form.get("name") or "").strip()
        education = (request.form.get("education") or "").strip()
        skills_raw = request.form.get("skills") or ""
        interests_raw = request.form.get("interests") or ""
        preferred_location = (request.form.get("preferredLocation") or "").strip()

        if not name:
            flash("Full name cannot be empty.", "danger")
            return (
                render_template(
                    "youth/profile.html",
                    profile=user_profile,
                    completeness=calculate_profile_completeness(user_profile),
                    skills_str=skills_raw,
                    interests_str=interests_raw,
                    edit_mode=True,
                ),
                400,
            )

        updated_payload = build_user_profile_payload(
            name=name,
            email=user_profile["email"] or session.get("email", ""),
            role="youth",
            education=education,
            skills=skills_raw,
            interests=interests_raw,
            preferred_location=preferred_location,
            allow_admin=False,
        )

        try:
            db = get_db()
            db.collection("users").document(uid).set(updated_payload)
        except Exception as exc:
            flash(f"Failed to update profile: {exc}", "danger")
            return (
                render_template(
                    "youth/profile.html",
                    profile=user_profile,
                    completeness=calculate_profile_completeness(user_profile),
                    skills_str=skills_raw,
                    interests_str=interests_raw,
                    edit_mode=True,
                ),
                500,
            )

        session["name"] = updated_payload["name"]
        flash("Your profile has been updated.", "success")
        return redirect(url_for("youth.profile"))

    edit_mode = request.args.get("edit") == "1"
    return render_template(
        "youth/profile.html",
        profile=user_profile,
        completeness=calculate_profile_completeness(user_profile),
        skills_str=", ".join(user_profile["skills"]),
        interests_str=", ".join(user_profile["interests"]),
        edit_mode=edit_mode,
    )


@youth.route("/discover")
@_youth_required
def discover():
    """Browse and filter approved opportunities ranked by youth profile fit."""
    uid = session["user_id"]
    search_query = (request.args.get("q") or "").strip()
    listing_type = (request.args.get("type") or "all").strip().lower()
    location_filter = (request.args.get("location") or "").strip()
    only_matches = request.args.get("only_matches") == "1"
    sort_by = (request.args.get("sort") or "recommended").strip().lower()

    try:
        user_profile = _load_youth_profile(uid)
        if user_profile is None:
            return redirect(url_for("youth.create_profile"))

        approved_listings = _query_approved_listings()
    except Exception as exc:
        flash(f"Unable to load opportunities: {exc}", "danger")
        return redirect(url_for("youth.dashboard"))

    recommendations = recommend_opportunities(
        user_profile,
        approved_listings,
        search_query=search_query,
        listing_type=listing_type,
        location_filter=location_filter,
        only_matches=only_matches,
        sort_by=sort_by,
    )

    return render_template(
        "youth/discover.html",
        profile=user_profile,
        recommendations=recommendations,
        total_approved=len(approved_listings),
        filters={
            "q": search_query,
            "type": listing_type,
            "location": location_filter,
            "only_matches": only_matches,
            "sort": sort_by,
        },
    )


@youth.route("/listings/<listing_id>")
@_youth_required
def listing_detail(listing_id: str):
    """Display full details and skill-match breakdown for an approved listing."""
    uid = session["user_id"]

    try:
        user_profile = _load_youth_profile(uid)
        if user_profile is None:
            return redirect(url_for("youth.create_profile"))

        doc = get_db().collection("listings").document(listing_id).get()
    except Exception as exc:
        flash(f"Unable to load opportunity details: {exc}", "danger")
        return redirect(url_for("youth.discover"))

    if not doc.exists:
        flash("Opportunity not found.", "warning")
        return redirect(url_for("youth.discover"))

    listing = dict(doc.to_dict() or {})
    if str(listing.get("status") or "").strip().lower() != "approved":
        flash("This opportunity is not currently approved for youth discovery.", "warning")
        return redirect(url_for("youth.discover"))

    listing["id"] = doc.id
    listing["skills"] = parse_comma_list(listing.get("skills"))
    listing["formatted_deadline"] = format_deadline(listing.get("deadline"))

    match_info = score_listing(user_profile, listing)

    return render_template(
        "youth/listing_detail.html",
        profile=user_profile,
        listing=listing,
        match=match_info,
    )
