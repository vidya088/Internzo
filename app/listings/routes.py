"""Routes for the Catalogue & Listing Module."""

from flask import jsonify, redirect, render_template, request, session, url_for

from app.listings import listings
from app.listings.services import (
    extract_filter_options,
    filter_listings,
    format_type_label,
    get_approved_listing_by_id,
    get_approved_listings,
    normalize_type_key,
)


def _read_filters_from_request():
    """Extract search and filter query parameters from the current request."""
    raw_type = request.args.get("type", "").strip()
    return {
        "q": request.args.get("q", "").strip(),
        "location": request.args.get("location", "").strip(),
        "type": normalize_type_key(raw_type) if raw_type else "",
        "skills": request.args.get("skills", "").strip(),
        "eligibility": request.args.get("eligibility", "").strip(),
        "duration": request.args.get("duration", "").strip(),
    }


def _active_params(filters, **overrides):
    """Build clean query parameter dicts omitting empty values."""
    merged = {**filters, **overrides}
    return {k: v for k, v in merged.items() if v}


@listings.route("/")
def index():
    """Entry route redirecting to the opportunity catalogue."""
    return redirect(url_for("listings.catalogue"))


@listings.route("/listings")
def catalogue():
    """Render the opportunity catalogue with search and multi-criteria filtering."""
    filters = _read_filters_from_request()
    all_approved, error = get_approved_listings()
    filter_options = extract_filter_options(all_approved)

    filtered_listings = filter_listings(
        all_approved,
        query=filters["q"],
        location=filters["location"],
        opp_type=filters["type"],
        skill=filters["skills"],
        eligibility=filters["eligibility"],
        duration=filters["duration"],
    )

    has_active_filters = any(filters.values())
    active_filter_items = []
    chip_labels = {
        "q": "Search",
        "type": "Type",
        "location": "Location",
        "skills": "Skills",
        "eligibility": "Eligibility",
        "duration": "Duration",
    }
    for key in ("q", "type", "location", "skills", "eligibility", "duration"):
        val = filters[key]
        if val:
            display_val = format_type_label(val) if key == "type" else val
            remove_params = _active_params(filters, **{key: ""})
            active_filter_items.append({
                "label": chip_labels[key],
                "value": display_val,
                "remove_url": url_for("listings.catalogue", **remove_params),
            })

    type_pills = [
        {
            "key": "",
            "label": "All Types",
            "active": not filters["type"],
            "url": url_for("listings.catalogue", **_active_params(filters, type="")),
        }
    ]
    for type_key, type_label in filter_options["types"]:
        type_pills.append({
            "key": type_key,
            "label": type_label,
            "active": filters["type"] == type_key,
            "url": url_for("listings.catalogue", **_active_params(filters, type=type_key)),
        })

    return render_template(
        "listings/catalogue.html",
        listings=filtered_listings,
        total_count=len(all_approved),
        filtered_count=len(filtered_listings),
        filters=filters,
        filter_options=filter_options,
        type_pills=type_pills,
        active_filter_items=active_filter_items,
        has_active_filters=has_active_filters,
        error=error,
        role=session.get("role"),
    )


@listings.route("/listings/<listing_id>")
def detail(listing_id):
    """Render the full details page for a single approved opportunity."""
    listing, provider, error = get_approved_listing_by_id(listing_id)

    if error:
        return (
            render_template(
                "listings/detail.html",
                listing=None,
                provider=None,
                error=error,
                role=session.get("role"),
            ),
            503,
        )

    if listing is None:
        return (
            render_template(
                "listings/detail.html",
                listing=None,
                provider=None,
                error=None,
                role=session.get("role"),
            ),
            404,
        )

    return render_template(
        "listings/detail.html",
        listing=listing,
        provider=provider,
        error=None,
        role=session.get("role"),
    )


@listings.route("/api/listings")
def api_listings():
    """Return approved and filtered listings as JSON for dynamic client-side queries."""
    filters = _read_filters_from_request()
    all_approved, error = get_approved_listings()

    if error:
        return jsonify({"error": error, "listings": []}), 503

    filtered_listings = filter_listings(
        all_approved,
        query=filters["q"],
        location=filters["location"],
        opp_type=filters["type"],
        skill=filters["skills"],
        eligibility=filters["eligibility"],
        duration=filters["duration"],
    )

    payload = [
        {
            "id": item["id"],
            "providerId": item["providerId"],
            "title": item["title"],
            "description": item["description"],
            "type": item["type"],
            "type_label": item["type_label"],
            "skills": item["skills"],
            "eligibility": item["eligibility"],
            "duration": item["duration"],
            "deadline": item["deadline_iso"],
            "deadline_display": item["deadline_display"],
            "is_expired": item["is_expired"],
            "location": item["location"],
            "status": item["status"],
        }
        for item in filtered_listings
    ]

    return jsonify({"count": len(payload), "listings": payload})
