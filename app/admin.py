"""
admin.py – Admin Verification & Tracking Module
Part of: Youth Skill Development and Internship Finder (1BCP308)

Handles:
  - Admin dashboard (listing counts by status)
  - Listing review: approve / reject / remove
  - Provider info display alongside listing review
"""

from datetime import datetime, timezone
from flask import Blueprint, render_template, redirect, url_for, flash, session, request
from app.firebase_config import get_db

admin = Blueprint('admin', __name__, url_prefix='/admin')

VALID_STATUSES = ('pending', 'approved', 'rejected', 'removed')


# ── Helpers ──────────────────────────────────────────────────────────────────

def require_admin():
    """Return True if the current session user is an admin, else False."""
    return session.get('role') == 'admin'


def _format_deadline(listing):
    """Attach a human-readable 'deadline_str' to a listing dict."""
    deadline = listing.get('deadline')
    if deadline is None:
        listing['deadline_str'] = 'N/A'
    elif hasattr(deadline, 'to_datetime'):
        listing['deadline_str'] = deadline.to_datetime().strftime('%d %b %Y')
    elif hasattr(deadline, 'timestamp'):
        listing['deadline_str'] = datetime.fromtimestamp(
            deadline.timestamp(), tz=timezone.utc
        ).strftime('%d %b %Y')
    elif isinstance(deadline, datetime):
        listing['deadline_str'] = deadline.strftime('%d %b %Y')
    else:
        listing['deadline_str'] = str(deadline)
    return listing


# ── Routes ───────────────────────────────────────────────────────────────────

@admin.route('/dashboard')
def dashboard():
    """Admin dashboard: summary counts for each listing status."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()

    # Count listings by status and collect pending listings in one pass for 'pending'
    counts = {}
    pending_listings = []
    for s in VALID_STATUSES:
        docs = db.collection('listings').where('status', '==', s).stream()
        if s == 'pending':
            for doc in docs:
                data = doc.to_dict()
                data['id'] = doc.id
                _format_deadline(data)
                pending_listings.append(data)
            counts[s] = len(pending_listings)
        else:
            counts[s] = sum(1 for _ in docs)

    return render_template(
        'admin/dashboard.html',
        counts=counts,
        pending_listings=pending_listings,
        role='admin'
    )


@admin.route('/listings')
def listing_review():
    """Full listing review page with filter by status."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    status_filter = request.args.get('status', 'pending')
    if status_filter not in VALID_STATUSES:
        status_filter = 'pending'

    docs = db.collection('listings').where('status', '==', status_filter).stream()
    listings = []
    for doc in docs:
        data = doc.to_dict()
        data['id'] = doc.id
        _format_deadline(data)

        # Attach provider info
        provider_id = data.get('providerId')
        if provider_id:
            provider_doc = db.collection('providers').document(provider_id).get()
            data['provider'] = provider_doc.to_dict() if provider_doc.exists else {}
        else:
            data['provider'] = {}

        listings.append(data)

    return render_template(
        'admin/listing_review.html',
        listings=listings,
        status_filter=status_filter,
        role='admin'
    )


@admin.route('/listings/<listing_id>')
def listing_detail(listing_id):
    """Display full listing details before taking action."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    doc = db.collection('listings').document(listing_id).get()

    if not doc.exists:
        flash('Listing not found.', 'danger')
        return redirect(url_for('admin.listing_review'))

    listing = doc.to_dict()
    listing['id'] = doc.id
    _format_deadline(listing)

    # Fetch provider details
    provider_id = listing.get('providerId')
    provider = {}
    if provider_id:
        provider_doc = db.collection('providers').document(provider_id).get()
        provider = provider_doc.to_dict() if provider_doc.exists else {}

    return render_template(
        'admin/listing_detail.html',
        listing=listing,
        provider=provider,
        role='admin'
    )


@admin.route('/listings/<listing_id>/approve', methods=['POST'])
def approve_listing(listing_id):
    """Approve a pending listing."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    doc_ref = db.collection('listings').document(listing_id)
    if not doc_ref.get().exists:
        flash('Listing not found.', 'danger')
        return redirect(url_for('admin.listing_review', status='pending'))

    doc_ref.update({'status': 'approved'})
    flash('Listing approved successfully.', 'success')
    return redirect(url_for('admin.listing_review', status='pending'))


@admin.route('/listings/<listing_id>/reject', methods=['POST'])
def reject_listing(listing_id):
    """Reject a pending listing."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    doc_ref = db.collection('listings').document(listing_id)
    if not doc_ref.get().exists:
        flash('Listing not found.', 'danger')
        return redirect(url_for('admin.listing_review', status='pending'))

    doc_ref.update({'status': 'rejected'})
    flash('Listing rejected.', 'warning')
    return redirect(url_for('admin.listing_review', status='pending'))


@admin.route('/listings/<listing_id>/remove', methods=['POST'])
def remove_listing(listing_id):
    """Mark a listing as removed (expired or suspicious)."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    doc_ref = db.collection('listings').document(listing_id)
    if not doc_ref.get().exists:
        flash('Listing not found.', 'danger')
        return redirect(url_for('admin.listing_review', status='approved'))

    doc_ref.update({'status': 'removed'})
    flash('Listing marked as removed.', 'info')
    return redirect(url_for('admin.listing_review', status='approved'))
