from flask import Flask

def create_app():
    app = Flask(__name__)

    # Register blueprints here as modules are built
    from app.listings import listings as listings_blueprint
    app.register_blueprint(listings_blueprint)

    return app
