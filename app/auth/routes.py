"""Authentication routes integrating Firebase Auth and Firestore `users` profiles."""

from __future__ import annotations

import json
import os
import re
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request

from flask import (
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from firebase_admin import auth as firebase_auth
from firebase_admin.exceptions import FirebaseError

from app.auth import auth
from app.firebase_config import get_auth, get_db
from app.listings.services import get_approved_listings
from app.youth.recommendations import (
    ALLOWED_SELF_ROLES,
    VALID_ROLES,
    build_user_profile_payload,
    normalize_profile_doc,
)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_FIREBASE_SIGNIN_URL = (
    "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api_key}"
)


def _sign_in_with_firebase_rest(email: str, password: str, api_key: str) -> str:
    """Authenticate email/password via Firebase Identity Toolkit REST API and return idToken."""
    url = _FIREBASE_SIGNIN_URL.format(api_key=api_key)
    payload = json.dumps(
        {
            "email": email,
            "password": password,
            "returnSecureToken": True,
        }
    ).encode("utf-8")

    req = urllib_request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib_request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            id_token = body.get("idToken")
            if not id_token:
                raise ValueError("Firebase authentication did not return an ID token.")
            return id_token
    except urllib_error.HTTPError as exc:
        raw_err = exc.read().decode("utf-8", errors="ignore")
        try:
            err_json = json.loads(raw_err)
            err_code = err_json.get("error", {}).get("message", "")
        except ValueError:
            err_code = ""

        friendly_map = {
            "INVALID_LOGIN_CREDENTIALS": "Invalid email or password.",
            "INVALID_PASSWORD": "Invalid email or password.",
            "EMAIL_NOT_FOUND": "No account found with that email address.",
            "USER_DISABLED": "This account has been disabled.",
            "TOO_MANY_ATTEMPTS_TRY_LATER": "Too many failed login attempts. Please try again later.",
            "API_KEY_INVALID": "Firebase Web API key is invalid. Check your configuration.",
        }
        for key, message in friendly_map.items():
            if key in err_code:
                raise ValueError(message) from exc
        raise ValueError("Authentication failed. Please check your credentials.") from exc
    except urllib_error.URLError as exc:
        raise ConnectionError("Unable to reach Firebase Authentication service.") from exc


def _resolve_post_login_redirect(role: str) -> str:
    """Return the appropriate landing route for the authenticated user's role."""
    if role == "youth":
        return url_for("youth.dashboard")
    if role == "provider" and "provider.dashboard" in current_app.view_functions:
        return url_for("provider.dashboard")
    if role == "admin" and "admin.dashboard" in current_app.view_functions:
        return url_for("admin.dashboard")
    return url_for("auth.index")


def _set_session_user(uid: str, email: str, name: str, role: str) -> None:
    session.clear()
    session["user_id"] = uid
    session["email"] = email
    session["name"] = name
    session["role"] = role


def _login_error_response(message: str, status_code: int = 400, form_email: str = ""):
    if request.is_json:
        return jsonify({"error": message}), status_code
    flash(message, "danger")
    return (
        render_template(
            "auth/login.html",
            email=form_email,
            firebase_web_config=current_app.config.get("FIREBASE_WEB_CONFIG"),
        ),
        status_code,
    )


@auth.route("/")
def index():
    """Home route: redirects logged-in youth to dashboard, shows landing page otherwise."""
    if session.get("user_id") and session.get("role") == "youth":
        return redirect(url_for("youth.dashboard"))
    featured_listings, error = get_approved_listings()
    featured_listings = [
        listing for listing in featured_listings if not listing.get("is_expired")
    ][:3]
    return render_template(
        "index.html",
        featured_listings=featured_listings[:3],
        featured_listings_unavailable=bool(error),
    )


@auth.route("/register", methods=["GET", "POST"])
def register():
    """Register a new user in Firebase Auth and create their Firestore `users` profile."""
    if session.get("user_id"):
        return redirect(_resolve_post_login_redirect(session.get("role", "youth")))

    form_data: dict[str, str] = {
        "name": "",
        "email": "",
        "role": "youth",
        "education": "",
        "skills": "",
        "interests": "",
        "preferredLocation": "",
    }

    if request.method == "GET":
        return render_template("auth/register.html", form_data=form_data)

    form_data = {
        "name": (request.form.get("name") or "").strip(),
        "email": (request.form.get("email") or "").strip().lower(),
        "role": (request.form.get("role") or "youth").strip().lower(),
        "education": (request.form.get("education") or "").strip(),
        "skills": (request.form.get("skills") or "").strip(),
        "interests": (request.form.get("interests") or "").strip(),
        "preferredLocation": (request.form.get("preferredLocation") or "").strip(),
    }
    password = request.form.get("password") or ""
    confirm_password = request.form.get("confirm_password") or ""

    # Strictly forbid admin self-assignment and unknown roles
    if form_data["role"] not in ALLOWED_SELF_ROLES:
        flash("Invalid role selected. Users cannot assign themselves the admin role.", "danger")
        form_data["role"] = "youth"
        return render_template("auth/register.html", form_data=form_data), 400

    if not form_data["name"]:
        flash("Full name is required.", "danger")
        return render_template("auth/register.html", form_data=form_data), 400

    if not _EMAIL_RE.match(form_data["email"]):
        flash("Please enter a valid email address.", "danger")
        return render_template("auth/register.html", form_data=form_data), 400

    if len(password) < 6:
        flash("Password must be at least 6 characters long.", "danger")
        return render_template("auth/register.html", form_data=form_data), 400

    if password != confirm_password:
        flash("Passwords do not match.", "danger")
        return render_template("auth/register.html", form_data=form_data), 400

    is_youth = form_data["role"] == "youth"
    profile_payload = build_user_profile_payload(
        name=form_data["name"],
        email=form_data["email"],
        role=form_data["role"],
        education=form_data["education"] if is_youth else "",
        skills=form_data["skills"] if is_youth else [],
        interests=form_data["interests"] if is_youth else [],
        preferred_location=form_data["preferredLocation"] if is_youth else "",
        allow_admin=False,
    )

    try:
        auth_client = get_auth()
        db = get_db()
    except FileNotFoundError as exc:
        flash(str(exc), "danger")
        return render_template("auth/register.html", form_data=form_data), 500
    except Exception as exc:
        flash(f"Firebase service error: {exc}", "danger")
        return render_template("auth/register.html", form_data=form_data), 500

    user_record = None
    try:
        user_record = auth_client.create_user(
            email=profile_payload["email"],
            password=password,
            display_name=profile_payload["name"],
        )
        db.collection("users").document(user_record.uid).set(profile_payload)
    except Exception as exc:
        err_name = type(exc).__name__
        err_text = str(exc)
        if user_record is not None:
            try:
                auth_client.delete_user(user_record.uid)
            except Exception:
                pass
        if "EmailAlreadyExists" in err_name or "EMAIL_EXISTS" in err_text or "already exists" in err_text.lower():
            flash("An account with this email already exists. Please log in instead.", "warning")
            return render_template("auth/register.html", form_data=form_data), 400
        flash(f"Registration failed: {err_text}", "danger")
        return render_template("auth/register.html", form_data=form_data), 400

    _set_session_user(
        uid=user_record.uid,
        email=profile_payload["email"],
        name=profile_payload["name"],
        role=profile_payload["role"],
    )

    if profile_payload["role"] == "youth":
        has_details = any(
            [
                profile_payload["education"],
                profile_payload["skills"],
                profile_payload["interests"],
                profile_payload["preferredLocation"],
            ]
        )
        if not has_details:
            flash("Account created! Complete your youth profile to unlock tailored opportunities.", "info")
            return redirect(url_for("youth.create_profile"))

        flash("Registration successful! Welcome to your Youth Dashboard.", "success")
        return redirect(url_for("youth.dashboard"))

    flash("Provider account created! Provider tools will appear once the Provider module is enabled.", "success")
    return redirect(_resolve_post_login_redirect(profile_payload["role"]))


@auth.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate user via Firebase Auth (ID token or REST sign-in) and load Firestore profile."""
    if session.get("user_id"):
        return redirect(_resolve_post_login_redirect(session.get("role", "youth")))

    firebase_web_config = current_app.config.get("FIREBASE_WEB_CONFIG")

    if request.method == "GET":
        return render_template(
            "auth/login.html",
            email="",
            firebase_web_config=firebase_web_config,
        )

    json_body: dict[str, Any] = request.get_json(silent=True) or {}
    id_token = (json_body.get("idToken") or request.form.get("idToken") or "").strip()
    email = (json_body.get("email") or request.form.get("email") or "").strip().lower()
    password = json_body.get("password") or request.form.get("password") or ""

    try:
        auth_client = get_auth()
        db = get_db()
    except FileNotFoundError as exc:
        return _login_error_response(str(exc), 500, email)
    except Exception as exc:
        return _login_error_response(f"Firebase initialization failed: {exc}", 500, email)

    if not id_token:
        if not email or not password:
            return _login_error_response("Email and password are required.", 400, email)

        api_key = (
            current_app.config.get("FIREBASE_API_KEY")
            or os.getenv("FIREBASE_API_KEY")
            or os.getenv("FIREBASE_WEB_API_KEY")
            or ""
        ).strip()
        if not api_key:
            return _login_error_response(
                "FIREBASE_API_KEY is not configured. Set it in your .env file to enable password login.",
                500,
                email,
            )

        try:
            id_token = _sign_in_with_firebase_rest(email, password, api_key)
        except ValueError as exc:
            return _login_error_response(str(exc), 401, email)
        except ConnectionError as exc:
            return _login_error_response(str(exc), 503, email)

    try:
        decoded_token = auth_client.verify_id_token(id_token)
    except Exception:
        return _login_error_response("Invalid or expired authentication token. Please sign in again.", 401, email)

    uid = decoded_token.get("uid") or decoded_token.get("sub")
    if not uid:
        return _login_error_response("Unable to verify user identity from token.", 401, email)
    try:
        auth_user = auth_client.get_user(uid)
    except firebase_auth.UserNotFoundError:
        return _login_error_response("This Firebase account no longer exists.", 401, email)
    except FirebaseError as exc:
        return _login_error_response(f"Unable to verify account access: {exc}", 503, email)
    if auth_user.disabled:
        return _login_error_response("This account has been disabled.", 403, email)

    token_email = str(decoded_token.get("email") or email).strip().lower()
    token_name = str(decoded_token.get("name") or "").strip()

    user_doc = db.collection("users").document(uid).get()
    if not user_doc.exists:
        _set_session_user(uid=uid, email=token_email, name=token_name, role="youth")
        target = url_for("youth.create_profile")
        if request.is_json:
            return jsonify({"status": "ok", "redirect": target})
        flash("Welcome! Please create your youth profile to continue.", "info")
        return redirect(target)

    profile = normalize_profile_doc(user_doc.to_dict())
    role = profile["role"] if profile["role"] in VALID_ROLES else "youth"
    user_name = profile["name"] or token_name or token_email
    user_email = profile["email"] or token_email

    _set_session_user(uid=uid, email=user_email, name=user_name, role=role)
    target = _resolve_post_login_redirect(role)

    if request.is_json:
        return jsonify({"status": "ok", "redirect": target})

    flash(f"Welcome back, {user_name}!", "success")
    return redirect(target)


@auth.route("/logout", methods=["GET", "POST"])
def logout():
    """Clear the current user session."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
