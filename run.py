import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    is_production = os.getenv("APP_ENV", "development").strip().lower() == "production"
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=not is_production,
    )
