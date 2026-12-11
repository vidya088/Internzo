import os
from flask import Flask, jsonify, session
from app.firebase_config import get_db, init_firebase

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _build_firebase_web_config():
    api_key = os.getenv("FIREBASE_API_KEY", "").strip()
    auth_domain = os.getenv("FIREBASE_AUTH_DOMAIN", "").strip()
    project_id = os.getenv("FIREBASE_PROJECT_ID", "").strip()
    app_id = os.getenv("FIREBASE_APP_ID", "").strip()
    if api_key and auth_domain and project_id:
        cfg = {
            "apiKey": api_key,
            "authDomain": auth_domain,
            "projectId": project_id,
        }
        if app_id:
            cfg["appId"] = app_id
        return cfg
    return None


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = (
        os.getenv("FLASK_SECRET_KEY")
        or os.getenv("SECRET_KEY")
        or "dev-internzo-secret-key-change-in-production"
    )
    app.config["FIREBASE_API_KEY"] = os.getenv("FIREBASE_API_KEY", "").strip()
    app.config["FIREBASE_WEB_CONFIG"] = _build_firebase_web_config()

    init_firebase()

    @app.context_processor
    def inject_user_context():
        """Expose session role and user details to shared templates such as base.html."""
        return {
            "role": session.get("role"),
            "current_user_id": session.get("user_id"),
            "current_user_name": session.get("name"),
            "current_email": session.get("email"),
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
