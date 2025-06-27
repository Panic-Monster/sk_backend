from flask import Blueprint, request, jsonify
from app.services.message_service import MessageService
from app.utils.exceptions import handle_error
import logging
import json
from app.utils.jsonUtil import toJson


bp = Blueprint('message', __name__, url_prefix='/v6/message')

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)

@bp.route('/', methods=['POST'])
# @handle_error
def create():
    data = request.get_json()
    logger.info('create = %s' % data)
    message = MessageService.create(data)
    res = toJson(message.__dict__)
    return jsonify(res)

@bp.route('/<int:id>', methods=['GET'])
# @handle_error
def select(id):
    logger.info('query = %s' % id)
    message = MessageService.select_by_id(id)
    res = toJson(message.__dict__)
    return jsonify(res)

@bp.route('/', methods=['GET'])
def select_by_page():
    # 获取分页参数（带默认值）
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    sort_by = request.args.get('sort_by')
    order = request.args.get('order')
    
    # 获取查询参数（可选）
    data = {k: v for k, v in request.args.items() if k not in ['page', 'per_page', 'sort_by', 'order']}

    # 调用服务层
    paginated_data = MessageService.select_by_page(
        page=page,
        per_page=per_page,
        sort_by=sort_by,
        order=order,
        data=data
    )
    
    return jsonify(paginated_data)