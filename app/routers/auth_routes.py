import logging
import uuid
from urllib.parse import urlencode, quote

import requests
from flask import request, redirect, Blueprint, jsonify, current_app

from owl_common.descriptor.serializer import JsonSerializer
from owl_common.utils import security_util as SecurityUtil
from owl_common.base.model import AjaxResponse
from owl_framework.service import LoginService, TokenService


logger = logging.getLogger(__name__)

bp = Blueprint('auth', __name__, url_prefix='')

# SSO_URL = f"http://10.212.209.110:17001/isc_sso"
# # SSO地址
# SSO_AUTHORIZE_URL= f"{SSO_URL}/oauth2.0/authorize"
# # 获取用户信息地址
# SSO_USERINFO_URL = f"{SSO_URL}/oauth2.0/profile"
# # 客户端ID
# # CLIENT_ID = "8a549542980c1893019840a63aec25d1"
# # 回调地址(这个地址是前端的路由地址）dummy(占位)
# # CALLBACK_URL = f"http://25.215.129.49:90/api/v1/auth/callback?dummy=1"
# # 注销地址
# LOGOUT_URL = f"{SSO_URL}/isc_sso/logout"
# # 注销回调地址
# LOGOUT_CALLBACK_URL = f"http://25.215.129.49:90/sso/login"


@bp.route("/sso/login")
def auth_redirect():
    """
     重定向到SSO登录页面
    """

    client_id = current_app.config.get('CLIENT_ID')
    callback_url = current_app.config.get("CALLBACK_URL")
    params = {
        "client_id":     client_id,
        "response_type": "token",
        "redirect_uri":  callback_url,
        "state":         uuid.uuid4().hex,
    }
    url = current_app.config.get('SSO_AUTHORIZE_URL') + "?" + urlencode(params)
    logger.info("Redirecting to SSO: %s", url)
    return redirect(url, code=302)

# OAuth2精简模式
@bp.route("/v7/sso/landing", methods=["POST"])
@JsonSerializer()
def auth_landing():
    """
        前端 POST access_token → 后端拉 SSO 用户信息 → 签 JWT → 返回 { jwt, redirect }
    """
    data = request.get_json()
    access_token = data.get("access_token")
    expires = data.get("expires")
    token_type = data.get("token_type")
    logger.info(f"access_token: {access_token}, expires: {expires}, token_type: {token_type}")
    if not access_token:
        return AjaxResponse.from_error({"error": "missing access_token"})
    # 获取用户信息
    url = None
    try:
        sso_userinfo_url = current_app.config.get('SSO_USERINFO_URL')
        url = f"{sso_userinfo_url}?access_token={access_token}"
        req = requests.get(url, timeout=30)
        req.raise_for_status()
        user_info = req.json()
        logger.info(f'原始用户信息：{req.text},用户信息：{user_info}')
    except Exception as ex:
        logger.error(f"获取用户信息失败，请求URL:{url} {ex}")
        return AjaxResponse.from_error(msg = "单点请求异常，用户信息获取失败")
    # 2) 生成token
    try:
        token = generate_token(user_info)
    except Exception as e:
        logger.error(f"注册/登录失败：{e}")
        return AjaxResponse.from_error(msg="注册/登录失败")
    return AjaxResponse.from_success(data= token)


@bp.route("/v7/sso/logout",methods=["POST"])
@JsonSerializer()
def sso_logout():

    user_id = SecurityUtil.get_username()
    other_id = SecurityUtil.get_other_id()
    logger.info(f"当前登录用户{user_id}，用户ID：{other_id}")
    # 1 先清除本地登录态
    from owl_framework.service import LoginService
    if not LoginService.logout():
        return jsonify({"success": False, "msg": "登出异常"}), 500
    # 2 重定向到 SSO logout
    logout_url = _build_sso_logout_url(other_id)
    logger.info(f"SSO logout URL:{logout_url}")
    # req = requests.get(logout_url)
    # logger.info(f"SSO logout 响应：{req.text}")
    return AjaxResponse.from_success(msg='登出成功',data=logout_url)

def _build_sso_logout_url(other_id):
    """
    构造形如：
       http://192.168.0.1:8080/isc_sso/logout
         ?iscUserId=<user_id>
         &redirect_uri=<FRONTEND_LOGOUT_PAGE>
    """
    # 如果 user_id 可能为 None 或空字符串，根据需求决定要不要报错或使用默认值
    if not other_id:
        logger.info("sso_logout: 未获取到 other_id，可能未登录")
    logout_url = current_app.config.get('LOGOUT_URL')
    logout_callback_url = current_app.config.get('LOGOUT_CALLBACK_URL')
    return (
        f"{logout_url}"
        f"?iscUserId={quote(str(other_id))}"
        f"&redirect_uri={quote(logout_callback_url, safe='')}"
    )

@bp.route("/v8/sso/landing", methods=["POST"])
@JsonSerializer()
def auth_landing_test():
    user_info = {
        'id': '5f6757d0732b44b581b479b4c931e537',
        'provinceId': 'gs',
        'username': '90007975',
        'logintime': '1597821470300',
        'name': '1111强',
        'state': 1,
        'baseOrgId': 'e7aa74931ade4c15b3c69a90703c6cee',
        'iscUserId': 'e74d1b5ab4de49f8a1db4d2f498147ae',
        'iscAdCode': '111',
        'scop': '0',
        'iscUserSourceId': '111',
        'ip': '10.213.238.28'
    }
    # 2) 生成token
    try:
        token = generate_token(user_info)
    except Exception as e:
        logger.error(f"注册/登录失败：{e}")
        return AjaxResponse.from_error(msg="单点登录失败",data=e)
    return AjaxResponse.from_success(msg="单点登录成功",data= token)


def generate_token(user_info: dict) -> str:
    """
    1) 从 SSO 返回的 user_info 中拿 username
    2) 查询或创建本地 User
    3) 签一个 JWT 返回
    """
    # 1. 取出 username（字段名要跟 SSO 返回的一致）
    username = user_info.get('username')
    other_id = user_info.get('id')
    if not username:
        raise ValueError("user_info 中缺少 username")
    # 2. 查询本地用户
    try:
        from owl_system.service import SysUserService
        sys_user = SysUserService.select_user_by_user_name(username)
    except Exception as ex:
        logger.info(f"获取用户信息失败：{ex}")
        raise Exception("获取用户信息失败，请检查用户信息是否正确")
    if not sys_user:
      raise Exception("用户不存在，请先注册")

    # 3. 加载用户信息 设置登录账号和第三方ID
    login_user = LoginService.load_user(sys_user)
    login_user.other_id = other_id
    # 4.创建token
    token = TokenService.create_token(login_user)
    return token
