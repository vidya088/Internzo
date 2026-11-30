from flask import Flask

def create_app():
    app = Flask(__name__)

    # Register blueprints here as modules are built
    # e.g. from app.auth import auth as auth_blueprint
    #      app.register_blueprint(auth_blueprint)

    return app
