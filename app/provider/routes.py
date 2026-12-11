"""Flask routes for Provider Registration & Opportunity Posting Module."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import wraps
from typing import Callable

from flask import (
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.firebase_config import get_db
from app.provider import provider
from app.provider.services import (
    ALLOWED_LISTING_STATUSES,
    ALLOWED_OPPORTUNITY_TYPES,
    ProviderServiceError,
    authenticate_with_email_password,
    authenticate_with_id_token,
    create_listing,
    get_firebase_web_config,
    get_provider_listing,
    get_provider_listings,
    get_provider_profile,
    register_provider_account,
    remove_provider_listing,
    save_provider_profile,
    update_provider_listing,
)


def _get_current_provider_uid() -> str | None:
    """Return the authenticated provider UID from Flask session, if present."""
    if session.get("role") != "provider":
        return None
    return session.get("uid") or session.get("user_id")


def _set_provider_session(uid: str, email: str) -> None:
    """Persist authenticated provider identity in a clean Flask session."""
    session.clear()
    session["uid"] = uid
    session["user_id"] = uid
    session["email"] = email
    session["role"] = "provider"


def provider_required(view_func: Callable) -> Callable:
    """Protect provider-only routes using the authenticated Firebase session."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not _get_current_provider_uid():
            flash("Please log in with a provider account to continue.", "warning")
            return redirect(url_for("provider.login"))
        return view_func(*args, **kwargs)

    return wrapped


@provider.route("/")
def index():
    """Redirect /provider/ to the provider dashboard or login page."""
    if _get_current_provider_uid():
        return redirect(url_for("provider.dashboard"))
    return redirect(url_for("provider.login"))


@provider.route("/register", methods=["GET", "POST"])
def register():
    """Register a new provider via Firebase Auth and create their organization profile."""
    if _get_current_provider_uid():
        return redirect(url_for("provider.dashboard"))

    form_data = {}
    if request.method == "POST":
        form_data = {
            "email": request.form.get("email", ""),
            "organizationName": request.form.get("organizationName", ""),
            "contact": request.form.get("contact", ""),
            "location": request.form.get("location", ""),
        }
        try:
            uid, _ = register_provider_account(
                email=request.form.get("email", ""),
                password=request.form.get("password", ""),
                confirm_password=request.form.get("confirm_password", ""),
                organization_name=request.form.get("organizationName", ""),
                contact=request.form.get("contact", ""),
                location=request.form.get("location", ""),
            )
            _set_provider_session(uid, form_data["email"].strip().lower())
            flash(
                "Provider account created! Your organization profile is pending verification.",
                "success",
            )
            return redirect(url_for("provider.dashboard"))
        except (ProviderServiceError, FileNotFoundError) as exc:
            flash(str(exc), "danger")

    return render_template("provider/register.html", form_data=form_data)


@provider.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate an existing provider using Firebase Authentication."""
    if _get_current_provider_uid():
        return redirect(url_for("provider.dashboard"))

    form_data = {}
    if request.method == "POST":
        id_token = request.form.get("id_token", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        form_data = {"email": email}

        try:
            if id_token:
                uid, user_email, profile = authenticate_with_id_token(id_token)
            else:
                uid, user_email, profile = authenticate_with_email_password(
                    email, password
                )

            _set_provider_session(uid, user_email or email.lower())
            if profile is None:
                flash(
                    "Signed in! Please complete your organization profile to continue.",
                    "info",
                )
                return redirect(url_for("provider.profile"))

            flash("Welcome back! Signed in as provider.", "success")
            return redirect(url_for("provider.dashboard"))
        except (ProviderServiceError, FileNotFoundError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "provider/login.html",
        form_data=form_data,
        firebase_web_config=get_firebase_web_config(),
    )


@provider.route("/session", methods=["POST"])
def create_session():
    """Verify a client-side Firebase ID token and establish a provider session."""
    payload = request.get_json(silent=True) or {}
    id_token = payload.get("idToken") or payload.get("id_token") or ""

    try:
        uid, user_email, profile = authenticate_with_id_token(id_token)
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 500
    except ProviderServiceError as exc:
        return jsonify({"error": str(exc)}), 401

    _set_provider_session(uid, user_email)
    target = url_for("provider.dashboard" if profile else "provider.profile")
    return jsonify({"status": "ok", "uid": uid, "redirect": target}), 200


@provider.route("/logout", methods=["GET", "POST"])
def logout():
    """Clear the authenticated provider session."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("provider.login"))


@provider.route("/dashboard")
@provider_required
def dashboard():
    """Render the provider overview dashboard with org info and listing stats."""
    uid = _get_current_provider_uid()
    try:
        profile = get_provider_profile(uid)
        if profile is None:
            flash(
                "Please complete your organization profile before accessing the dashboard.",
                "info",
            )
            return redirect(url_for("provider.profile"))

        all_listings, counts = get_provider_listings(uid)
    except (ProviderServiceError, FileNotFoundError) as exc:
        flash(str(exc), "danger")
        profile = None
        all_listings = []
        counts = {"total": 0, "pending": 0, "approved": 0, "rejected": 0, "removed": 0}

    return render_template(
        "provider/dashboard.html",
        profile=profile,
        listings=all_listings[:5],
        counts=counts,
        provider_email=session.get("email", ""),
        provider_uid=uid,
    )


@provider.route("/applicants")
@provider_required
def applicants():
    """Show applications only for opportunities owned by the signed-in provider."""
    uid = _get_current_provider_uid()
    try:
        owned_listings, _ = get_provider_listings(uid)
        db = get_db()
        applicant_rows = []
        for listing in owned_listings:
            application_docs = (
                db.collection("applications")
                .where("listingId", "==", listing["id"])
                .stream()
            )
            for application_doc in application_docs:
                application = dict(application_doc.to_dict() or {})
                applicant_id = application.get("userId")
                user_doc = (
                    db.collection("users").document(applicant_id).get()
                    if applicant_id
                    else None
                )
                applicant = user_doc.to_dict() if user_doc and user_doc.exists else {}
                applied_on = application.get("appliedOn")
                if hasattr(applied_on, "to_datetime"):
                    applied_on = applied_on.to_datetime()
                if isinstance(applied_on, datetime):
                    if applied_on.tzinfo is None:
                        applied_on = applied_on.replace(tzinfo=timezone.utc)
                    applied_date = applied_on.strftime("%d %b %Y")
                    sort_date = applied_on.timestamp()
                else:
                    if isinstance(applied_on, str):
                        try:
                            parsed_date = datetime.fromisoformat(applied_on.replace("Z", "+00:00"))
                        except ValueError:
                            parsed_date = None
                        if parsed_date:
                            if parsed_date.tzinfo is None:
                                parsed_date = parsed_date.replace(tzinfo=timezone.utc)
                            sort_date = parsed_date.timestamp()
                        else:
                            sort_date = 0
                    else:
                        sort_date = 0
                    applied_date = str(applied_on) if applied_on else "Date not recorded"
                applicant_skills = applicant.get("skills") or []
                if not isinstance(applicant_skills, list):
                    applicant_skills = [str(applicant_skills)]
                applicant_rows.append({
                    "name": applicant.get("name") or "Youth applicant",
                    "email": applicant.get("email") or "",
                    "education": applicant.get("education") or "",
                    "skills": applicant_skills,
                    "listing_title": listing.get("title") or "Opportunity",
                    "status": str(application.get("status") or "pending").lower(),
                    "applied_date": applied_date,
                    "sort_date": sort_date,
                })
        applicant_rows.sort(key=lambda row: row["sort_date"], reverse=True)
        for row in applicant_rows:
            row.pop("sort_date")
    except (ProviderServiceError, FileNotFoundError) as exc:
        flash(str(exc), "danger")
        applicant_rows = []

    return render_template(
        "provider/applicants.html",
        applicants=applicant_rows,
        applicant_count=len(applicant_rows),
    )


@provider.route("/profile", methods=["GET", "POST"])
@provider_required
def profile():
    """View and update the provider's organization profile and verification info."""
    uid = _get_current_provider_uid()
    try:
        existing_profile = get_provider_profile(uid)
    except (ProviderServiceError, FileNotFoundError) as exc:
        flash(str(exc), "danger")
        existing_profile = None

    form_data = dict(existing_profile) if existing_profile else {}

    if request.method == "POST":
        form_data = {
            "organizationName": request.form.get("organizationName", ""),
            "contact": request.form.get("contact", ""),
            "location": request.form.get("location", ""),
            "verificationStatus": (
                existing_profile.get("verificationStatus", "pending")
                if existing_profile
                else "pending"
            ),
        }
        try:
            saved_profile = save_provider_profile(
                uid=uid,
                organization_name=form_data["organizationName"],
                contact=form_data["contact"],
                location=form_data["location"],
            )
            if saved_profile["verificationStatus"] == "verified":
                flash("Organization profile updated successfully.", "success")
            else:
                flash(
                    "Organization profile saved. Verification status is pending admin review.",
                    "success",
                )
            return redirect(url_for("provider.profile"))
        except (ProviderServiceError, FileNotFoundError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "provider/profile.html",
        profile=existing_profile,
        form_data=form_data,
        provider_email=session.get("email", ""),
        provider_uid=uid,
    )


@provider.route("/listings")
@provider_required
def listings():
    """List all opportunities submitted by the authenticated provider."""
    uid = _get_current_provider_uid()
    status_filter = request.args.get("status", "").strip().lower()
    type_filter = request.args.get("type", "").strip().lower()

    try:
        org_profile = get_provider_profile(uid)
        items, counts = get_provider_listings(
            uid, status_filter=status_filter, type_filter=type_filter
        )
    except (ProviderServiceError, FileNotFoundError) as exc:
        flash(str(exc), "danger")
        org_profile = None
        items = []
        counts = {"total": 0, "pending": 0, "approved": 0, "rejected": 0, "removed": 0}

    return render_template(
        "provider/listings.html",
        profile=org_profile,
        listings=items,
        counts=counts,
        status_filter=status_filter,
        type_filter=type_filter,
        opportunity_types=ALLOWED_OPPORTUNITY_TYPES,
        listing_statuses=ALLOWED_LISTING_STATUSES,
    )


@provider.route("/listings/new", methods=["GET", "POST"])
@provider_required
def new_listing():
    """Submit a new opportunity (always initialized with pending status)."""
    uid = _get_current_provider_uid()
    try:
        org_profile = get_provider_profile(uid)
    except (ProviderServiceError, FileNotFoundError) as exc:
        flash(str(exc), "danger")
        return redirect(url_for("provider.dashboard"))

    if org_profile is None:
        flash(
            "Please complete your organization profile before posting an opportunity.",
            "warning",
        )
        return redirect(url_for("provider.profile"))

    form_data = {
        "location": org_profile.get("location", ""),
    }

    if request.method == "POST":
        form_data = {
            "title": request.form.get("title", ""),
            "description": request.form.get("description", ""),
            "type": request.form.get("type", ""),
            "skills": request.form.get("skills", ""),
            "eligibility": request.form.get("eligibility", ""),
            "duration": request.form.get("duration", ""),
            "deadline": request.form.get("deadline", ""),
            "location": request.form.get("location", ""),
        }
        try:
            create_listing(uid, request.form)
            flash(
                "Opportunity submitted! It is now pending administrative review.",
                "success",
            )
            return redirect(url_for("provider.listings"))
        except (ProviderServiceError, FileNotFoundError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "provider/listing_form.html",
        mode="create",
        form_data=form_data,
        opportunity_types=ALLOWED_OPPORTUNITY_TYPES,
        profile=org_profile,
    )


@provider.route("/listings/<listing_id>/edit", methods=["GET", "POST"])
@provider_required
def edit_listing(listing_id: str):
    """Edit an existing opportunity owned by the provider (resets to pending)."""
    uid = _get_current_provider_uid()
    try:
        org_profile = get_provider_profile(uid)
        existing = get_provider_listing(uid, listing_id)
    except (ProviderServiceError, FileNotFoundError) as exc:
        flash(str(exc), "danger")
        return redirect(url_for("provider.listings"))

    if existing is None:
        flash("Opportunity not found or access denied.", "danger")
        return redirect(url_for("provider.listings"))

    if existing["status"] == "removed":
        flash("Removed opportunities cannot be edited.", "warning")
        return redirect(url_for("provider.listings"))

    form_data = {
        "title": existing["title"],
        "description": existing["description"],
        "type": existing["type"],
        "skills": ", ".join(existing["skills"]),
        "eligibility": existing["eligibility"],
        "duration": existing["duration"],
        "deadline": existing["deadlineInput"],
        "location": existing["location"],
    }

    if request.method == "POST":
        form_data = {
            "title": request.form.get("title", ""),
            "description": request.form.get("description", ""),
            "type": request.form.get("type", ""),
            "skills": request.form.get("skills", ""),
            "eligibility": request.form.get("eligibility", ""),
            "duration": request.form.get("duration", ""),
            "deadline": request.form.get("deadline", ""),
            "location": request.form.get("location", ""),
        }
        try:
            update_provider_listing(uid, listing_id, request.form)
            flash(
                "Opportunity updated and submitted for administrative review.",
                "success",
            )
            return redirect(url_for("provider.listings"))
        except (ProviderServiceError, FileNotFoundError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "provider/listing_form.html",
        mode="edit",
        listing=existing,
        form_data=form_data,
        opportunity_types=ALLOWED_OPPORTUNITY_TYPES,
        profile=org_profile,
    )


@provider.route("/listings/<listing_id>/remove", methods=["POST"])
@provider_required
def remove_listing(listing_id: str):
    """Mark a provider-owned opportunity as removed."""
    uid = _get_current_provider_uid()
    try:
        remove_provider_listing(uid, listing_id)
        flash("Opportunity marked as removed.", "info")
    except (ProviderServiceError, FileNotFoundError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("provider.listings"))
