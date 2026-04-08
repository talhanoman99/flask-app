from flask import request, jsonify, Blueprint
from flask_jwt_extended import jwt_required, create_access_token, create_refresh_token, get_jwt_identity
from app import db
from app.models import  DataUser, Client
from datetime import datetime, timezone

auth = Blueprint('auth', __name__)

# Authentication Routes

@auth.route('/register', methods=['POST'])
def register():
    try:
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
        client_id=data.get('client_id')
        
        if not username or not password:
            return jsonify({'error': 'Username and password are required'}), 400
        
        if DataUser.query.filter_by(username=username, client_id=client_id).first():
            return jsonify({'error': 'Username already exists'}), 400
        
        user = DataUser(username=username, client_id=client_id, role='user', is_active=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        return jsonify({'message': 'User registered successfully'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@auth.route('/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
        client_id=data.get('client_id')
        
        if not username or not password:
            return jsonify({'error': 'Username and password are required'}), 400
        
        user = DataUser.query.filter_by(username=username, client_id=client_id).first()
        
        if user and user.check_password(password) and user.is_active:
            # Create both access and refresh tokens
            claims={'role':user.role, 'username':user.username}
            access_token = create_access_token(identity=str(user.id), fresh=True, additional_claims=claims)
            refresh_token = create_refresh_token(identity=str(user.id), additional_claims=claims)

            print(f"Created tokens for user {user.id}")

            return jsonify({
                'access_token': access_token,
                'refresh_token': refresh_token,
                'user_id': user.id
            }), 200
        
        return jsonify({'error': 'Invalid credentials'}), 401
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@auth.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    """
    Refresh access token using refresh token
    Returns a new access token
    """
    try:
        current_user = get_jwt_identity()
        print('::::refresh:::::',current_user)
        user = DataUser.query.filter_by(id=current_user).first()
        # client= Client.query.get(user.client_id)
        # sub = client.subscription
        # is_active = sub.is_active and sub.end_date > datetime.utcnow()
        # if not (user.is_active or is_active):
        #     return jsonify({'error': str(e)}), 500
        claims={'role':user.role, 'username':user.username}
        new_access_token = create_access_token(identity=current_user, fresh=False, additional_claims=claims)

        return jsonify({
            'access_token': new_access_token
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


