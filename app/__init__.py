import os
from flask import Flask, jsonify, session
from app.firebase_config import get_db, get_firebase_web_config, init_firebase

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def create_app():
    app = Flask(__name__)
    is_production = os.getenv("APP_ENV", "development").strip().lower() == "production"
    secret_key = os.getenv("FLASK_SECRET_KEY", "").strip()
    if is_production and not secret_key:
        raise RuntimeError("FLASK_SECRET_KEY must be configured in production.")

    app.config["SECRET_KEY"] = (
        secret_key
        or os.getenv("SECRET_KEY", "").strip()
        or "dev-internzo-secret-key-change-in-production"
    )
    app.config["SESSION_COOKIE_SECURE"] = is_production
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["FIREBASE_API_KEY"] = os.getenv("FIREBASE_API_KEY", "").strip()
    app.config["FIREBASE_WEB_CONFIG"] = get_firebase_web_config()
    if is_production and not app.config["FIREBASE_WEB_CONFIG"]:
        raise RuntimeError(
            "FIREBASE_API_KEY, FIREBASE_AUTH_DOMAIN, and FIREBASE_PROJECT_ID "
            "must be configured in production."
        )

    init_firebase()

    @app.context_processor
    def inject_user_context():
        """Expose session role and user details to shared templates such as base.html."""
        return {
            "role": session.get("role"),
            "current_user_id": session.get("user_id"),
            "current_user_name": session.get("name"),
            "current_email": session.get("email"),
            "firebase_web_config": app.config["FIREBASE_WEB_CONFIG"],
        }

    @app.route("/health")
    def health():
        db = get_db()
        collections = [c.id for c in db.collections()]
        return jsonify({
            "status": "ok",
            "firebase": "connected",
            "collections_count": len(collections),
        })

    # Register each application module once.
    from app.auth import auth as auth_blueprint
    from app.provider import provider as provider_blueprint
    from app.youth import youth as youth_blueprint
    from app.listings import listings as listings_blueprint
    from app.admin import admin as admin_blueprint
    from app.skills import skills as skills_blueprint

    app.register_blueprint(auth_blueprint)
    app.register_blueprint(provider_blueprint)
    app.register_blueprint(youth_blueprint)
    app.register_blueprint(listings_blueprint)
    app.register_blueprint(admin_blueprint)
    app.register_blueprint(skills_blueprint)

    return app
