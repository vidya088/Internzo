import os

from dotenv import load_dotenv
from flask import Flask, render_template, session


def create_app():
    load_dotenv()

    app = Flask(__name__)
    app.config["SECRET_KEY"] = (
        os.environ.get("SECRET_KEY")
        or os.environ.get("FLASK_SECRET_KEY")
        or "dev-internzo-secret-key"
    )

    @app.context_processor
    def inject_user_context():
        """Expose session role and email to shared templates such as base.html."""
        return {
            "role": session.get("role"),
            "current_email": session.get("email"),
        }

    @app.route("/")
    def home():
        """Landing page linking to the active modules."""
        return render_template("home.html")

    # Register blueprints here as modules are built
    from app.provider import provider as provider_blueprint

    app.register_blueprint(provider_blueprint)

    return app
