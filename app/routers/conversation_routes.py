import logging
from flask import request, Blueprint, jsonify
from app.models.conversation_out import ConversationOut
from app.services.conversation_service import ConversationService
from owl_common.base.model import AjaxResponse, PaginationResponse
from owl_common.descriptor.serializer import JsonSerializer
from owl_common.utils import security_util
from owl_common.utils.base import UtilException

bp = Blueprint('conversation', __name__, url_prefix='/v6/conversation')

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)
@bp.route('/list', methods=['GET'])
@JsonSerializer()
def list_conv():
    # 1、分页参数
    page = request.args.get('page', default=1, type=int)
    per_page = request.args.get('per_page', default=500, type=int)
    # 1.1 项目ID
    project_id = request.args.get('projectId')
    # 2. Agent 参数、用于区分智能体
    agent_id = (request.headers.get('X-Agent-Id')
                or request.args.get('agentId'))
    agent_version = (request.headers.get('X-Agent-Version')
                     or request.args.get('agentVersion'))
    if not project_id or not agent_id or not agent_version:
        return AjaxResponse.from_error(msg="缺少参数ProjectId、AgentId、AgentVersion")
    # 3. 匿名/登录 用户标识
    client_id = (request.headers.get('X-Client-Id')
               or request.args.get('clientId'))
    if not client_id:
        return AjaxResponse.from_error(msg="缺少请求头 X-Client-Id 或参数 clientId")
    # 获取用户信息、允许未登录用户对话，如果用户未登录就是appKey，如果登录了直接用userId获取
    current_user_id = None
    try:
        current_user_id = security_util.get_username()
    except UtilException as ex:
        logger.info(f"[Conversation] 未登录用户，允许匿名访问{ex}")

    # 获取分页数据，进行转化
    pagination = ConversationService.list(project_id,client_id,agent_id,agent_version, current_user_id, page, per_page)
    rows = [
        ConversationOut.model_validate(obj, from_attributes=True)
        for obj in pagination.items
    ]
    # 返回分页对象
    return PaginationResponse(
        rows = rows,
        total=pagination.total,
        page=page,
        per_page=per_page,
        has_next=pagination.has_next,
        has_prev=pagination.has_prev,
    )

@bp.route('/rename', methods=['POST'])
@JsonSerializer()
def rename_conv():
    """
    修改会话标题
    Returns:
    """
    new_title = request.json.get('title')
    session_id = request.json.get("sessionId")
    if not new_title:
        return AjaxResponse.from_error(msg="title不能为空")
    if not session_id:
        return AjaxResponse.from_error(msg="sessionId不能为空")
    client_id = request.headers.get('X-Client-Id') or request.args.get('clientId')
    current_user_id = None
    try:
        current_user_id = security_util.get_username()
    except UtilException:
        pass  # 允许未登录用户
    ConversationService.rename(session_id, new_title, client_id, current_user_id)
    return AjaxResponse.from_success(msg="标题修改成功")

@bp.route('/<session_id>', methods=['DELETE'])
@JsonSerializer()
def delete_conv(session_id):
    """
    删除会话
    Args:
        session_id: 会话ID
    Returns:
    """
    # 1. 必须带 client_id
    client_id = request.headers.get('X-Client-Id') or request.args.get('clientId')
    if not client_id:
        return AjaxResponse.from_error(msg="缺少请求头 X-Client-Id 或参数 clientId")
    # 2. 获取当前登录用户（允许未登录）
    try:
        user_id = security_util.get_username()
    except UtilException as ex:
        user_id = None
        logger.info(f"[删除会话记录] 未登录用户，允许匿名访问{ex}")
    # 3. 调用 Service 删除
    ConversationService.delete(session_id, client_id, user_id)
    # 4. 返回成功
    return AjaxResponse.from_success(msg="会话已删除")