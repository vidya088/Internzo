from flask import Blueprint

youth = Blueprint("youth", __name__, url_prefix="/youth")

from app.youth import routes  # noqa: E402, F401
