"""
admin.py – Admin Verification & Tracking Module
Part of: Youth Skill Development and Internship Finder (1BCP308)

Handles:
  - Admin dashboard (listing counts by status)
  - Listing review: approve / reject / remove
  - Provider info display alongside listing review
"""

from datetime import datetime, timezone
from firebase_admin import auth as firebase_auth
from firebase_admin.exceptions import FirebaseError
from flask import Blueprint, render_template, redirect, url_for, flash, session, request
from app.firebase_config import get_auth, get_db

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
    counts['users'] = sum(1 for _ in db.collection('users').stream())
    counts['providers'] = sum(1 for _ in db.collection('providers').stream())
    counts['applications'] = sum(1 for _ in db.collection('applications').stream())

    return render_template(
        'admin/dashboard.html',
        counts=counts,
        pending_listings=pending_listings,
        role='admin'
    )


@admin.route('/providers')
def providers():
    """Review organization verification using the existing provider documents."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    status_filter = request.args.get('status', 'pending').strip().lower()
    valid_provider_statuses = ('pending', 'verified', 'rejected')
    if status_filter not in valid_provider_statuses:
        status_filter = 'pending'

    provider_docs = db.collection('providers').where(
        'verificationStatus', '==', status_filter
    ).stream()
    provider_rows = []
    for doc in provider_docs:
        data = dict(doc.to_dict() or {})
        data['id'] = doc.id
        provider_rows.append(data)

    return render_template(
        'admin/providers.html',
        providers=provider_rows,
        status_filter=status_filter,
    )


@admin.route('/providers/<provider_id>/verification', methods=['POST'])
def update_provider_verification(provider_id):
    """Set a provider's existing verificationStatus field."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    new_status = request.form.get('status', '').strip().lower()
    if new_status not in ('verified', 'rejected'):
        flash('Invalid provider verification action.', 'danger')
        return redirect(url_for('admin.providers'))

    provider_ref = get_db().collection('providers').document(provider_id)
    if not provider_ref.get().exists:
        flash('Provider not found.', 'danger')
        return redirect(url_for('admin.providers'))

    provider_ref.update({'verificationStatus': new_status})
    flash(f'Provider verification marked {new_status}.', 'success')
    return redirect(url_for('admin.providers', status='pending'))


@admin.route('/users')
def users():
    """Browse existing Firestore user profiles without changing account roles."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    query = request.args.get('q', '').strip().casefold()
    user_rows = []
    for doc in get_db().collection('users').stream():
        data = dict(doc.to_dict() or {})
        data['id'] = doc.id
        if query and not any(
            query in str(data.get(field) or '').casefold()
            for field in ('name', 'email', 'role', 'education')
        ):
            continue
        if data.get('role') == 'youth':
            try:
                auth_user = get_auth().get_user(doc.id)
            except firebase_auth.UserNotFoundError:
                data['account_status'] = 'auth-missing'
            except FirebaseError:
                data['account_status'] = 'unavailable'
                flash('Some Firebase account states could not be loaded.', 'warning')
            else:
                data['account_status'] = 'disabled' if auth_user.disabled else 'active'
        user_rows.append(data)
    user_rows.sort(key=lambda user: str(user.get('name') or user.get('email') or '').casefold())

    return render_template('admin/users.html', users=user_rows, query=request.args.get('q', ''))


@admin.route('/users/<user_id>/access', methods=['POST'])
def update_user_access(user_id):
    """Enable or disable a youth Firebase Auth account without changing profile data."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    action = request.form.get('action', '').strip().lower()
    if action not in ('enable', 'disable'):
        flash('Invalid user account action.', 'danger')
        return redirect(url_for('admin.users'))

    user_doc = get_db().collection('users').document(user_id).get()
    if not user_doc.exists or (user_doc.to_dict() or {}).get('role') != 'youth':
        flash('Youth account not found or cannot be managed here.', 'danger')
        return redirect(url_for('admin.users'))

    try:
        auth_client = get_auth()
        auth_user = auth_client.get_user(user_id)
        desired_disabled = action == 'disable'
        if auth_user.disabled != desired_disabled:
            auth_client.update_user(user_id, disabled=desired_disabled)
    except firebase_auth.UserNotFoundError:
        flash('The Firebase account for this profile was not found.', 'danger')
        return redirect(url_for('admin.users'))
    except FirebaseError as exc:
        flash(f'Unable to update Firebase account access: {exc}', 'danger')
        return redirect(url_for('admin.users'))

    flash(
        'Youth account disabled.' if desired_disabled else 'Youth account re-enabled.',
        'success',
    )
    return redirect(url_for('admin.users'))


@admin.route('/applications')
def applications():
    """Track submitted applications with their existing listing and user profiles."""
    if not require_admin():
        flash('Access denied. Admins only.', 'danger')
        return redirect(url_for('auth.login'))

    db = get_db()
    application_rows = []
    for doc in db.collection('applications').stream():
        application = dict(doc.to_dict() or {})
        listing_id = application.get('listingId')
        user_id = application.get('userId')
        listing_doc = db.collection('listings').document(listing_id).get() if listing_id else None
        user_doc = db.collection('users').document(user_id).get() if user_id else None
        listing = listing_doc.to_dict() if listing_doc and listing_doc.exists else {}
        user = user_doc.to_dict() if user_doc and user_doc.exists else {}
        applied_on = application.get('appliedOn')
        if hasattr(applied_on, 'to_datetime'):
            applied_on = applied_on.to_datetime()
        if isinstance(applied_on, datetime):
            applied_on_str = applied_on.strftime('%d %b %Y')
            sort_date = applied_on.timestamp()
        else:
            applied_on_str = str(applied_on) if applied_on else 'Date not recorded'
            sort_date = 0
        application_rows.append({
            'listing_title': listing.get('title') or 'Opportunity unavailable',
            'applicant_name': user.get('name') or 'Youth applicant',
            'applicant_email': user.get('email') or '',
            'status': str(application.get('status') or 'pending').lower(),
            'applied_on': applied_on_str,
            'sort_date': sort_date,
        })
    application_rows.sort(key=lambda row: row['sort_date'], reverse=True)
    for row in application_rows:
        row.pop('sort_date')

    return render_template(
        'admin/applications.html',
        applications=application_rows,
        application_count=len(application_rows),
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
