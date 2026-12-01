import os
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from app.firebase_config import get_db, init_firebase


def create_app():
    load_dotenv()

    app = Flask(__name__)
    app.secret_key = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")

    init_firebase()

    @app.route("/")
    def index():
        role = request.args.get("role") or session.get("role")
        if role not in ("youth", "provider", "admin"):
            role = None
        return render_template("index.html", role=role)

    @app.route("/health")
    def health():
        db = get_db()
        collections = [c.id for c in db.collections()]
        return jsonify({
            "status": "ok",
            "firebase": "connected",
            "collections_count": len(collections),
        })

    # Register blueprints here as modules are built
    # e.g. from app.auth import auth as auth_blueprint
    #      app.register_blueprint(auth_blueprint)

    return app
