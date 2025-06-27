from flask import Blueprint, request, jsonify
from app.services.user_service import UserService
from app.utils.exceptions import handle_error
import logging

bp = Blueprint('user', __name__, url_prefix='/api/user')

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)

@bp.route('/', methods=['POST'])
@handle_error
def create_user():
    data = request.get_json()
    logger.info('create_user = %s' % data)
    user = UserService.create_user(data)
    return jsonify({
        'id': user.id,
        'username': user.username
    }), 201

@bp.route('/<int:user_id>', methods=['GET'])
# @handle_error
def get_user(user_id):
    logger.info('get_user = %s' % user_id)
    user = UserService.get_user_by_id(user_id)
    return jsonify({
        'id': user.id,
        'username': user.username,
        'email': user.email
    })
