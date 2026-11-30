"""
youth.py – Saved Opportunities, Application Tracking & Deadline Reminders
Part of: Youth Skill Development and Internship Finder (1BCP308)

Handles:
  - Save / unsave approved listings
  - View saved opportunities (no duplicates)
  - Apply for approved listings (no duplicate applications)
  - View applied listings with status
  - Deadline reminders (highlighted listings, no extra collection)
"""

from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template, redirect, url_for, flash, session
from app.firebase_config import get_db

youth = Blueprint('youth', __name__, url_prefix='/youth')


# ── Helpers ───────────────────────────────────────────────────────────────────

def require_youth():
    """Return True if the current session user is an authenticated youth user."""
    return session.get('role') == 'youth' and bool(session.get('user_id'))


def get_user_id():
    """Return the current user's UID from session."""
    return session.get('user_id')


def _deadline_flag(listing):
    """
    Attach 'deadline_soon' (bool), 'deadline_str' (str), and 'deadline_dt' (datetime|None)
    to a listing dict (in-memory only, not written to Firestore).
    Deadline is 'soon' if it falls within the next 7 days.
    Works whether deadline is a Firestore Timestamp, datetime, or ISO date string.
    """
    deadline = listing.get('deadline')
    listing['deadline_soon'] = False
    listing['deadline_str'] = 'N/A'
    listing['deadline_dt'] = None

    if deadline is None:
        return listing

    # Firestore Timestamp → datetime
    if hasattr(deadline, 'to_datetime'):
        deadline_dt = deadline.to_datetime()
        if deadline_dt.tzinfo is None:
            deadline_dt = deadline_dt.replace(tzinfo=timezone.utc)
    elif hasattr(deadline, 'timestamp'):
        # google.cloud.firestore_v1.base_document.Timestamp
        deadline_dt = datetime.fromtimestamp(deadline.timestamp(), tz=timezone.utc)
    elif isinstance(deadline, datetime):
        deadline_dt = deadline if deadline.tzinfo else deadline.replace(tzinfo=timezone.utc)
    else:
        # Plain string – best-effort parse
        raw = str(deadline).strip()
        try:
            deadline_dt = datetime.fromisoformat(raw)
            if deadline_dt.tzinfo is None:
                deadline_dt = deadline_dt.replace(tzinfo=timezone.utc)
            # Treat date-only strings (YYYY-MM-DD) as end of day
            if len(raw) == 10:
                deadline_dt = deadline_dt.replace(hour=23, minute=59, second=59)
        except ValueError:
            listing['deadline_str'] = raw
            return listing

    listing['deadline_dt'] = deadline_dt
    listing['deadline_str'] = deadline_dt.strftime('%d %b %Y')
    now = datetime.now(tz=timezone.utc)
    listing['deadline_soon'] = now <= deadline_dt <= now + timedelta(days=7)
    return listing


# ── Saved Opportunities ───────────────────────────────────────────────────────

@youth.route('/saved')
def saved_listings():
    """Display all saved opportunities for the logged-in youth user."""
    if not require_youth():
        flash('Please log in as a youth user.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    user_id = get_user_id()

    # Fetch saved records for this user
    saved_docs = db.collection('saved').where('userId', '==', user_id).stream()

    listings = []
    for saved_doc in saved_docs:
        saved_data = saved_doc.to_dict()
        listing_id = saved_data.get('listingId')
        if not listing_id:
            continue

        listing_doc = db.collection('listings').document(listing_id).get()
        if listing_doc.exists:
            listing = listing_doc.to_dict()
            listing['id'] = listing_doc.id
            listing['saved_doc_id'] = saved_doc.id
            listing = _deadline_flag(listing)
            listings.append(listing)

    return render_template(
        'youth/saved.html',
        listings=listings,
        role='youth'
    )


@youth.route('/save/<listing_id>', methods=['POST'])
def save_listing(listing_id):
    """Save an approved listing. Prevents duplicate saves."""
    if not require_youth():
        flash('Please log in as a youth user.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    user_id = get_user_id()

    # Check for existing save (prevent duplicates)
    existing = (
        db.collection('saved')
        .where('userId', '==', user_id)
        .where('listingId', '==', listing_id)
        .stream()
    )
    if any(True for _ in existing):
        flash('You have already saved this opportunity.', 'info')
        return redirect(url_for('youth.saved_listings'))

    # Confirm listing exists and is approved
    listing_doc = db.collection('listings').document(listing_id).get()
    if not listing_doc.exists or listing_doc.to_dict().get('status') != 'approved':
        flash('This listing is not available to save.', 'danger')
        return redirect(url_for('youth.saved_listings'))

    db.collection('saved').add({
        'userId': user_id,
        'listingId': listing_id
    })
    flash('Opportunity saved successfully.', 'success')
    return redirect(url_for('youth.saved_listings'))


@youth.route('/unsave/<saved_doc_id>', methods=['POST'])
def unsave_listing(saved_doc_id):
    """Remove a saved opportunity."""
    if not require_youth():
        flash('Please log in as a youth user.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    user_id = get_user_id()

    # Confirm this saved record belongs to the current user
    saved_doc = db.collection('saved').document(saved_doc_id).get()
    if not saved_doc.exists or saved_doc.to_dict().get('userId') != user_id:
        flash('Action not allowed.', 'danger')
        return redirect(url_for('youth.saved_listings'))

    db.collection('saved').document(saved_doc_id).delete()
    flash('Opportunity removed from saved.', 'info')
    return redirect(url_for('youth.saved_listings'))


# ── Application Tracking ──────────────────────────────────────────────────────

@youth.route('/apply/<listing_id>', methods=['POST'])
def apply(listing_id):
    """Apply for an approved listing. Prevents duplicate applications."""
    if not require_youth():
        flash('Please log in as a youth user.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    user_id = get_user_id()

    # Confirm listing is approved
    listing_doc = db.collection('listings').document(listing_id).get()
    if not listing_doc.exists or listing_doc.to_dict().get('status') != 'approved':
        flash('This listing is not available for applications.', 'danger')
        return redirect(url_for('youth.applications'))

    # Prevent duplicate applications
    existing = (
        db.collection('applications')
        .where('userId', '==', user_id)
        .where('listingId', '==', listing_id)
        .stream()
    )
    if any(True for _ in existing):
        flash('You have already applied for this opportunity.', 'info')
        return redirect(url_for('youth.applications'))

    db.collection('applications').add({
        'userId': user_id,
        'listingId': listing_id,
        'appliedOn': datetime.now(tz=timezone.utc),
        'status': 'pending'
    })
    flash('Application submitted successfully.', 'success')
    return redirect(url_for('youth.applications'))


@youth.route('/applications')
def applications():
    """Display all applications for the logged-in youth user with status tracking."""
    if not require_youth():
        flash('Please log in as a youth user.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    user_id = get_user_id()

    app_docs = db.collection('applications').where('userId', '==', user_id).stream()

    applications_list = []
    for app_doc in app_docs:
        app_data = app_doc.to_dict()
        app_data['app_id'] = app_doc.id

        listing_id = app_data.get('listingId')
        listing = {}
        if listing_id:
            listing_doc = db.collection('listings').document(listing_id).get()
            if listing_doc.exists:
                listing = listing_doc.to_dict()
                listing['id'] = listing_doc.id
                listing = _deadline_flag(listing)

        # Format appliedOn date
        applied_on = app_data.get('appliedOn')
        if applied_on and hasattr(applied_on, 'timestamp'):
            app_data['appliedOn_str'] = datetime.fromtimestamp(
                applied_on.timestamp(), tz=timezone.utc
            ).strftime('%d %b %Y')
        elif isinstance(applied_on, datetime):
            app_data['appliedOn_str'] = applied_on.strftime('%d %b %Y')
        else:
            app_data['appliedOn_str'] = str(applied_on) if applied_on else 'N/A'

        applications_list.append({'application': app_data, 'listing': listing})

    return render_template(
        'youth/applications.html',
        applications=applications_list,
        role='youth'
    )


# ── Deadline Reminders ────────────────────────────────────────────────────────

@youth.route('/deadlines')
def deadlines():
    """
    Show approved listings with approaching deadlines (within 7 days).
    No extra Firestore collection – computed at render time.
    """
    if not require_youth():
        flash('Please log in as a youth user.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()

    all_approved = db.collection('listings').where('status', '==', 'approved').stream()

    upcoming = []
    for doc in all_approved:
        listing = doc.to_dict()
        listing['id'] = doc.id
        listing = _deadline_flag(listing)
        if listing['deadline_soon']:
            upcoming.append(listing)

    # Sort chronologically by parsed deadline ascending
    upcoming.sort(key=lambda x: x.get('deadline_dt') or datetime.max.replace(tzinfo=timezone.utc))

    return render_template(
        'youth/deadlines.html',
        upcoming=upcoming,
        role='youth'
    )
