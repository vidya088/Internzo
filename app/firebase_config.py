import json
import os

import firebase_admin
from firebase_admin import credentials, firestore, auth

_db = None
_auth = None


def get_firebase_web_config() -> dict[str, str] | None:
    """Build the public Firebase Web SDK config from environment variables."""
    api_key = os.getenv("FIREBASE_API_KEY", "").strip()
    auth_domain = os.getenv("FIREBASE_AUTH_DOMAIN", "").strip()
    project_id = os.getenv("FIREBASE_PROJECT_ID", "").strip()
    if not (api_key and auth_domain and project_id):
        return None

    config = {
        "apiKey": api_key,
        "authDomain": auth_domain,
        "projectId": project_id,
    }
    optional_fields = {
        "appId": "FIREBASE_APP_ID",
        "messagingSenderId": "FIREBASE_MESSAGING_SENDER_ID",
        "storageBucket": "FIREBASE_STORAGE_BUCKET",
    }
    for field, env_name in optional_fields.items():
        value = os.getenv(env_name, "").strip()
        if value:
            config[field] = value
    return config


def _get_firebase_credential():
    service_account_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    if service_account_json:
        try:
            service_account_info = json.loads(service_account_json)
        except json.JSONDecodeError as exc:
            raise ValueError(
                "FIREBASE_SERVICE_ACCOUNT_JSON must contain valid JSON."
            ) from exc
        if not isinstance(service_account_info, dict):
            raise ValueError(
                "FIREBASE_SERVICE_ACCOUNT_JSON must contain a JSON object."
            )
        return credentials.Certificate(service_account_info)

    key_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "serviceAccountKey.json",
    )
    if not os.path.isfile(key_path):
        raise FileNotFoundError(
            "serviceAccountKey.json not found and FIREBASE_SERVICE_ACCOUNT_JSON "
            "is unset. Configure FIREBASE_SERVICE_ACCOUNT_JSON on Render or provide "
            "serviceAccountKey.json locally; never commit service-account credentials."
        )
    return credentials.Certificate(key_path)


def init_firebase():
    """Initialize Firebase Admin SDK from a secret environment value or local key file."""
    global _db, _auth

    try:
        firebase_app = firebase_admin.get_app()
    except ValueError:
        firebase_app = firebase_admin.initialize_app(_get_firebase_credential())

    _db = firestore.client(app=firebase_app)
    _auth = auth


def get_db():
    """Return the Firestore client."""
    if _db is None:
        init_firebase()
    return _db

def get_auth():
    """Return the Firebase Auth client."""
    if _auth is None:
        init_firebase()
    return _auth
