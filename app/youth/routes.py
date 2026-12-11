"""Youth profile management, dashboard, and rule-based opportunity discovery routes."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from functools import wraps
from typing import Any

from firebase_admin import auth as firebase_auth
from firebase_admin.exceptions import FirebaseError
from flask import flash, redirect, render_template, request, session, url_for

from app.firebase_config import get_auth, get_db
from app.skills.catalog import filter_skill_topics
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


@youth.before_request
def enforce_enabled_youth_account():
    """End protected youth sessions after an administrator disables the Auth account."""
    uid = session.get("user_id")
    if session.get("role") != "youth" or not uid:
        return None

    try:
        auth_user = get_auth().get_user(uid)
    except firebase_auth.UserNotFoundError:
        session.clear()
        flash("This account is no longer available. Please sign in again.", "danger")
        return redirect(url_for("auth.login"))
    except FirebaseError as exc:
        flash(f"Unable to verify account access: {exc}", "danger")
        return redirect(url_for("auth.login"))

    if auth_user.disabled:
        session.clear()
        flash("This account has been disabled. Contact platform support.", "danger")
        return redirect(url_for("auth.login"))
    return None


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
        listings.append(_deadline_fields(data))
    return listings


def _activity_datetime(value: Any) -> datetime | None:
    if hasattr(value, "to_datetime"):
        value = value.to_datetime()
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    return None


def _deadline_fields(listing: dict[str, Any]) -> dict[str, Any]:
    deadline = listing.get("deadline")
    if isinstance(deadline, str) and len(deadline.strip()) == 10:
        try:
            parsed = datetime.combine(
                date.fromisoformat(deadline.strip()),
                datetime.max.time(),
                tzinfo=timezone.utc,
            )
        except ValueError:
            parsed = None
    else:
        parsed = _activity_datetime(deadline)
    if parsed is None and isinstance(deadline, date):
        parsed = datetime.combine(deadline, datetime.max.time(), tzinfo=timezone.utc)
    if parsed is None and deadline:
        try:
            parsed = datetime.fromisoformat(str(deadline).strip().replace("Z", "+00:00"))
        except ValueError:
            pass
        if parsed and parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

    listing["deadline_dt"] = parsed
    listing["deadline_str"] = parsed.strftime("%d %b %Y") if parsed else "N/A"
    now = datetime.now(tz=timezone.utc)
    listing["is_expired"] = bool(parsed and parsed < now)
    listing["deadline_soon"] = bool(parsed and now <= parsed <= now + timedelta(days=7))
    return listing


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
        db = get_db()
        application_docs = list(
            db.collection("applications").where("userId", "==", uid).stream()
        )
        saved_docs = list(db.collection("saved").where("userId", "==", uid).stream())
    except FileNotFoundError as exc:
        flash(str(exc), "danger")
        return render_template(
            "youth/dashboard.html",
            profile=normalize_profile_doc({"name": session.get("name", ""), "email": session.get("email", ""), "role": "youth"}),
            completeness={"percent": 0, "completed": 0, "total": 6, "missing": []},
            recommendations=[],
            stats={
                "total_approved": 0,
                "matched_count": 0,
                "skills_count": 0,
                "interests_count": 0,
                "total_applications": 0,
                "active_applications": 0,
                "saved_count": 0,
            },
            skill_focus=[],
            recent_activity=[],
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
        "total_applications": len(application_docs),
        "active_applications": sum(
            1
            for doc in application_docs
            if str((doc.to_dict() or {}).get("status") or "pending").lower()
            not in {"accepted", "rejected", "withdrawn", "closed"}
        ),
        "saved_count": len(saved_docs),
    }
    dated_applications = []
    for doc in application_docs:
        application_data = dict(doc.to_dict() or {})
        applied_at = _activity_datetime(application_data.get("appliedOn"))
        dated_applications.append({
            "listing_id": application_data.get("listingId"),
            "status": str(application_data.get("status") or "pending").lower(),
            "date": applied_at.strftime("%d %b %Y") if applied_at else "Date not recorded",
            "sort_date": applied_at or datetime.min.replace(tzinfo=timezone.utc),
        })
    dated_applications.sort(key=lambda activity: activity["sort_date"], reverse=True)
    recent_activity = []
    for application in dated_applications[:5]:
        listing_id = application.pop("listing_id")
        listing_doc = db.collection("listings").document(listing_id).get() if listing_id else None
        listing_data = listing_doc.to_dict() if listing_doc and listing_doc.exists else {}
        recent_activity.append({
            "title": listing_data.get("title") or "Opportunity no longer available",
            "status": application["status"],
            "date": application["date"],
        })

    skill_focus = [
        topic
        for topic in filter_skill_topics(
            user_skills=profile["skills"],
            user_interests=profile["interests"],
        )
        if topic["score"] and topic["score"] > 0
    ][:4]

    return render_template(
        "youth/dashboard.html",
        profile=profile,
        completeness=completeness,
        recommendations=ranked[:6],
        stats=stats,
        skill_focus=skill_focus,
        recent_activity=recent_activity[:5],
    )


@youth.route("/saved")
@_youth_required
def saved_listings():
    db = get_db()
    uid = session["user_id"]
    saved_docs = db.collection("saved").where("userId", "==", uid).stream()
    listings = []
    for saved_doc in saved_docs:
        saved_data = saved_doc.to_dict() or {}
        listing_id = saved_data.get("listingId")
        if not listing_id:
            continue
        listing_doc = db.collection("listings").document(listing_id).get()
        if not listing_doc.exists:
            continue
        listing = dict(listing_doc.to_dict() or {})
        listing["id"] = listing_doc.id
        listing["saved_doc_id"] = saved_doc.id
        listings.append(_deadline_fields(listing))
    return render_template("youth/saved.html", listings=listings)


@youth.route("/save/<listing_id>", methods=["POST"])
@_youth_required
def save_listing(listing_id: str):
    db = get_db()
    uid = session["user_id"]
    listing_doc = db.collection("listings").document(listing_id).get()
    listing = dict(listing_doc.to_dict() or {}) if listing_doc.exists else {}
    if listing.get("status") != "approved" or _deadline_fields(listing)["is_expired"]:
        flash("This opportunity is not available to save.", "danger")
        return redirect(url_for("youth.discover"))

    existing = db.collection("saved").where("userId", "==", uid).stream()
    if any((doc.to_dict() or {}).get("listingId") == listing_id for doc in existing):
        flash("You have already saved this opportunity.", "info")
    else:
        db.collection("saved").add({"userId": uid, "listingId": listing_id})
        flash("Opportunity saved successfully.", "success")
    return redirect(url_for("youth.discover"))


@youth.route("/unsave/<saved_doc_id>", methods=["POST"])
@_youth_required
def unsave_listing(saved_doc_id: str):
    db = get_db()
    saved_ref = db.collection("saved").document(saved_doc_id)
    saved_doc = saved_ref.get()
    if not saved_doc.exists or (saved_doc.to_dict() or {}).get("userId") != session["user_id"]:
        flash("Action not allowed.", "danger")
        return redirect(url_for("youth.saved_listings"))
    saved_ref.delete()
    flash("Opportunity removed from saved.", "info")
    return redirect(url_for("youth.saved_listings"))


@youth.route("/apply/<listing_id>", methods=["POST"])
@_youth_required
def apply(listing_id: str):
    db = get_db()
    uid = session["user_id"]
    listing_doc = db.collection("listings").document(listing_id).get()
    listing = dict(listing_doc.to_dict() or {}) if listing_doc.exists else {}
    if listing.get("status") != "approved" or _deadline_fields(listing)["is_expired"]:
        flash("This opportunity is not available for applications.", "danger")
        return redirect(url_for("youth.applications"))

    existing = db.collection("applications").where("userId", "==", uid).stream()
    if any((doc.to_dict() or {}).get("listingId") == listing_id for doc in existing):
        flash("You have already applied for this opportunity.", "info")
        return redirect(url_for("youth.applications"))

    db.collection("applications").add({
        "userId": uid,
        "listingId": listing_id,
        "appliedOn": datetime.now(tz=timezone.utc),
        "status": "pending",
    })
    flash("Application submitted successfully.", "success")
    return redirect(url_for("youth.applications"))


@youth.route("/applications")
@_youth_required
def applications():
    db = get_db()
    uid = session["user_id"]
    application_docs = db.collection("applications").where("userId", "==", uid).stream()
    rows = []
    for doc in application_docs:
        application = dict(doc.to_dict() or {})
        applied_on = _activity_datetime(application.get("appliedOn"))
        application["appliedOn_str"] = (
            applied_on.strftime("%d %b %Y") if applied_on else "Date not recorded"
        )
        listing_id = application.get("listingId")
        listing_doc = db.collection("listings").document(listing_id).get() if listing_id else None
        listing = dict(listing_doc.to_dict() or {}) if listing_doc and listing_doc.exists else {}
        if listing:
            listing["id"] = listing_doc.id
            listing = _deadline_fields(listing)
        rows.append({"application": application, "listing": listing, "_date": applied_on})
    rows.sort(key=lambda row: row["_date"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    for row in rows:
        row.pop("_date")
    return render_template("youth/applications.html", applications=rows)


@youth.route("/deadlines")
@_youth_required
def deadlines():
    listings = []
    for data in _query_approved_listings():
        listing = _deadline_fields(dict(data))
        if listing["deadline_soon"]:
            listings.append(listing)
    listings.sort(key=lambda listing: listing["deadline_dt"] or datetime.max.replace(tzinfo=timezone.utc))
    return render_template("youth/deadlines.html", upcoming=listings)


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
    listing = _deadline_fields(listing)

    match_info = score_listing(user_profile, listing)

    return render_template(
        "youth/listing_detail.html",
        profile=user_profile,
        listing=listing,
        match=match_info,
    )
