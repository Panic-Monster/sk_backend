import concurrent.futures
import json
import logging
import os
import re
import threading
import time
import traceback
import uuid
import datetime
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from flask import Blueprint, request, jsonify, session
from flask import current_app

from app.extensions.compat_pool import get_pool
from app.services.home_service import render_prompt_from_cfg
from app.services.message_service import MessageService
from app.utils.banlanceUtil import balance_proxy_request
from app.utils.exceptions import handle_error
from app.utils.html2docx import html_to_word
from app.utils.model_io_pool import PerRequestLimiter, get_gate, MODEL_THREADS, MODEL_QUEUE_MULT
from app.utils.parseWordUtil import parse_word_file
from app.utils.redisManager import RedisManager
from app.utils.request_with_retry_util import request_with_retry, MAX_WORKERS, ModelRequestError
from app.utils.sankuaUtil import yitu_worker, TIQU_MIN_PROCESS, TIQU_MAX_PROCESS
from app.utils.tplUtil import content2tpl_data, tpl_tuili_v8, tpl_tiqu_v8, build_preview_data, TUILI_MIN_PROGRESS
from app.utils.uploadUtil import upload_json2xlsx, upload_markdown
from app.utils.verify import check_document_format_with_page
from app.utils.workflow_scripts import extract_intention_data, get_request_data_v8, \
    read_param_kv_xlsx, save_file_to_static
from owl_common.base.model import AjaxResponse
from owl_common.descriptor.serializer import JsonSerializer
from owl_common.owl.config import CONFIG_CACHE

executor = concurrent.futures.ThreadPoolExecutor()

bp = Blueprint('home', __name__, url_prefix='/')

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)

@bp.route('/', methods=['GET'])
@handle_error
def home():
    # logger.info('home')
    return 'hello flask'


@bp.route('/v7/html_word', methods=['POST'])
def app_download():
    req_json = request.get_json()
    if 'html_data' not in req_json:
        raise Exception("html_data 不能为空")
    html_data = req_json.get('html_data')
    if not isinstance(html_data, str):
        raise Exception("html_data 必须是字符串")

    intention_data = extract_intention_data(req_json.get('intention_data', ''))
    scheme_type = intention_data.get('方案类型')
    if not scheme_type:
        # raise Exception('方案类型不能为空')
        return '方案类型不能为空'

    docx_name = '%s施工方案_%s.docx' % (scheme_type, str(uuid.uuid4()))
    docx_path = Path(f'app/static/{docx_name}').resolve()
    os.makedirs(os.path.dirname(docx_path), exist_ok=True)

    images_dir = Path(f'app/static/images/{scheme_type}').resolve()
    img_dict = {
        "static":images_dir,
        "draw": current_app.config.get('DRAW_IMAGE_SERVICE'),
        "img": ""
    }

    # 获取session_id
    session_id = None
    try:
        # 从cookie中获取用户ID
        user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
        if user_id:
            # 从Redis中获取session_id
            session_id = RedisManager.get(f"user:{user_id}:lmp_cloud_ias_session_id")
    except Exception as e:
        print(f"从Redis获取session_id失败: {e}")

    html_to_word(docx_path, html_data, img_dict, docx_name, session_id)
    return f'/static/{docx_name}'

@bp.route('/v7/yitu', methods=['POST'])
def v7_yitu():
    req_json = request.get_json()
    if not isinstance(req_json, dict):
        return json.dumps({ "result": "[v7_yitu] 请求参数不能为空" }, ensure_ascii=False, indent=4)
    query = req_json.get('query')
    if not query:
        return json.dumps({ "result": "[v7_yitu] query 请求参数不能为空" }, ensure_ascii=False, indent=4)
    if not isinstance(query, str):
        return json.dumps({ "result": "[v7_yitu] query 参数必须是字符串" }, ensure_ascii=False, indent=4)
    res = yitu_worker(query)
    if res == '施工方案生成':
        # 获取意图中的参数
        intention_data = extract_intention_data(query)
        if not isinstance(intention_data.get('方案类型'), str):
            return json.dumps({
                "result": "不能识别您需要生成的施工方案的跨越类型，请选择。" ,
                "nextSuggestions": [
                    {
                        "label": "方案类型",
                        "options": ["跨输电线", "跨铁路", "跨高速"],
                    }
                ]
            }, ensure_ascii=False, indent=4)
    return json.dumps({ "result": res }, ensure_ascii=False, indent=4)

# status: pending, done, error
# message: 信息
# progress: 进度 10
@bp.route('/v7/tiqu', methods=['POST'])
def tongyi_tiqu_v7():
    files, intention_data, scheme_type,metadata = get_request_data_v8(request)
    filename = f'%s参数_提取_%s_%s.xlsx' % (scheme_type, datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'), str(uuid.uuid4()))
    # 获取folder_id和session_id
    try:
        # 从cookie中获取用户ID
        user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
        if user_id:
            # 从Redis中获取folder_id和session_id
            folder_id = RedisManager.get(f"user:{user_id}:folder_id") or 'default'
            session_id = RedisManager.get(f"user:{user_id}:lmp_cloud_ias_session_id")
        else:
            folder_id = 'default'
            session_id = None
    except Exception as e:
        print(f"从Redis获取数据失败: {e}")
        folder_id = 'default'
        session_id = None
    app = current_app._get_current_object()
    def background_task(folder_id, session_id):
        with app.app_context():
            try:
                opts = {
                    "scheme_type": scheme_type,  # "跨输电线"/"跨高速"/"跨铁路"
                    # "persist_dir": current_app.config.get("DOCS_PERSIST_DIR", "/data/uploads/docs"),
                    "persist_all": False,  # True=全部落盘；False=仅固定文件落盘
                    # "fixed_docs_by_scene": {...}                        # 可选自定义
                }
                # data, file_infos = read_files_v7(files, progress_callback = lambda progress: RedisManager.set(filename, {'status': 'pending','progress':math.floor(progress * TIQU_MIN_PROCESS/100), 'message':'文件读取中...'}), opts=opts)
                # file_contents = [del_element(a) for a in file_contents]

                # 文件读取修改为 read_files_v9
                # data, file_infos = read_files_v9(
                #     files,
                #     progress_callback=lambda progress: RedisManager.set(filename, {
                #         'status': 'pending',
                #         'progress': math.floor(progress * TIQU_MIN_PROCESS / 100),
                #         'message': '文件读取中...'
                #     }),
                #     opts=opts
                # )
                
                tpl_path = Path(f'app/static/{scheme_type}.html')
                with open(str(tpl_path), "r", encoding="utf-8") as f:
                    tpl_content = f.read()

                config_filename = f'{scheme_type}.xlsx'
                RedisManager.set(filename, {'status': 'pending', 'progress': TIQU_MIN_PROCESS, 'message': '参数提取中...'})
                key_map, all_data = tpl_tiqu_v8(tpl_content, files,
                                                {}, config_filename,
                                                process_pool=get_pool(),
                                                taskId=filename,
                                                metadata=metadata, scheme_type=scheme_type)
                RedisManager.set(filename, {'status': 'pending','progress':TIQU_MAX_PROCESS, 'message':'生成文件中...'})
                upload_json2xlsx(filename, all_data, folder_id, session_id)
                
                RedisManager.set(filename, {'status': 'done','progress':100, 'message':'提取完成'})

            except Exception as e:
                logging.error(f"参数提取发生错误: {str(e)}" )
                logging.error(f"完整的堆栈跟踪:\n{traceback.format_exc()}", )
                RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())
    RedisManager.set(filename, {'status': 'pending','progress':0, 'message':'文件读取中...'})

    executor.submit(background_task, folder_id, session_id)
    return jsonify({'output': filename})

# 这个方法是本地测试方法
@bp.route('/v8/tiqu', methods=['POST'])
def tongyi_tiqu_v8():
    files, intention_data, scheme_type,metadata = get_request_data_v8(request)
    filename = f'%s参数_提取_%s_%s.xlsx' % (scheme_type, datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'), str(uuid.uuid4()))
    # 获取folder_id和session_id
    try:
        # 从cookie中获取用户ID
        user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
        if user_id:
            # 从Redis中获取folder_id和session_id
            folder_id = RedisManager.get(f"user:{user_id}:folder_id") or 'default'
            session_id = RedisManager.get(f"user:{user_id}:lmp_cloud_ias_session_id")
        else:
            folder_id = 'default'
            session_id = None
    except Exception as e:
        print(f"从Redis获取数据失败: {e}")
        folder_id = 'default'
        session_id = None
    # 设置参数
    opts = {
        "scheme_type": scheme_type,  # "跨输电线"/"跨高速"/"跨铁路"
        "persist_all": False,  # True=全部落盘；Fals0e10=仅固定文件落盘
    }
    # # 文件读取
    # data, file_infos = read_files_v9(
    #     files,
    #     progress_callback=lambda progress: RedisManager.set(filename, {
    #         'status': 'pending',
    #         'progress': math.floor(progress * TIQU_MIN_PROCESS / 100),
    #         'message': '文件读取中...'
    #     }),
    #     opts=opts
    # )
    # file_contents = [del_element(a) for a in file_contents]

    tpl_path = Path(f'app/static/{scheme_type}.html')
    with open(str(tpl_path), "r", encoding="utf-8") as f:
        tpl_content = f.read()

    config_filename = f'{scheme_type}.xlsx'
    RedisManager.set(filename,
                     {'status': 'pending', 'progress': TIQU_MIN_PROCESS, 'message': '参数提取中...'})
    key_map, all_data = tpl_tiqu_v8(tpl_content, files,
                                    {}, config_filename,
                                    process_pool=get_pool(),
                                    taskId=filename,
                                    metadata = metadata,scheme_type= scheme_type)
    RedisManager.set(filename,
                     {'status': 'pending', 'progress': TIQU_MAX_PROCESS, 'message': '生成文件中...'})
    upload_json2xlsx(filename, all_data, folder_id, session_id)
    RedisManager.set(filename, {'status': 'done', 'progress': 100, 'message': '提取完成'})
    # except Exception as e:
    #     logger.error(f"参数提取异常：{e}")
    #     RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())

    RedisManager.set(filename, {'status': 'pending', 'progress': 0, 'message': '文件读取中...'})
    return jsonify({'output': filename})

@bp.route('/v7/tuili', methods=['POST'])
def tongyi_tuili_v7():
    files, intention_data, scheme_type,metadata = get_request_data_v8(request)
    filename = f'%s参数_推理_%s_%s.xlsx' % (scheme_type, datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'), str(uuid.uuid4()))
    # 获取folder_id和session_id
    try:
        # 从cookie中获取用户ID
        user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
        if user_id:
            # 从Redis中获取folder_id和session_id
            folder_id = RedisManager.get(f"user:{user_id}:folder_id") or 'default'
            session_id = RedisManager.get(f"user:{user_id}:lmp_cloud_ias_session_id")
        else:
            folder_id = 'default'
            session_id = None
    except Exception as e:
        print(f"从Redis获取数据失败: {e}")
        folder_id = 'default'
        session_id = None
    app = current_app._get_current_object()
    opts = {
        'scheme_type': scheme_type
    }
    data = read_param_kv_xlsx(files)

    def background_task(folder_id, session_id):
        # data, file_infos = read_files_v7(files, progress_callback=lambda progress: RedisManager.set(filename, {'status': 'pending', 'progress': math.floor(progress * TUILI_MIN_PROGRESS/ 100), 'message': '文件读取中...'}))
        RedisManager.set(filename, {'status': 'pending', 'progress': TUILI_MIN_PROGRESS, 'message': '参数推理中...'})
        with app.app_context():
            try:
                tpl_path = Path(f'app/static/{scheme_type}.html').resolve()
                with open(tpl_path, "r", encoding="utf-8") as f:
                    tpl_content = f.read()

                config_filename = f'{scheme_type}.xlsx'
                key_map, all_data = tpl_tuili_v8(
                    tpl_content,
                    data,
                    config_filename,
                    process_pool=get_pool(),
                    scheme_type = scheme_type,
                    progress_callback=lambda data: RedisManager.set(filename, data)
                )

                RedisManager.set(filename, {'status': 'pending', 'progress': 90, 'message': '生成文件中...'})
                file_path = upload_json2xlsx(filename, all_data, folder_id, session_id)
                RedisManager.set(filename, {'status': 'done', 'progress': 100, 'message': '参数推理完成...'})

            except Exception as e:
                logging.error("参数推理发生错误: %s", str(e))
                logging.error("完整的堆栈跟踪:\n%s", traceback.format_exc())
                RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())
    RedisManager.set(filename, {'status': 'pending', 'progress': 0, 'message': '文件读取中...'})
    executor.submit(background_task, folder_id, session_id)
    return jsonify({'output': filename})

# 这是本地测试方法
@bp.route('/v8/tuili', methods=['POST'])
def tongyi_tuili_v8():
    files, intention_data, scheme_type,metadata = get_request_data_v8(request)
    filename = f'%s参数_推理_%s_%s.xlsx' % (scheme_type, datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'), str(uuid.uuid4()))
    # 获取folder_id和session_id
    try:
        # 从cookie中获取用户ID
        user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
        if user_id:
            # 从Redis中获取folder_id和session_id
            folder_id = RedisManager.get(f"user:{user_id}:folder_id") or 'default'
            session_id = RedisManager.get(f"user:{user_id}:lmp_cloud_ias_session_id")
        else:
            folder_id = 'default'
            session_id = None
    except Exception as e:
        print(f"从Redis获取数据失败: {e}")
        folder_id = 'default'
        session_id = None
    app = current_app._get_current_object()
    opts = {
        'scheme_type': scheme_type
    }
    # data, file_infos = read_files_v7(files, progress_callback=lambda progress: RedisManager.set(filename, {
    #     'status': 'pending', 'progress': math.floor(progress * TUILI_MIN_PROGRESS / 100),
    #     'message': '文件读取中...'}))

    data = read_param_kv_xlsx(files)

    RedisManager.set(filename, {'status': 'pending', 'progress': TUILI_MIN_PROGRESS, 'message': '参数推理中...'})
    with app.app_context():
        try:
            tpl_path = Path(f'app/static/{scheme_type}.html').resolve()
            with open(tpl_path, "r", encoding="utf-8") as f:
                tpl_content = f.read()

            config_filename = f'{scheme_type}.xlsx'
            key_map, all_data = tpl_tuili_v8(
                tpl_content,
                data,
                config_filename,
                process_pool=get_pool(),
                scheme_type=scheme_type,
                progress_callback=lambda data: RedisManager.set(filename, data)
            )

            RedisManager.set(filename, {'status': 'pending', 'progress': 90, 'message': '生成文件中...'})
            file_path = upload_json2xlsx(filename, all_data, folder_id, session_id)
            RedisManager.set(filename, {'status': 'done', 'progress': 100, 'message': '参数推理完成...'})

        except Exception as e:
            logger.error(f"推理异常：{e}")
            RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())
    RedisManager.set(filename, {'status': 'pending', 'progress': 0, 'message': '文件读取中...'})
    return jsonify({'output': filename})

@bp.route('/v7/progress', methods=['POST'])
def process_v7():
    data = request.get_json()
    task_id = data.get('taskId') if data else None
    if not task_id:
        return jsonify({'status': 'error', 'message': '缺少 taskId 参数'}), 400

    task = RedisManager.get(task_id)
    if not task:
        return jsonify({'status': 'not_found', 'message': '任务不存在'}), 404

    return jsonify(task)

@bp.route('/v7/xlsx2markdown', methods=['POST'])
def xlsx2markdown_v7():
    # scheme_type, data, file_contents = get_request_data(request)
    files, intention_data, scheme_type, metadata = get_request_data_v8(request)
    data = read_param_kv_xlsx(files)

    # 获取session_id
    session_id = None
    try:
        # 从cookie中获取用户ID
        user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
        if user_id:
            # 从Redis中获取session_id
            session_id = RedisManager.get(f"user:{user_id}:lmp_cloud_ias_session_id")
    except Exception as e:
        print(f"从Redis获取session_id失败: {e}")

    tpl_filename = f'{scheme_type}.html'
    tpl_path = Path(f'app/static/{tpl_filename}').resolve()

    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
        key_map, default_data = content2tpl_data(tpl_content)
        for k,v in default_data.items():
            v = data.get(k, v)
            origin_keys = key_map.get(k)
            for origin_key in origin_keys:
                tpl_content = tpl_content.replace(origin_key, str(v))
        filename = f'%s施工方案_推理_%s_%s.md' % (scheme_type, datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'), str(uuid.uuid4()))
        res = upload_markdown(filename, tpl_content, session_id)
    return jsonify({ 'output': res })


# 优化后（增加重试和模型切换） 2025-8-6
@bp.route('/v8/check', methods=['POST'])
def check_v8():
    # req_json = request.get_json(silent=True) or {}
    # files = req_json.get("files", [])
    # if not files:
    #     return jsonify({"error": "files 不能为空"}), 400
    #
    # intention_data = extract_intention_data(req_json.get("intention_data", ''))
    # is_check控制是否为审查，审查不需要传意图
    files, intention_data, scheme_type, metadata = get_request_data_v8(request,is_check= True)

    # 生成任务ID
    task_id = uuid.uuid4().hex

    # 初始化进度
    set_task_status(task_id, {
        "status": "pending",
        "progress": 0,
        "message": "任务已提交"
    })
    # 开启异步任务
    start_document_review_task_v7_sync(task_id, files, intention_data)

    return jsonify({'output': task_id})

# 人工智能平台门户接口代理
@bp.route('/api-proxy/<path:subpath>', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH'])
def proxy_request1(subpath):
    content_type = request.headers.get('Content-Type')
    on_url=lambda config: config.get('server')
    user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
    def on_parsed(data, files, json_data):
        if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
            question = json_data.get('text')
        else:
            question = next((a for a in json_data['messages'] if a.get('role') == 'user'), {}).get('content')
        message_data = {k: json_data.get(k) for k in ['appKey', 'agentId', 'agentVersion', 'sessionId', 'files','filesInfo'] if json_data.get(k)}
        client_id = json_data.get('clientId')
        project_id = json_data.get('projectId')
        user_name = json_data.get('userName')
        return question, message_data,client_id,project_id,user_name

    def success(answer, *args):
        question, message_data,client_id,project_id,user_name = args
        # logger.info('success =', answer)
        data = {
            **message_data,
            'question': question,
            'answer': answer,
        }
        # 创建消息记录
        MessageService.create(data,project_id,client_id,user_name)
    
    if subpath == current_app.config.get('LMP_CLOUD_IAS_CHAT_SUBPATH'):
        if 'application/json' in content_type:
            json_data = request.get_json(silent=True) or {}
            stream = json_data.get('stream')
            resp = balance_proxy_request(user_id, request=request, stream=stream, subpath=subpath, on_parsed=on_parsed, success=success, on_url=on_url, timeout=3)
            return resp
            # return Response(
            #     stream_with_context(resp()),
            #     status=200,
            #     # headers=response_headers,
            #     content_type='text/event-stream'
            # )
        else:
            raise Exception('[proxy_request] 不支持的请求类型 = %s' % content_type)
    else:
        resp = balance_proxy_request(user_id, request=request, subpath=subpath, on_url=on_url, timeout=3)
        # 存储 session_id 到 Redis 中
        if subpath == current_app.config.get('LMP_CLOUD_IAS_CREATE_SUBPATH'):
            session_id = resp.json.get('data').get('sessionId')
            logger.info(f"创建会话接口返回的session_id为:{session_id}")
            if session_id:
                # 从cookie中获取用户ID
                # user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
                if user_id:
                    # 每次创建新的会话就重新创建文件夹id
                    folder_id = uuid.uuid4().hex
                    # 存储到Redis
                    RedisManager.set(f"user:{user_id}:lmp_cloud_ias_session_id", session_id)
                    RedisManager.set(f"user:{user_id}:folder_id", folder_id)
                    logger.info(f"Redis存储的session_id为:{session_id}")
                    logger.info(f"Redis存储的folder_id为:{folder_id}")
                    logger.info(f"用户ID:{user_id}")
        return resp

# 人工智能平台千问接口代理
# http://25.215.212.21:80/xlm-gateway-jsvhhg/sfm-api-gateway/gateway/agent/api/clearSession
@bp.route('/api-proxy-clear/<path:subpath>', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH'])
def proxy_request2(subpath):
    on_url=lambda config: config.get('plantform_server')
    on_authorization=lambda config: config.get('plantform_authorization')
    user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
    resp = balance_proxy_request(user_id, request=request, subpath=subpath, on_url=on_url, on_authorization=on_authorization, timeout=3)
    return  resp

# 核心任务入口（优化后）2025-08-05 #
def start_document_review_task_v7_sync(task_id: str, files: list, intention_data: dict):
    app_config = current_app.config.copy()
    env = CONFIG_CACHE['owl.env']
    """
        后台异步启动文档审查任务（PDF 页面格式检查 + 大模型内容审查）。
        优化点：
        1. 降并发 MAX_WORKERS = 8；
        2. 全局 HTTP_SESSION 复用连接；
        3. fut.result() 包裹 try/except，单个 section 失败仅标记 error；
        4. timeout 改为 60s，与 DashScope 实际延迟匹配；
        5. parse_word_file() 转 PDF 失败即抛异常，及早暴露问题。
    """

    def run_task():
        file_path: str | None = None
        t0 = time.time()
        try:
            #  Step‑1 解析 Word  #
            logger.info(f"[{task_id}] Step‑1: 保存并解析 Word")

           # file_path = save_file_to_static(files[0])
            file_path =  files[0].get("url")
            if file_path is None:
                logger.error("文件路径不存在")

            logger.info("开始切片")
            t1 = time.time()
            _ , text_blocks = parse_word_file(file_path, "section")
            logger.info(f"切片结束，耗时：{time.time() - t1}")

            logger.info(f"方案编制时间：{_}")
            # Step‑2 并发审查  #
            total = len(text_blocks)
            logger.info(f"[{task_id}] Step‑2: 并发审查，共 {total} 段")

            def call_model_api_v7(section_name: str, section_content: str) -> tuple[str, dict[str, any]]:
                if env == "dev":
                    url = "https://dashscope.aliyuncs.com/api/v1/apps/ec81fe82eeb540bc8a452f592e36a212/completion"
                    headers = {
                        "Authorization": "Bearer sk-8705f4338d454032a7b04beda4a9e7c5",
                        "Content-Type": "application/json",
                    }
                    body = {
                        "input": {"prompt": section_content},
                        "parameters": {},
                        "debug": {}
                    }
                    resp = request_with_retry(url, headers, body,model="aliyun-dashscope",)
                    return section_name, resp

                # 多模型切换逻辑
                last_error: Exception | None = None
                attempts: list[dict] = []
                # 默认取第一个模型服务
                for svc in app_config.get("CHECK_BIGMODEL_SERVICES", []):
                    url = svc.get("url")
                    model = svc.get("model")
                    vendor = svc.get("vendor") or svc.get("name") or "光明大模型"
                    headers = {
                        "Content-Type": "application/json;charset=utf-8",
                        "Authorization": svc.get("authorization")
                    }
                    system_prompt = render_prompt_from_cfg(
                        CONFIG_CACHE, "ai_check", {"startTime": _}
                    )
                    # 请求体
                    body = {
                        "model": model,
                        "messages": [
                            {
                                "role": "system",
                                "content": str(system_prompt)
                            },
                            {
                                "role": "user",
                                "content": str(section_content)
                            }
                        ],
                        "stream": "false",
                        "temperature": svc.get("min_temperature","0.2"),
                        "top_p": svc.get("top_p","0.3"),
                        "presence_penalty": svc.get("presence_penalty","0"),
                    }
                    try:
                        # logger.info(f"[{task_id}] {section_name} 请求模型服务: {svc['model']} ({url})，请求体总字符数: {len(json.dumps(body))}")
                        # resp = requests.post(url, headers=headers,json=body)
                        resp = request_with_retry(url, headers, body,
                                                  task_id = task_id,
                                                  model=svc["model"], vendor=vendor)
                        return section_name, resp

                    except Exception as e:
                        # 记录每次失败记录
                        attempts.append({
                            "vendor": vendor,
                            "endpoint": url,
                            "model": model,
                            "httpStatus": getattr(e, "http_status", None),
                            "code": getattr(e, "code", "NETWORK_ERROR"),
                            "retriable": getattr(e, "retriable", None),
                            "message": str(e),
                        })
                        last_error = e
                        logger.info(f"[ModelSwitch] 服务 {url} 失败：{e}，切换下一个模型")
                        continue

                # 如果 last_error 仍然存在，说明所有模型服务都失败了
                if last_error is not None:
                    try:
                        setattr(last_error, "attempts", attempts)
                    except Exception as ex:
                        pass
                    raise last_error
                raise RuntimeError("未配置任何 CHECK_BIGMODEL_SERVICES，无法调用大模型")

            model_page_data: dict[str, list[dict]] = defaultdict(list)
            # 错误片段
            error_sections: list[str] = []
            # 错误明细
            error_details: list[dict] = []
            # 错误代码统计
            error_code_counter: dict[str, int] = {}

            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                future_format = executor.submit(check_document_format_with_page, file_path)

                futures_model = {
                    executor.submit(call_model_api_v7, n, c): n
                    for n, c in text_blocks.items()
                }
                # 1. 拿到格式检查结果 #
                format_result: dict[str, list[dict]] = json.loads(future_format.result())

                done = 0
                # 2. 把模型审查结果也按 key（页码/section）收集到 model_page_data —— #
                for fut in as_completed(futures_model):
                    section_name = futures_model[fut]
                    try:
                        sec_name, response_json = fut.result()
                        logger.info(f"{section_name} 模型返回：{response_json}")
                        if env == "dev":
                            raw_text = response_json.get("output", {}).get("text", "")
                            if "```json" in raw_text:
                                m = re.search(r"```json\n(.*?)\n```", raw_text, re.S)
                                if not m:
                                    raise ValueError(f"{section_name} 未找到合法 JSON")
                                raw_text = m.group(1)

                            section_data = json.loads(raw_text)
                            for page, issues in section_data.items():
                                model_page_data.setdefault(page, []).extend(issues)
                        else:
                            raw_text = response_json.get("choices", [])[0].get("message", {}).get("content", "")
                            # 这里兼容推理模型返回的内容格式
                            # (?=</answer>|<answer>) 表示“匹配到下一个 </answer> 或者 下一个 <answer> 之前的所有内容”
                            m_ans = re.search(r"<answer>(.*?)(?=</answer>|<answer>)", raw_text, re.S)
                            if m_ans:
                                raw_text = m_ans.group(1)
                            if "```json" in raw_text:
                                match = re.search(r'```json\n(.*?)\n```', raw_text, re.DOTALL)
                                if not match:
                                    raise ValueError(f"{section_name} 未找到合法 JSON")
                                extracted_json_str = match.group(1)
                                section_page_data = json.loads(extracted_json_str)
                            else:
                                section_page_data = json.loads(raw_text)

                            for page, issues in section_page_data.items():
                                model_page_data.setdefault(page, []).extend(issues)

                    except Exception as e:
                        # 单段失败 → 标记错误，继续处理其他段
                        logger.info(f"[{task_id}] {section_name} 失败：{type(e).__name__}: {e}")
                        error_sections.append(section_name)
                        current_progress = TIQU_MIN_PROCESS + int(
                            done / max(1, total) * (TIQU_MAX_PROCESS - TIQU_MIN_PROCESS)
                        )
                        if isinstance(e, ModelRequestError):
                            detail = {
                                "section": section_name,
                                "vendor": getattr(e, "vendor", None),
                                "endpoint": getattr(e, "endpoint", None),
                                "model": getattr(e, "model", None),
                                "httpStatus": getattr(e, "http_status", None),
                                "code": getattr(e, "code", "MODEL_UPSTREAM_ERROR"),
                                "retriable": getattr(e, "retriable", None),
                                "attempts": getattr(e, "attempts", None),
                            }
                            error_details.append(detail)
                            code_key = detail["code"] or "MODEL_UPSTREAM_ERROR"
                            error_code_counter[code_key] = error_code_counter.get(code_key, 0) + 1
                            set_task_status(task_id, {
                                "status": "pending",
                                "progress": current_progress,
                                "message": (
                                    f"第三方模型服务波动：{detail['vendor'] or 'unknown'}（{detail['model'] or 'unknown'}），"
                                    f"HTTP {detail['httpStatus'] or 'N/A'}；系统已切换备用通道。"
                                ),
                                "error": {
                                    "code": code_key,
                                    **detail
                                }
                            })
                        else:
                            # 系统内部处理异常
                            detail = {
                                "section": section_name,
                                "code": "SYSTEM_ERROR",
                                "message": str(e),
                            }
                            error_details.append(detail)
                            error_code_counter["SYSTEM_ERROR"] = error_code_counter.get("SYSTEM_ERROR", 0) + 1
                            set_task_status(task_id, {
                                "status": "pending",
                                "progress": current_progress,
                                "message": f"系统处理异常：{section_name} 失败",
                                "error": detail
                            })
                    finally:
                        done += 1
                        progress = TIQU_MIN_PROCESS + int(
                            done / total * (TIQU_MAX_PROCESS - TIQU_MIN_PROCESS)
                        )
                        elapsed_sec = time.time() - t0
                        elapsed_min = round(elapsed_sec / 60, 2)
                        set_task_status(task_id, {
                                "status": "pending",
                                "progress": progress,
                                "message": f"模型审查 {done}/{total}",
                                "duration": elapsed_min
                            })

            # Step‑3 合并 #
            logger.info(f"[{task_id}] Step‑3: 结果合并")
            set_task_status(task_id, {"status": "pending", "progress": 90, "message": "审查合并中"})
            # 3. 用相同的 key 把两份结果“合并”到同一个页
            merged_result: dict[str, list[dict]] = {}
            # 取到所有的key
            pages = set(format_result) | set(model_page_data)
            for p in pages:
                merged_result[p] = format_result.get(p, []) + model_page_data.get(p, [])

            # 失败的片段
            if error_sections:
                merged_result["error_sections"] = error_sections

            # 错误明细
            if error_details:
                merged_result["errors"] = error_details

            # 统计信息
            error_summary = {
                "totalSections": total,
                "failedSections": len(error_sections),
                "byCode": error_code_counter,  # 例如 {"UNAUTHORIZED": 24}
            }

            # Step‑4 完成 #
            elapsed_sec = time.time() - t0
            elapsed_min = round(elapsed_sec / 60, 2)
            set_task_status(task_id, {
                    "status": "done",
                    "progress": 100,
                    "message": "审查完成",
                    "result": merged_result,
                    "duration": elapsed_min,
                    "hasErrors": bool(error_sections),
                    "errorSummary": error_summary
                })
            logger.info(f"[{task_id}] 任务完成,总耗时：{elapsed_min} 分钟")

        except Exception as e:
            logger.info(f"[{task_id}] 任务失败：{e}")
            elapsed_sec = time.time() - t0
            elapsed_min = round(elapsed_sec / 60, 2)

            if isinstance(e, ModelRequestError):
                set_task_status(task_id, {
                    "status": "error",
                    "progress": 100,
                    "message": "第三方大模型服务暂不可用，请稍后重试",
                    "error": {
                        "code": "MODEL_UPSTREAM_UNAVAILABLE",
                        "vendor": getattr(e, "vendor", None),
                        "endpoint": getattr(e, "endpoint", None),
                        # "model": getattr(e, "model", None),
                        "httpStatus": getattr(e, "http_status", None),
                        "attempt": getattr(e, "attempt", None),
                        "attempts": getattr(e, "attempts", None),
                    },
                    "duration": elapsed_min
                })
            else:
                set_task_status(task_id, {
                    "status": "error",
                    "progress": 100,
                    "message": "系统执行失败",
                    "error": {
                        "code": "SYSTEM_ERROR",
                        "detail": str(e),
                    },
                    "duration": elapsed_min
                })
        finally:
            if file_path and os.path.exists(file_path):
                pass
                # os.remove(file_path)
                # logger.info(f"[{task_id}] 临时文件已清理：{file_path}")
    # 以守护线程后台运行
    threading.Thread(target=run_task, daemon=True).start()

@bp.route('/v7/table/preview', methods=['POST'])
@JsonSerializer()
def preview_table():
    payload = request.get_json(force=True) or {}
    scheme_type = payload.get('schemeType')      # 业务类型 跨高速、跨铁路、跨输电线
    type_name   = payload['typeName']            # 表格名称
    version     = payload['version']             # 版本号
    ctx         = payload.get('context', {})     # 上下文数据
    need_html   = bool(payload.get('needHtml'))  # 是否需要渲染 HTML（默认 False）

    vals = build_preview_data(ctx, need_html, scheme_type, type_name, version)

    return AjaxResponse.from_success(data={
        "version": version,
        "vals": vals
    })

def set_task_status(task_id: str, data: dict):
    """
        设置任务状态到 Redis。
    Args:
        task_id: 任务ID
        data: 业务数据
    Returns:
    """
    key = f"{task_id}"
    RedisManager.set(key, data)



# 优化后（增加重试和模型切换） 2025-09-12
@bp.route('/v7/check', methods=['POST'])
def check_v7():
    # req_json = request.get_json(silent=True) or {}
    # files = req_json.get("files", [])
    # if not files:
    #     return jsonify({"error": "files 不能为空"}), 400
    #
    # intention_data = extract_intention_data(req_json.get("intention_data", ''))
    # is_check控制是否为审查，审查不需要传意图
    files, intention_data, scheme_type, metadata = get_request_data_v8(request,is_check= True)

    # 生成任务ID
    task_id = uuid.uuid4().hex

    # 初始化进度
    set_task_status(task_id, {
        "status": "pending",
        "progress": 0,
        "message": "任务已提交"
    })
    # 开启异步任务
    start_document_review_task_v7_sync_v2(task_id, files)

    return jsonify({'output': task_id})


# 核心任务入口（优化后）2025-09-12 #
def start_document_review_task_v7_sync_v2(task_id: str, files: list):
    app_config = current_app.config.copy()
    env = CONFIG_CACHE['owl.env']
    """
        后台异步启动文档审查任务（PDF 页面格式检查 + 大模型内容审查）。
    """

    def run_task():
        file_path: str | None = None
        t0 = time.time()
        try:
            # ---- 并发监控：统一打印方法（池级 / 进程级 / 本请求级） ----
            def _log_pool_state(tag: str, req_done: int, req_total: int, future_format_done: bool) -> None:
                # 池级：活跃线程 / 最大线程
                try:
                    pool = get_pool()
                    max_workers = getattr(pool, "_max_workers", None)
                except Exception:
                    pool, max_workers = None, None
                active_pool_threads = sum(1 for t in threading.enumerate() if str(t.name).startswith("io"))

                # 全局任务飞行量（估算）
                inflight, total_permits = None, None
                try:
                    gate = get_gate()
                    total_permits = int(MODEL_THREADS) * int(MODEL_QUEUE_MULT)
                    avail = getattr(gate, "_value", None)
                    if isinstance(avail, int):
                        inflight = total_permits - avail
                except Exception:
                    pass

                # 本请求级：理论同时在跑的任务（≤ MAX_WORKERS）
                submitted = req_total + 1  # +1 为格式检查任务
                done_all = req_done + (1 if future_format_done else 0)
                req_inflight_est = max(0, submitted - done_all)
                req_inflight_cap = min(MAX_WORKERS, req_inflight_est)

                logger.info(
                    f"[{task_id}] [{tag}] "
                    f"req_inflight≤{req_inflight_cap}/{MAX_WORKERS} "
                    f"(submitted={submitted}, done={done_all}); "
                    f"pool_active={active_pool_threads}/{max_workers}; "
                    f"global_inflight≈{inflight}/{total_permits}; "
                    f"proc_threads={threading.active_count()}"
                )

            #  Step-1 解析 Word  #
            logger.info(f"[{task_id}] Step-1: 保存并解析 Word")

            # file_path = save_file_to_static(files[0])
            file_path = files[0].get("url")
            if file_path is None:
                logger.error("文件路径不存在")

            logger.info("开始word转pdf")
            t1 = time.time()
            _, text_blocks = parse_word_file(file_path, "section")
            logger.info(f"pdf转word结束，耗时：{time.time() - t1}")

            logger.info(f"方案编制时间：{_}")
            # Step-2 并发审查  #
            total = len(text_blocks)
            logger.info(f"[{task_id}] Step-2: 并发审查，共 {total} 段")

            def call_model_api_v7(section_name: str, section_content: str) -> tuple[str, dict[str, any]]:
                if env == "dev":
                    url = "https://dashscope.aliyuncs.com/api/v1/apps/ec81fe82eeb540bc8a452f592e36a212/completion"
                    headers = {
                        "Authorization": "Bearer sk-8705f4338d454032a7b04beda4a9e7c5",
                        "Content-Type": "application/json",
                    }
                    body = {
                        "input": {"prompt": section_content},
                        "parameters": {},
                        "debug": {}
                    }
                    resp = request_with_retry(url, headers, body, model="aliyun-dashscope")
                    return section_name, resp

                # 多模型切换逻辑
                last_error: Exception | None = None
                attempts: list[dict] = []
                for svc in app_config.get("CHECK_BIGMODEL_SERVICES", []):
                    url = svc.get("url")
                    model = svc.get("model")
                    vendor = svc.get("vendor") or svc.get("name") or "光明大模型"
                    headers = {
                        "Content-Type": "application/json;charset=utf-8",
                        "Authorization": svc.get("authorization")
                    }
                    system_prompt = render_prompt_from_cfg(
                        CONFIG_CACHE, "ai_check", {"startTime": _}
                    )
                    body = {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": str(system_prompt)},
                            {"role": "user", "content": str(section_content)}
                        ],
                        "stream": "false",
                        "temperature": svc.get("min_temperature", "0.2"),
                        "top_p": svc.get("top_p", "0.3"),
                        "presence_penalty": svc.get("presence_penalty", "0"),
                    }
                    try:
                        resp = request_with_retry(
                            url, headers, body,
                            task_id=task_id, model=svc["model"], vendor=vendor
                        )
                        return section_name, resp
                    except Exception as e:
                        attempts.append({
                            "vendor": vendor,
                            "endpoint": url,
                            "model": model,
                            "httpStatus": getattr(e, "http_status", None),
                            "code": getattr(e, "code", "NETWORK_ERROR"),
                            "retriable": getattr(e, "retriable", None),
                            "message": str(e),
                        })
                        last_error = e
                        logger.info(f"[ModelSwitch] 服务 {url} 失败：{e}，切换下一个模型")
                        continue

                if last_error is not None:
                    try:
                        setattr(last_error, "attempts", attempts)
                    except Exception:
                        pass
                    raise last_error
                raise RuntimeError("未配置任何 CHECK_BIGMODEL_SERVICES，无法调用大模型")

            model_page_data: dict[str, list[dict]] = defaultdict(list)
            error_sections: list[str] = []
            error_details: list[dict] = []
            error_code_counter: dict[str, int] = {}

            # ---------- 共享池 + 单请求并发闸门 ----------
            limiter = PerRequestLimiter(limit=MAX_WORKERS)

            # 1) 页面格式检查（单任务）
            future_format = limiter.submit(check_document_format_with_page, file_path)

            # 2) 模型审查（多任务）
            futures_model = {
                limiter.submit(call_model_api_v7, n, c): n
                for n, c in text_blocks.items()
            }

            # 首次提交后打印一次全景并发情况
            _log_pool_state("submit", req_done=0, req_total=total, future_format_done=future_format.done())

            # 1. 先拿到格式检查结果
            format_result: dict[str, list[dict]] = json.loads(future_format.result())
            _log_pool_state("format-done", req_done=0, req_total=total, future_format_done=True)

            done = 0
            # 2. 收集模型结果（完全保留原有解析与错误处理逻辑）
            for fut in as_completed(futures_model):
                section_name = futures_model[fut]
                try:
                    sec_name, response_json = fut.result()
                    logger.info(f"{section_name} 模型返回：{response_json}")
                    if env == "dev":
                        raw_text = response_json.get("output", {}).get("text", "")
                        if "```json" in raw_text:
                            m = re.search(r"```json\n(.*?)\n```", raw_text, re.S)
                            if not m:
                                raise ValueError(f"{section_name} 未找到合法 JSON")
                            raw_text = m.group(1)
                        section_data = json.loads(raw_text)
                        for page, issues in section_data.items():
                            model_page_data.setdefault(page, []).extend(issues)
                    else:
                        raw_text = response_json.get("choices", [])[0].get("message", {}).get("content", "")
                        # 兼容 <answer> 包裹
                        m_ans = re.search(r"<answer>(.*?)(?=</answer>|<answer>)", raw_text, re.S)
                        if m_ans:
                            raw_text = m_ans.group(1)
                        if "```json" in raw_text:
                            match = re.search(r'```json\n(.*?)\n```', raw_text, re.DOTALL)
                            if not match:
                                raise ValueError(f"{section_name} 未找到合法 JSON")
                            extracted_json_str = match.group(1)
                            section_page_data = json.loads(extracted_json_str)
                        else:
                            section_page_data = json.loads(raw_text)
                        for page, issues in section_page_data.items():
                            model_page_data.setdefault(page, []).extend(issues)

                except Exception as e:
                    # 单段失败 → 标记错误，继续处理其他段
                    logger.info(f"[{task_id}] {section_name} 失败：{type(e).__name__}: {e}")
                    error_sections.append(section_name)
                    current_progress = TIQU_MIN_PROCESS + int(
                        done / max(1, total) * (TIQU_MAX_PROCESS - TIQU_MIN_PROCESS)
                    )
                    if isinstance(e, ModelRequestError):
                        detail = {
                            "section": section_name,
                            "vendor": getattr(e, "vendor", None),
                            "endpoint": getattr(e, "endpoint", None),
                            "model": getattr(e, "model", None),
                            "httpStatus": getattr(e, "http_status", None),
                            "code": getattr(e, "code", "MODEL_UPSTREAM_ERROR"),
                            "retriable": getattr(e, "retriable", None),
                            "attempts": getattr(e, "attempts", None),
                        }
                        error_details.append(detail)
                        code_key = detail["code"] or "MODEL_UPSTREAM_ERROR"
                        error_code_counter[code_key] = error_code_counter.get(code_key, 0) + 1
                        set_task_status(task_id, {
                            "status": "pending",
                            "progress": current_progress,
                            "message": (
                                f"第三方模型服务波动：{detail['vendor'] or 'unknown'}（{detail['model'] or 'unknown'}），"
                                f"HTTP {detail['httpStatus'] or 'N/A'}；系统已切换备用通道。"
                            ),
                            "error": {"code": code_key, **detail}
                        })
                    else:
                        # 系统内部处理异常
                        detail = {
                            "section": section_name,
                            "code": "SYSTEM_ERROR",
                            "message": str(e),
                        }
                        error_details.append(detail)
                        error_code_counter["SYSTEM_ERROR"] = error_code_counter.get("SYSTEM_ERROR", 0) + 1
                        set_task_status(task_id, {
                            "status": "pending",
                            "progress": current_progress,
                            "message": f"系统处理异常：{section_name} 失败",
                            "error": detail
                        })
                finally:
                    done += 1
                    # 每完成一段都打印一次快照
                    _log_pool_state("section-done", req_done=done, req_total=total, future_format_done=future_format.done())

                    progress = TIQU_MIN_PROCESS + int(
                        done / total * (TIQU_MAX_PROCESS - TIQU_MIN_PROCESS)
                    )
                    elapsed_sec = time.time() - t0
                    elapsed_min = round(elapsed_sec / 60, 2)
                    set_task_status(task_id, {
                        "status": "pending",
                        "progress": progress,
                        "message": f"模型审查 {done}/{total}",
                        "duration": elapsed_min
                    })

            # Step-3 合并 #
            logger.info(f"[{task_id}] Step-3: 结果合并")
            set_task_status(task_id, {"status": "pending", "progress": 90, "message": "审查合并中"})
            merged_result: dict[str, list[dict]] = {}
            pages = set(format_result) | set(model_page_data)
            for p in pages:
                merged_result[p] = format_result.get(p, []) + model_page_data.get(p, [])

            if error_sections:
                merged_result["error_sections"] = error_sections
            if error_details:
                merged_result["errors"] = error_details

            error_summary = {
                "totalSections": total,
                "failedSections": len(error_sections),
                "byCode": error_code_counter,
            }

            # Step-4 完成 #
            elapsed_sec = time.time() - t0
            elapsed_min = round(elapsed_sec / 60, 2)
            set_task_status(task_id, {
                "status": "done",
                "progress": 100,
                "message": "审查完成",
                "result": merged_result,
                "duration": elapsed_min,
                "hasErrors": bool(error_sections),
                "errorSummary": error_summary
            })
            logger.info(f"[{task_id}] 任务完成,总耗时：{elapsed_min} 分钟")

        except Exception as e:
            logger.info(f"[{task_id}] 任务失败：{e}")
            elapsed_sec = time.time() - t0
            elapsed_min = round(elapsed_sec / 60, 2)

            if isinstance(e, ModelRequestError):
                set_task_status(task_id, {
                    "status": "error",
                    "progress": 100,
                    "message": "第三方大模型服务暂不可用，请稍后重试",
                    "error": {
                        "code": "MODEL_UPSTREAM_UNAVAILABLE",
                        "vendor": getattr(e, "vendor", None),
                        "endpoint": getattr(e, "endpoint", None),
                        "httpStatus": getattr(e, "http_status", None),
                        "attempt": getattr(e, "attempt", None),
                        "attempts": getattr(e, "attempts", None),
                    },
                    "duration": elapsed_min
                })
            else:
                set_task_status(task_id, {
                    "status": "error",
                    "progress": 100,
                    "message": "系统执行失败",
                    "error": {"code": "SYSTEM_ERROR", "detail": str(e)},
                    "duration": elapsed_min
                })
        finally:
            if file_path and os.path.exists(file_path):
                # os.remove(file_path)
                logger.info(f"[{task_id}] 临时文件：{file_path}")
    # 保持原有：以守护线程后台运行
    threading.Thread(target=run_task, daemon=True).start()
