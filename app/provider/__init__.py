"""Provider Registration & Opportunity Posting blueprint package."""

from flask import Blueprint

provider = Blueprint("provider", __name__, url_prefix="/provider")

from app.provider import routes  # noqa: E402, F401
