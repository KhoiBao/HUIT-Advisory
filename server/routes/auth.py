from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash

from database import AdminUser, SessionLocal


auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['POST'])
def login():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get('email', '')).strip().lower()
    password = str(payload.get('password', ''))

    db = SessionLocal()
    try:
        user = db.query(AdminUser).filter_by(email=email, is_active=True).first()
        if user is None or not check_password_hash(user.password_hash, password):
            return jsonify({'success': False, 'error': 'Email hoặc mật khẩu không đúng.'}), 401

        session['admin_user_id'] = user.id
        session['admin_email'] = user.email
        session['admin_role'] = user.role
        return jsonify({
            'success': True,
            'user': {'id': user.id, 'email': user.email, 'role': user.role},
        })
    finally:
        db.close()


@auth_bp.route('/me', methods=['GET'])
def me():
    user_id = session.get('admin_user_id')
    if not user_id:
        return jsonify({'authenticated': False}), 401

    db = SessionLocal()
    try:
        user = db.query(AdminUser).filter_by(id=user_id, is_active=True).first()
        if user is None or user.role != 'admin':
            session.clear()
            return jsonify({'authenticated': False}), 403
        return jsonify({
            'authenticated': True,
            'user': {'id': user.id, 'email': user.email, 'role': user.role},
        })
    finally:
        db.close()


@auth_bp.route('/logout', methods=['POST'])
def logout():
    session.pop('admin_user_id', None)
    session.pop('admin_email', None)
    session.pop('admin_role', None)
    return jsonify({'success': True})
