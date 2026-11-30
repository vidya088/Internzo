"""
app/__init__.py – Flask application factory
Youth Skill Development and Internship Finder (1BCP308)
"""

import os
from flask import Flask
from app.firebase_config import init_firebase


def create_app():
    app = Flask(__name__)

    # Secret key for session management (use env var in production)
    app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

    # Initialize Firebase on startup
    init_firebase()

    # ── Register Blueprints ──────────────────────────────────────────────
    from app.auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint)

    from app.admin import admin as admin_blueprint
    app.register_blueprint(admin_blueprint)

    from app.youth import youth as youth_blueprint
    app.register_blueprint(youth_blueprint)

    # Default route → login
    from flask import redirect, url_for

    @app.route('/')
    def index():
        return redirect(url_for('auth.login'))

    return app
