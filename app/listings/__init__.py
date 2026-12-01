"""Listings blueprint package for the Catalogue & Listing Module."""

from flask import Blueprint

listings = Blueprint("listings", __name__)

from app.listings import routes  # noqa: E402, F401
