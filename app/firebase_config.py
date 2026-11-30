import os
import firebase_admin
from firebase_admin import credentials, firestore, auth

_db = None
_auth = None

def init_firebase():
    """Initialize Firebase Admin SDK using serviceAccountKey.json."""
    global _db, _auth

    if firebase_admin._apps:
        return  # Already initialized

    key_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "serviceAccountKey.json")

    if not os.path.exists(key_path):
        raise FileNotFoundError(
            "serviceAccountKey.json not found. "
            "Place it in the project root and ensure it is listed in .gitignore."
        )

    cred = credentials.Certificate(key_path)
    firebase_admin.initialize_app(cred)

    _db = firestore.client()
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
