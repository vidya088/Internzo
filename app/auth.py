"""
auth.py – Session-based login/logout stub
Part of: Youth Skill Development and Internship Finder (1BCP308)

NOTE: Full Firebase Authentication (email/password via frontend JS SDK) is
handled by the Auth module (another team member). This file provides the
minimal session-aware login/logout routes needed so that the Admin &
Youth module routes can protect themselves via session['role'] and
session['user_id'] without depending on the Auth module being complete.

Integration requirement:
  After the Auth module verifies a Firebase ID token, it must set:
    session['user_id'] = <firebase_uid>
    session['role']    = 'youth' | 'provider' | 'admin'
  and call session.modified = True.
"""

from flask import Blueprint, render_template, redirect, url_for, flash, session, request
from app.firebase_config import get_db, get_auth

auth = Blueprint('auth', __name__, url_prefix='/auth')


@auth.route('/login', methods=['GET', 'POST'])
def login():
    """
    GET  – Show login page.
    POST – Verify Firebase ID token (sent by frontend JS), set session.
    """
    if request.method == 'POST':
        id_token = request.form.get('idToken', '').strip()
        if not id_token:
            flash('No token provided.', 'danger')
            return redirect(url_for('auth.login'))

        try:
            firebase_auth = get_auth()
            decoded = firebase_auth.verify_id_token(id_token)
            uid = decoded['uid']

            # Look up role from Firestore users collection
            db = get_db()
            user_doc = db.collection('users').document(uid).get()

            if not user_doc.exists:
                flash('User record not found. Please register first.', 'danger')
                return redirect(url_for('auth.login'))

            user_data = user_doc.to_dict()
            role = user_data.get('role', 'youth')

            session['user_id'] = uid
            session['role'] = role
            session['name'] = user_data.get('name', '')
            session.modified = True

            # Role-based redirect
            if role == 'admin':
                return redirect(url_for('admin.dashboard'))
            elif role == 'youth':
                return redirect(url_for('youth.saved_listings'))
            else:
                return redirect(url_for('auth.login'))

        except Exception as e:
            flash(f'Login failed: {str(e)}', 'danger')
            return redirect(url_for('auth.login'))

    return render_template('auth/login.html', role=None)


@auth.route('/logout')
def logout():
    """Clear session and redirect to login."""
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))
