import math
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from io import BytesIO
import json
import os
from pathlib import Path
import re
import time

import pymupdf as fitz
from PIL import Image
import uuid

from flask import Blueprint, Response, request, jsonify
import pandas as pd
import requests
from app.extensions.process_pool_extension import process_request_model
from app.services.message_service import MessageService

from app.utils.banlanceUtil import balance_proxy_request
from app.utils.baseUtil import bimports, bpath, gfloat
from app.utils.docx2html import word_to_html
from app.utils.exceptions import handle_error
import logging

from app.utils.html2docx import html_to_word
from app.utils.jsonUtil import CustomJSONEncoder
from app.utils.parseWordUtil import extract_text_from_docx, clean_text, convertWord, parse_word_file, \
    AI_CHECK_SYSTEM_PROMPT
from app.utils.request_with_retry_util import request_with_retry, MAX_WORKERS, ModelRequestError
from app.utils.sankuaUtil import tiqu_prompt, yitu_worker, TIQU_MIN_PROCESS, TIQU_MAX_PROCESS
from app.utils.tplUtil import content2tpl_data, get_tpl_config, tpl_jisuan, tpl_tiqu, tpl_tuili, tpl_tuili_prompts, \
    tpl_tuili_v7, tpl_tiqu_v7, TUILI_MIN_PROGRESS
from app.utils.uploadUtil import upload_json2xlsx, upload_markdown
from app.utils.workflow_scripts import dict_merge, extract_intention_data, get_request_data, get_request_data_v7, \
    read_files_v7, strs2dict, get_file_bytes, save_file_to_static, read_fmted_file
from configs.index import get_sankua_config
from app.utils.verify import check_document_format_with_page
import concurrent.futures
from flask import current_app
import traceback

from app.utils.redisManager import RedisManager
from collections import defaultdict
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

@bp.route('/config', methods=['GET'])
@handle_error
def config():
    logger.info('config')
    env = os.getenv('FLASK_DEBUG', 'dev')
    if env == 'dev':
        res = json.dumps(dict(current_app.config), cls=CustomJSONEncoder, ensure_ascii=False, indent=4)
        return Response(res, mimetype='application/json; charset=UTF-8')
    else:
        return jsonify({'message': 'not dev environment'})
    
# 人工智能平台_通用接口测试
@bp.route('/test/tongyi', methods=['GET', 'POST'])
def test_tongyi():
    params = request.args.to_dict()
    data = request.get_json()
    result = {
        "params": params,
        "data": data,
    }
    return jsonify({ "result": result })

"""
http://localhost:5000/markdown
施工方案更新
"""
@bp.route('/v6/markdown', methods=['POST'])
def app_markdown():
    params = request.args.to_dict()

    # 检查是否上传了文件
    if 'file' not in request.files:
        return jsonify({'msg': 'No file part', 'status': 400})
    file = request.files['file']

    # 检查文件名是否为空
    if file.filename == '':
        return jsonify({'msg': 'No selected file', 'status': 400})

    # 确保上传的是 markdown 文件
    if not file.filename.endswith(('.md')):
        return jsonify({'msg': 'File is not an Markdown file', 'status': 400})

    # 接收普通参数
    intention_data = extract_intention_data(request.form.get('intention_data', ''))
    filename = request.form.get('filename', '施工方案_%s.md' % str(uuid.uuid4()))
    scheme_type = intention_data.get('方案类型')
    if not scheme_type:
        # raise Exception('方案类型不能为空')
        return '方案类型不能为空'

    try:
        tpl_content = file.read().decode('utf-8')
        res = upload_markdown(filename, tpl_content)
        return res
    except Exception as e:
        logger.info('[app_markdown] error')
        return jsonify({'msg': f'An error occurred: {str(e)}', 'status': 500 })



@bp.route('/save_plane_section_file', methods=['POST'])
def save_plane_section_file():
    # 平断面图
    if 'file' in request.files :
        plane_section_file = request.files['file']
        if plane_section_file.filename != '':
            filename_without_suffix, suffix = os.path.splitext(plane_section_file.filename)
            new_filename = filename_without_suffix + '_' + str(uuid.uuid4()) + '.png'
            plane_section_file_path = Path(f'/data/draw/{new_filename}').resolve()
            image_data = plane_section_file.read()
            image = Image.open(BytesIO(image_data))
            if image.mode != 'RGB':
                image = image.convert('RGB')

            try:
                image.save(plane_section_file_path, format='PNG')
            except Exception as e:
                logger.info('[save_plane_section_file] No such file or directory')

            result = {'平断面图': f'{current_app.config.get("DRAW_IMAGE_PREFIX")}/{new_filename}'}
            return Response(
                response=json.dumps(result, ensure_ascii=False),
                status=200,
                mimetype='application/json; charset=utf-8'
            )
    return Response(
        response='',
        status=400,
        mimetype='application/json; charset=utf-8'
    )

@bp.route('/v6/tiqu', methods=['POST'])
def v6_tiqu():
    params = request.args.to_dict()
    req_json = request.get_json()
    if req_json is None:
        raise Exception("请求参数不能为空")

    file_contents = req_json.get("fileContents", [])
    data = req_json.get("data", {})
    intention_data = extract_intention_data(req_json.get("intention_data", ''))
    scheme_type = intention_data.get('方案类型')
    # sleep(1200) 测试dify网关超时
    if not scheme_type:
        # raise Exception('方案类型不能为空')
        return '方案类型不能为空'

    tpl_filename = f'{scheme_type}.html'
    config_filename = f'{scheme_type}.xlsx'
    tpl_path = Path(f'app/static/{tpl_filename}').resolve()
    # file_contents = [
    #     "跨越线路名称=测试跨越线路,跨越线路电压等级=测试跨越线路电压等级,封网宽度='8米',导线风偏值='2.2米',导线直径='10nm',被跨越线路停电及封网日期='2025年9月13日-2025年9月14日',被跨越线路停电及拆除绝缘网日期='2025年9月18日-2025年9月19日'"
    # ]
    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
        # qkData = query_knowledge('施工特点及难点')
        # content = qkData[0].get('content')

        key_map, all_data = tpl_tiqu(tpl_content, file_contents, data, config_filename, current_app.extensions["process_pool_extension"].process_pool)
        # return '![scene.jpg](https://img1.baidu.com/it/u=1097951435,212878480&fm=253&fmt=auto&app=138&f=JPEG?w=800&h=1428)'
        # return f'![{new_file_name}](/download/{new_file_name})'
        # with open('带电跨越110kV牌林线专项施工方案1.html', mode='w', encoding='utf-8') as f:
        #     f.write(tpl_content)
        params = request.args.to_dict()
        # datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = params.get('filename', '%s参数_提取_%s.xlsx' % (scheme_type, str(uuid.uuid4())))
        file_path = upload_json2xlsx(filename, all_data)
        return file_path

@bp.route('/v6/tuili', methods=['POST'])
def v6_tuili():
    params = request.args.to_dict()
    req_json = request.get_json()
    if req_json is None:
        raise Exception("请求参数不能为空")
    data = req_json.get("data", {})
    intention_data = extract_intention_data(req_json.get("intention_data", ''))
    scheme_type = intention_data.get('方案类型')
    if not scheme_type:
        # raise Exception('方案类型不能为空')
        return '方案类型不能为空'

    tpl_filename = f'{scheme_type}.html'
    config_filename = f'{scheme_type}.xlsx'
    tpl_path = Path(f'app/static/{tpl_filename}').resolve()
    # file_contents = [
    #     "跨越线路名称=测试跨越线路,跨越线路电压等级=测试跨越线路电压等级,封网宽度='8米',导线风偏值='2.2米',导线直径='10nm',被跨越线路停电及封网日期='2025年9月13日-2025年9月14日',被跨越线路停电及拆除绝缘网日期='2025年9月18日-2025年9月19日'"
    # ]
    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
        # qkData = query_knowledge('施工特点及难点')
        # content = qkData[0].get('content')
        key_map, all_data = tpl_tuili(tpl_content, data, config_filename, current_app.extensions["process_pool_extension"].process_pool,scheme_type)
        # return '![scene.jpg](https://img1.baidu.com/it/u=1097951435,212878480&fm=253&fmt=auto&app=138&f=JPEG?w=800&h=1428)'
        # return f'![{new_file_name}](/download/{new_file_name})'
        # with open('带电跨越110kV牌林线专项施工方案1.html', mode='w', encoding='utf-8') as f:
        #     f.write(tpl_content)
        params = request.args.to_dict()
        # datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = params.get('filename', '%s参数_推理_%s.xlsx' % (scheme_type, str(uuid.uuid4())))
        file_path = upload_json2xlsx(filename, all_data)
        return file_path

"""
http://localhost:5000/xlsx2markdown
施工方案生成
"""
@bp.route('/v6/xlsx2markdown', methods=['POST'])
def app_xlsx2markdown():
    # params = request.args.to_dict()
    # 检查是否上传了文件
    if 'file' not in request.files:
        return jsonify({'msg': 'No file part', 'status': 400})
    file = request.files['file']

    # 检查文件名是否为空
    if file.filename == '':
        return jsonify({'msg': 'No selected file', 'status': 400})

    # 确保上传的是 Excel 文件
    if not file.filename.endswith(('.xls', '.xlsx')):
        return jsonify({'msg': 'File is not an Excel file', 'status': 400})

    # 使用 pandas 读取 Excel 文件，自动识别标题行
    df = pd.read_excel(file)

    # 检查是否有至少两列
    if df.shape[1] < 2:
        return jsonify({'msg': 'Excel file must contain at least two columns', 'status': 400})

    data = {}
    for index, row in df.iterrows():
        key = str(row[0])  # 第一列作为 key
        value = str(row[1]) if pd.notna(row[1]) else None  # 第二列作为 value

        # 如果 value 不为空，则添加到结果中
        if value:
            data[key] = value

    # 接收普通参数
    intention_data = extract_intention_data(request.form.get('intention_data', ''))
    scheme_type = intention_data.get('方案类型')
    if not scheme_type:
        # raise Exception('方案类型不能为空')
        return '方案类型不能为空'
    filename = request.form.get('filename', '%s施工方案_%s.md' % (scheme_type, str(uuid.uuid4())))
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
        res = upload_markdown(filename, tpl_content)
    return res

@bp.route('/v6/html_word', methods=['POST'])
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
        "draw": current_app.config.get('DRAW_IMAGE_SERVICE')
    }

    html_to_word(docx_path, html_data, img_dict)
    return f'/static/{docx_name}'

@bp.route('/tpl_config', methods=['GET'])
def app_tpl_config():
    params = request.args.to_dict()
    tpl_filename = params.get('tpl_filename', '带电跨越110kV牌林线专项施工方案.html')
    # file_contents = req_json.get("fileContents", [])

    tpl_content, key_map_origin_key, tpl_default_data, sankua_config = get_tpl_config(tpl_filename)

    # 默认值
    default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config if a.get('默认值')}

    # 提取config
    tiqu_config = {a.get('参数名称'): a.get('提取') for a in sankua_config if a.get('提取')}

    # 计算config
    jisuan_config = {a.get('参数名称'): a.get('计算') for a in sankua_config if a.get('计算')}

    # 推理config
    tuili_config = {a.get('参数名称'): (a.get('推理'), a.get('推理规则')) for a in sankua_config if a.get('推理')}

    # 绘图config
    huitu_config = {a.get('参数名称'): a.get('绘图') for a in sankua_config if a.get('绘图')}

    return {
        "default_data": default_data,
        "tiqu_config": tiqu_config,
        "jisuan_config": jisuan_config,
        "tuili_config": tuili_config,
        "huitu_config": huitu_config,
    }

@bp.route('/v6/tpl_config', methods=['POST'])
def v6_tpl_config():
    # params = request.args.to_dict()
    req_json = request.get_json()
    if req_json is None:
        raise Exception("请求参数不能为空")
    # data = req_json.get("data", {})
    intention_data = extract_intention_data(req_json.get("intention_data", ''))
    scheme_type = intention_data.get('方案类型')
    if not scheme_type:
        # raise Exception('方案类型不能为空')
        return 'intention_data.方案类型 不能为空'

    tpl_filename = f'{scheme_type}.html'
    config_filename = f'{scheme_type}.xlsx'
    tpl_path = Path(f'app/static/{tpl_filename}').resolve()
    # file_contents = [
    #     "跨越线路名称=测试跨越线路,跨越线路电压等级=测试跨越线路电压等级,封网宽度='8米',导线风偏值='2.2米',导线直径='10nm',被跨越线路停电及封网日期='2025年9月13日-2025年9月14日',被跨越线路停电及拆除绝缘网日期='2025年9月18日-2025年9月19日'"
    # ]
    config_types = ['提取', '推理', '计算', '绘图']
    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
        key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
        sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())

        configs = {}
        for ct in config_types:
            configs[ct] = len({a.get('参数名称'):a.get(ct) for a in sankua_config if a.get(ct)})
        configs['填空'] = len({a.get('参数名称'):a.get('默认值') for a in sankua_config if all(not a.get(key) for key in config_types)})
        configs['总参数'] = len(sankua_config)
        
        return jsonify(configs)

# 提取
# @bp.route('/tiqu_prompts', methods=['POST'])
# def app_tiqu_prompts():
#     # params = request.args.to_dict()
#     req_json = request.get_json()
#     if not isinstance(file_contents, dict):
#         raise Exception("请求参数不能为空")
#     file_contents = req_json.get("fileContents", [])
#     config = req_json.get("config", [])
#
#     prompts = tpl_tiqu_prompts(config, file_contents)
#     return prompts

# 生成提取xlsx
@bp.route('/tiqu_xlsx', methods=['POST'])
def app_tiqu_xlsx():
    req_json = request.get_json()
    if not isinstance(req_json, dict) or not req_json:
        raise Exception("请求参数不能为空")

    data = req_json.get("data", {})
    tiqu_config = req_json.get("tiqu_config", {})
    default_data = req_json.get("default_data", {})
    tiqu_res = req_json.get("tiqu_res", [])
    tiqu_res1 = [strs2dict(a) for a in tiqu_res]
    tiqu_data1, tiqu_data = dict_merge(*tiqu_res1)
    # tiqu_data1 = fmt_param_data(tiqu_data1, fmt_config)
    # tiqu_data = fmt_param_data(tiqu_data, fmt_config)

    # logger.info('tiqu_data =')
    # logger.info(json.dumps(tiqu_data, ensure_ascii=False, indent=4))
    filename = '参数_提取_%s.xlsx' % datetime.now().strftime("%Y%m%d_%H%M%S")
    all_data = {
        "填空": data,
        # "绘图": huitu_data,
        # "计算": jisuan_data,
        # "推理": tuili_data,
        "提取": tiqu_data,
        "默认": default_data,
    }
    file_path = upload_json2xlsx(filename, all_data)
    return file_path

@bp.route('/jisuan', methods=['POST'])
def app_jisuan():
    # params = request.args.to_dict()
    req_json = request.get_json()
    if not isinstance(req_json, dict):
        raise Exception("请求参数不能为空")
    data = req_json.get("data", {})
    config = req_json.get("config", {})
    jisuan_data = tpl_jisuan(config, data)
    return jisuan_data

@bp.route('/tuili_prompts', methods=['POST'])
def app_tuili_prompts():
    # params = request.args.to_dict()
    req_json = request.get_json()
    if not isinstance(req_json, dict):
        raise Exception("请求参数不能为空")
    # file_contents = req_json.get("fileContents", [])
    config = req_json.get('config', {})
    data = req_json.get('data', {})
    # 排除需要推理的数据
    data = {k:v for k,v in data.items() if k not in config}
    prompts = tpl_tuili_prompts(config, data)
    return prompts


@bp.route('/dict2xlsx', methods=['POST'])
def app_dict2xlsx():
    params = request.args.to_dict()
    req_json = request.get_json()
    if not isinstance(req_json, dict):
        raise Exception("请求参数不能为空")

    filename = params.get('filename', '参数_提取_%s.xlsx')
    if '%s' in filename:
        filename = filename % datetime.now().strftime("%Y%m%d_%H%M%S")
    # req_json = {
    #     "填空": tiankong_data,
    #     "绘图": huitu_data,
    #     "计算": jisuan_data,
    #     "推理": tuili_data,
    #     "提取": tiqu_data,
    #     "默认": default_data,
    # }
    file_path = upload_json2xlsx(filename, req_json)
    return file_path

@bp.route('/v6/yitu', methods=['POST'])
def v6_yitu():
    req_json = request.get_json()
    if not isinstance(req_json, dict):
        return json.dumps({ "result": "[v6_yitu] 请求参数不能为空" }, ensure_ascii=False, indent=4)
    query = req_json.get('query')
    if not query:
        return json.dumps({ "result": "[v6_yitu] query 请求参数不能为空" }, ensure_ascii=False, indent=4)
    if not isinstance(query, str):
        return json.dumps({ "result": "[v6_yitu] query 参数必须是字符串" }, ensure_ascii=False, indent=4)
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

@bp.route('/test/config', methods=['POST'])
def test_config():
    req_json = request.get_json()
    filename = req_json.get('filename', '跨高速.xlsx')
    config_type = req_json.get('config_type', '提取')
    filepath = Path(f'configs/{filename}').resolve()
    data = get_sankua_config(filepath)
    result = {a.get('参数名称'): a.get(config_type) for a in data if a.get(config_type)}
    result = json.dumps(result, ensure_ascii=False, indent=4)
    return Response(
        response=result,
        status=200,
        mimetype='application/json; charset=utf-8'
    )

@bp.route('/test/tpl', methods=['POST'])
def test_tpl():
    logger.info('test_tpl')
    req_json = request.get_json()
    tpl_type = req_json.get('tpl_type', '跨高速')
    col_type = req_json.get('col_type', '默认值')
    xlsx_name = f'{tpl_type}.xlsx'
    filepath = Path(f'configs/{xlsx_name}').resolve()
    data = get_sankua_config(filepath)
    default_data = {a.get('参数名称'): a.get(col_type) for a in data if a.get(col_type)}

    logger.info('word_to_html')
    out_dir = Path('app/static').resolve()
    docx_path = Path('templates', f'{tpl_type}.docx').resolve()
    html_path = Path(f'app/static/{tpl_type}.html').resolve()

    images_dir = Path('app/static/images/{tpl_type}').resolve()
    images_proxy = f'/static/images/{tpl_type}'
    os.makedirs(images_dir, exist_ok=True)
    if not os.path.exists(out_dir):
        os.makedirs(out_dir)
    # 处理docx文件
    time1 = time.time()
    # logger.info(images_dir)
    tpl_content = word_to_html(docx_path, images_dir, images_proxy)
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    default_data = {k: v for k, v in default_data.items() if k in key_map_origin_key}
    logger.info('insert_data')
    for k, v in default_data.items():
        # v = data.get(k, v)
        origin_keys = key_map_origin_key.get(k)
        for origin_key in origin_keys:
            tpl_content = tpl_content.replace(origin_key, str(v))
    # 将内容写入txt文件
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(tpl_content)
    logger.info("word_to_html 处理完成！", time.time() - time1)

    logger.info('html_to_word')
    images_dir = Path(f'app/static/images/{tpl_type}').resolve()
    img_dir = "/mnt/cloud_dist/data/"
    img_dict = {"static": images_dir, "draw": img_dir}
    out_docx_name = f'{tpl_type}_{str(uuid.uuid4())}.docx'
    out_docx_path = Path(f'app/static/{out_docx_name}').resolve()
    # 打开并读取HTML文件
    with open(html_path, 'r', encoding='utf-8') as file:
        content = file.read()
    logger.info(images_dir, img_dir)
    html_to_word(out_docx_path, content, img_dict)

    return f'/static/{out_docx_name}'

@bp.route('/v6/model', methods=['POST'])
def v6_model():
    req_json = request.get_json()
    user_content = req_json.get('user_content')
    system_content = req_json.get('system_content')
    # stream = req_json.get('stream', True)
    temperature = req_json.get('temperature', 0.7)

    # def generate():
    #     for chunk in process_request_model(user_content=user_content, system_content=system_content, temperature=temperature, err_services=[]):
    #         yield f"data: {json.dumps({'result': chunk}, ensure_ascii=False)}\n\n"
    # return Response(
    #     generate(),
    #     mimetype='text/event-stream',
    #     headers={
    #         'Cache-Control': 'no-cache',
    #         'Connection': 'keep-alive'
    #     }
    # )
    res = process_request_model(user_content=user_content, system_content=system_content, temperature=temperature)
    return res
    
    
# @bp.route('/v6/model', methods=['POST'])
# def v6_model():
#     req_json = request.get_json()
#     user_content = req_json.get('user_content')
#     system_content = req_json.get('system_content')
#     # stream = req_json.get('stream', True)
#     temperature = req_json.get('temperature', 0.7)

#     def generate():
#         for chunk in request_model(user_content, system_content, temperature):
#             yield f"data: {json.dumps({'result': chunk}, ensure_ascii=False)}\n\n"

#     return Response(
#         generate(),
#         mimetype='text/event-stream',
#         headers={
#             'Cache-Control': 'no-cache',
#             'Connection': 'keep-alive'
#         }
#     )
#     # res = request_model(user_content, system_content, temperature)
#     # return res
    
@bp.route('/tongyi/tiqu', methods=['POST'])
def tongyi_tiqu():
    scheme_type, data, file_contents = get_request_data(request)
    logger.info("通义平台文件内容",data)
    tpl_filename = f'{scheme_type}.html'
    config_filename = f'{scheme_type}.xlsx'
    tpl_path = Path(f'app/static/{tpl_filename}').resolve()
    # file_contents = [
    #     "跨越线路名称=测试跨越线路,跨越线路电压等级=测试跨越线路电压等级,封网宽度='8米',导线风偏值='2.2米',导线直径='10nm',被跨越线路停电及封网日期='2025年9月13日-2025年9月14日',被跨越线路停电及拆除绝缘网日期='2025年9月18日-2025年9月19日'"
    # ]
    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
        # qkData = query_knowledge('施工特点及难点')
        # content = qkData[0].get('content')

        key_map, all_data = tpl_tiqu(tpl_content, file_contents, data, config_filename, current_app.extensions["process_pool_extension"].process_pool)

        # return '![scene.jpg](https://img1.baidu.com/it/u=1097951435,212878480&fm=253&fmt=auto&app=138&f=JPEG?w=800&h=1428)'
        # return f'![{new_file_name}](/download/{new_file_name})'
        # with open('带电跨越110kV牌林线专项施工方案1.html', mode='w', encoding='utf-8') as f:
        #     f.write(tpl_content)
        # datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f'%s参数_提取_%s.xlsx' % (scheme_type, str(uuid.uuid4()))
        file_path = upload_json2xlsx(filename, all_data)
        return jsonify({ 'output': file_path })
    
@bp.route('/tongyi/tuili', methods=['POST'])
def tongyi_tuili():
    scheme_type, data, file_contents = get_request_data(request)

    tpl_filename = f'{scheme_type}.html'
    config_filename = f'{scheme_type}.xlsx'
    tpl_path = Path(f'app/static/{tpl_filename}').resolve()
    # file_contents = [
    #     "跨越线路名称=测试跨越线路,跨越线路电压等级=测试跨越线路电压等级,封网宽度='8米',导线风偏值='2.2米',导线直径='10nm',被跨越线路停电及封网日期='2025年9月13日-2025年9月14日',被跨越线路停电及拆除绝缘网日期='2025年9月18日-2025年9月19日'"
    # ]
    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
        # qkData = query_knowledge('施工特点及难点')
        # content = qkData[0].get('content')
        key_map, all_data = tpl_tuili(tpl_content, data, config_filename, current_app.extensions["process_pool_extension"].process_pool,scheme_type)
        # return '![scene.jpg](https://img1.baidu.com/it/u=1097951435,212878480&fm=253&fmt=auto&app=138&f=JPEG?w=800&h=1428)'
        # return f'![{new_file_name}](/download/{new_file_name})'
        # with open('带电跨越110kV牌林线专项施工方案1.html', mode='w', encoding='utf-8') as f:
        #     f.write(tpl_content)
        # datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f'%s参数_推理_%s.xlsx' % (scheme_type, str(uuid.uuid4()))
        file_path = upload_json2xlsx(filename, all_data)
        return jsonify({ 'output': file_path })

# status: pending, done, error
# message: 信息
# progress: 进度 10
@bp.route('/v7/tongyi/tiqu', methods=['POST'])
def tongyi_tiqu_v7():
    files, intention_data, scheme_type = get_request_data_v7(request)
    filename = f'%s参数_提取_%s.xlsx' % (scheme_type, str(uuid.uuid4()))
    app = current_app._get_current_object()

    def background_task():
        with app.app_context():
            try:
                opts = {
                    'scheme_type': scheme_type
                }
                data, file_infos = read_files_v7(files, progress_callback = lambda progress: RedisManager.set(filename, {'status': 'pending','progress':math.floor(progress * TIQU_MIN_PROCESS/100), 'message':'文件读取中...'}), opts=opts)
                
                # file_contents = [del_element(a) for a in file_contents]
                
                tpl_path = Path(f'app/static/{scheme_type}.html')
                with open(str(tpl_path), "r", encoding="utf-8") as f:
                    tpl_content = f.read()

                config_filename = f'{scheme_type}.xlsx'
                RedisManager.set(filename, {'status': 'pending', 'progress': TIQU_MIN_PROCESS, 'message': '参数提取中...'})
                key_map, all_data = tpl_tiqu_v7(tpl_content, file_infos, data, config_filename, current_app.extensions["process_pool_extension"].process_pool,filename)
                RedisManager.set(filename, {'status': 'pending','progress':TIQU_MAX_PROCESS, 'message':'生成文件中...'})
                file_path = upload_json2xlsx(filename, all_data)
                RedisManager.set(filename, {'status': 'done','progress':100, 'message':'提取完成'})
            except Exception as e:
                RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())
    RedisManager.set(filename, {'status': 'pending','progress':0, 'message':'文件读取中...'})

    executor.submit(background_task)
    return jsonify({'output': filename})

# 这个方法是本地测试方法
@bp.route('/v8/tongyi/tiqu', methods=['POST'])
def tongyi_tiqu_v8():
    files, intention_data, scheme_type = get_request_data_v7(request)
    filename = f'%s参数_提取_%s.xlsx' % (scheme_type, str(uuid.uuid4()))
    try:
        opts = {
            'scheme_type': scheme_type
        }
        data, file_infos = read_files_v7(files, progress_callback=lambda progress: RedisManager.set(filename, {
            'status': 'pending', 'progress': math.floor(progress * TIQU_MIN_PROCESS / 100),
            'message': '文件读取中...'}), opts=opts)

        # file_contents = [del_element(a) for a in file_contents]

        tpl_path = Path(f'app/static/{scheme_type}.html')
        with open(str(tpl_path), "r", encoding="utf-8") as f:
            tpl_content = f.read()

        config_filename = f'{scheme_type}.xlsx'
        RedisManager.set(filename,
                         {'status': 'pending', 'progress': TIQU_MIN_PROCESS, 'message': '参数提取中...'})
        key_map, all_data = tpl_tiqu_v7(tpl_content, file_infos, data, config_filename,
                                        current_app.extensions["process_pool_extension"].process_pool, filename)
        RedisManager.set(filename,
                         {'status': 'pending', 'progress': TIQU_MAX_PROCESS, 'message': '生成文件中...'})
        file_path = upload_json2xlsx(filename, all_data)
        RedisManager.set(filename, {'status': 'done', 'progress': 100, 'message': '提取完成'})
    except Exception as e:
        RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())

    RedisManager.set(filename, {'status': 'pending', 'progress': 0, 'message': '文件读取中...'})
    return "成功"


@bp.route('/v7/tongyi/tuili', methods=['POST'])
def tongyi_tuili_v7():
    files, intention_data, scheme_type = get_request_data_v7(request)
    filename = f'{scheme_type}参数_推理_{uuid.uuid4()}.xlsx'
    app = current_app._get_current_object()
    
    opts = {
        'scheme_type': scheme_type
    }

    def background_task():
        data, file_infos = read_files_v7(files, progress_callback=lambda progress: RedisManager.set(filename, {'status': 'pending', 'progress': math.floor(progress * TUILI_MIN_PROGRESS/ 100), 'message': '文件读取中...'}))
        RedisManager.set(filename, {'status': 'pending', 'progress': TUILI_MIN_PROGRESS, 'message': '参数推理中...'})
        with app.app_context():
            try:
                tpl_path = Path(f'app/static/{scheme_type}.html').resolve()
                with open(tpl_path, "r", encoding="utf-8") as f:
                    tpl_content = f.read()

                config_filename = f'{scheme_type}.xlsx'
                key_map, all_data = tpl_tuili_v7(
                    tpl_content,
                    data,
                    config_filename,
                    app.extensions["process_pool_extension"].process_pool,
                    scheme_type,
                    progress_callback=lambda data: RedisManager.set(filename, data)
                )

                RedisManager.set(filename, {'status': 'pending', 'progress': 90, 'message': '生成文件中...'})
                file_path = upload_json2xlsx(filename, all_data)
                RedisManager.set(filename, {'status': 'done', 'progress': 100, 'message': '参数推理完成...'})

            except Exception as e:
                RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())
    RedisManager.set(filename, {'status': 'pending', 'progress': 0, 'message': '文件读取中...'})
    executor.submit(background_task)
    return jsonify({'output': filename})


@bp.route('/v8/tongyi/tuili', methods=['POST'])
def tongyi_tuili_v8():
    files, intention_data, scheme_type = get_request_data_v7(request)
    filename = f'{scheme_type}参数_推理_{uuid.uuid4()}.xlsx'
    app = current_app._get_current_object()
    opts = {
        'scheme_type': scheme_type
    }
    data, file_infos = read_files_v7(files, progress_callback=lambda progress: RedisManager.set(filename, {
        'status': 'pending', 'progress': math.floor(progress * TUILI_MIN_PROGRESS / 100),
        'message': '文件读取中...'}))
    RedisManager.set(filename, {'status': 'pending', 'progress': TUILI_MIN_PROGRESS, 'message': '参数推理中...'})
    with app.app_context():
        try:
            tpl_path = Path(f'app/static/{scheme_type}.html').resolve()
            with open(tpl_path, "r", encoding="utf-8") as f:
                tpl_content = f.read()

            config_filename = f'{scheme_type}.xlsx'
            key_map, all_data = tpl_tuili_v7(
                tpl_content,
                data,
                config_filename,
                app.extensions["process_pool_extension"].process_pool,
                scheme_type,
                progress_callback=lambda data: RedisManager.set(filename, data)
            )

            RedisManager.set(filename, {'status': 'pending', 'progress': 90, 'message': '生成文件中...'})
            file_path = upload_json2xlsx(filename, all_data)
            RedisManager.set(filename, {'status': 'done', 'progress': 100, 'message': '参数推理完成...'})

        except Exception as e:
            RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())
    RedisManager.set(filename, {'status': 'pending', 'progress': 0, 'message': '文件读取中...'})
    return jsonify({'output': filename})


@bp.route('/v7/tongyi/progress', methods=['POST'])
def tongyi_process_v7():
    data = request.get_json()
    task_id = data.get('taskId') if data else None
    if not task_id:
        return jsonify({'status': 'error', 'message': '缺少 taskId 参数'}), 400

    task = RedisManager.get(task_id)
    if not task:
        return jsonify({'status': 'not_found', 'message': '任务不存在'}), 404

    return jsonify(task)


    
@bp.route('/tongyi/xlsx2markdown', methods=['POST'])
def tongyi_xlsx2markdown():
    scheme_type, data, file_contents = get_request_data(request)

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
        filename = f'%s施工方案_推理_%s.md' % (scheme_type, str(uuid.uuid4()))
        res = upload_markdown(filename, tpl_content)
    return jsonify({ 'output': res })

@bp.route('/tongyi/html_word', methods=['POST'])
def tongyi_html_word():
    scheme_type, data, file_contents = get_request_data(request, False)
    if not file_contents:
        raise Exception('files 上传文件不能为空')

    docx_name = '%s施工方案_%s.docx' % (scheme_type, str(uuid.uuid4()))
    docx_path = Path(f'app/static/{docx_name}').resolve()
    os.makedirs(os.path.dirname(docx_path), exist_ok=True)

    images_dir = Path(f'app/static/images/{scheme_type}').resolve()
    img_dict = {
        "static":images_dir,
        "draw": current_app.config.get('DRAW_IMAGE_SERVICE')
    }

    html_to_word(docx_path, file_contents[0], img_dict)
    result = f'/static/{docx_name}'
    return jsonify({ 'output': result })

@bp.route('/test/draw', methods=['POST'])
def test_draw():
    req_json = request.get_json()
    fn = req_json.get('fn')
    args = req_json.get('args')
    huitu_fn_data = bimports(bpath('app/utils/drawings.py'))
    try:
        res = huitu_fn_data.get(fn)(*args)
        return res
    except Exception as e:
        logger.info(e)
        return str(e)

# 测试计算书
@bp.route('/test/jisuanshu', methods=['POST'])
def test_jisuanshu():
    req_json = request.get_json()
    return jsonify({ 'data': [{ '计算书': json.dumps(req_json, ensure_ascii=False, indent=4) }] })
    
@bp.route('/test/upload', methods=['POST'])
def test_upload():
    # 获取普通字段
    username = request.form.get('username')
    description = request.form.get('description')

    # 获取上传的文件
    uploaded_file = request.files.get('file')

    if not uploaded_file:
        return {"error": "File is required"}, 400

    # 打印接收到的参数
    logger.info("Username:", username)
    logger.info("Description:", description)
    logger.info("Filename:", uploaded_file.filename)

    # 读取文件内容（如果是文本文件）
    try:
        content = uploaded_file.read().decode('utf-8')  # 读取并解码为字符串
        uploaded_file.seek(0)  # 如果后续还需要使用文件对象，记得重置指针
        logger.info("文件内容前50字：", content[:50])
    except Exception as e:
        return {"error": f"无法读取文件内容: {str(e)}"}, 400

    return {
        "message": "文件上传成功",
        "username": username,
        "description": description,
        "filename": uploaded_file.filename,
        "content_preview": content[:100]
    }

# 人工智能平台门户接口代理
@bp.route('/lmp-cloud-ias-server/<path:subpath>', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH'])
def proxy_request1(subpath):
    content_type = request.headers.get('Content-Type')
    on_url=lambda config: config.get('server')
    user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
    def on_parsed(data, files, json_data):
        if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
            question = json_data.get('text')
        else:
            question = next((a for a in json_data['messages'] if a.get('role') == 'user'), {}).get('content')
        message_data = {k: json_data.get(k) for k in ['appKey', 'agentId', 'agentVersion', 'sessionId', 'files'] if json_data.get(k)}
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
        return resp

# 人工智能平台千问接口代理
# http://25.215.212.21:80/xlm-gateway-jsvhhg/sfm-api-gateway/gateway/agent/api/clearSession
@bp.route('/xlm-gateway-jsvhhg/<path:subpath>', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH'])
def proxy_request2(subpath):
    on_url=lambda config: config.get('plantform_server')
    on_authorization=lambda config: config.get('plantform_authorization')
    user_id = request.cookies.get(current_app.config.get('LMP_CLOUD_IAS_SERVER_USER_ID_KEY'))
    resp = balance_proxy_request(user_id, request=request, subpath=subpath, on_url=on_url, on_authorization=on_authorization, timeout=3)
    return  resp

@bp.route('/test/bigmodel', methods=['POST'])
def test_bigmodel():
    url = 'https://open.bigmodel.cn/api/paas/v4/chat/completions'
    headers = {
        'Content-Type': 'application/json;charset=utf-8',
        'Authorization': 'Bearer f7dd8dccf4e341c5800a1c67c87ef4ae.hsRdEthggIoglvmh'
    }
    request_data = request.get_json()
    full_content = []
    def generate():
        with requests.request("POST", url=url, headers=headers, data=json.dumps(request_data), stream=True) as r:
            for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                if chunk:
                    yield chunk  # 直接转发给前端
                    
                    # 解析 data: 行，提取 content 字段
                    lines = chunk.strip().splitlines()
                    for line in lines:
                        if line.startswith("data:"):
                            index = line.find('{')
                            if index < -1:
                                continue
                            data_str = line[index:]
                            if data_str:
                                try:
                                    data = json.loads(data_str)
                                    # ['choices'][0]['delta']['content']
                                    content = data['choices'][0]['delta']['content']
                                    if content:
                                        full_content.append(content)
                                except json.JSONDecodeError:
                                    pass  # 忽略非 JSON 内容
        logger.info('full_content = %s' % "".join(full_content))
    return Response(generate(), mimetype="text/event-stream")

@bp.route('/test/text', methods=['POST'])
def test_text():
    # 获取原始二进制数据
    raw_data = request.data

    # 获取解码后的文本（自动使用请求头中的编码）
    # text_data = request.get_data(as_text=True)

    # 或者明确指定编码（如UTF-8）
    text_data_utf8 = raw_data.decode('utf-8')

    return jsonify(text_data_utf8)

@bp.route('/test/tiqu', methods=['POST'])
def test_tiqu():
    intention_data = request.args.get('intention_data')  # 假设有一个名为 textField 的文本字段
    if not isinstance(intention_data, str):
        raise Exception('intention_data 必须是字符串')

    intention_data = extract_intention_data(intention_data)
    scheme_type = intention_data.get('方案类型')
    # sleep(1200) 测试dify网关超时
    if not scheme_type:
        raise Exception('方案类型不能为空')

    # model = request.args.get('model')
    # url = request.args.get('url')
    # authorization = request.args.get('authorization')
    # temperature = gfloat(request.args.get('temperature', 0))
    user_content = request.data.decode('utf-8')
    match = re.search(r'(.*?【文本】：.*?\"\"\")(.*?)(\"\"\".*)', user_content, re.DOTALL)
    if not match:
        raise Exception('reg 未匹配')
    content = match.groups()[1]
    match1 = re.search(r'<\s*title.*?>(.*?)</\s*title\s*>', content, re.DOTALL)
    filename = match1.groups()[0] if match1 else 'test.html'
    file_path = Path(filename)
    filename = f'{file_path.stem}.html'
    
    # content = del_element(match.groups()[1])
    # contents = workflow_clip_contents.main([content]).get('result', [])
    # user_contents = [f'{match.groups()[0]}{a}{match.groups()[2]}' for a in contents]
    file_info = {
        'filename': filename,
        'content': content
    }

    config_filename = f'{scheme_type}.xlsx'
    tpl_path = Path(f'app/static/{scheme_type}.html').resolve()
    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()

    key_map, all_data = tpl_tiqu_v7(tpl_content, [file_info], {}, config_filename,
                         current_app.extensions["process_pool_extension"].process_pool, None)
    
    # tiqu_data = {k: v for k, v in merged_res.items() if k in tiqu_config}
    # loss_keys = {k: v for k, v in tiqu_config.items() if k not in merged_res}
    return jsonify(all_data.get('提取', {}))

# 将提示词完整打印出来
# 传入提示词，调用大模型惊醒提取测试
@bp.route('/test/tiqu_prompt', methods=['POST'])
def test_get_prompt():
    intention_data = request.form.get('intention_data')  # 假设有一个名为 textField 的文本字段
    if not isinstance(intention_data, str):
        raise Exception('intention_data 必须是字符串')
    intention_data = extract_intention_data(intention_data)
    scheme_type = intention_data.get('方案类型')
    
    file = request.files.get('file')
    if not file:
        raise Exception('请通过 form-data 上传文件')
    # 获取文件内容为 BytesIO 对象
    file_bytesio = BytesIO(file.read())
    # 重置文件指针位置（因为 read() 会移动指针到末尾）
    file_bytesio.seek(0)
    
    images_dir = Path(f'app/static/images/{scheme_type}')
    # 创建该目录及其所有不存在的父目录（包括祖父文件夹）
    images_dir.mkdir(parents=True, exist_ok=True)
    
    opts = {
        'scheme_type': scheme_type,
    }
    file_read_res = read_fmted_file((file.filename, file_bytesio, opts))
    content = file_read_res.get('content')
    # content = del_element(content)

    # cliped_contents = workflow_clip_contents.main([content]).get('result', [])

    config_filename = f'{scheme_type}.xlsx'
    tpl_path = Path(f'app/static/{scheme_type}.html').resolve()

    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())
    tiqu_config = {a.get('参数名称'): a.get('提取') for a in sankua_config if a.get('参数名称') and a.get('提取') }

    user_content = tiqu_prompt(content, tiqu_config)

    # user_content = user_content.replace('"', r"\"")
    # return jsonify(user_content)
    return user_content

@bp.route('/test/reg_find', methods=['POST'])
def test_reg_find():
    file = request.files.get('file')
    param_reg = request.form.get('param_reg')
    separator_reg = request.form.get('separator_reg')
    file_bytesio = BytesIO(file.read())
    file_bytesio.seek(0)
    file_read_res = read_fmted_file((file.filename, file_bytesio))
    
    content = file_read_res.get('content')
    if not separator_reg:
        return content
    
    lines = re.split(separator_reg, content)
    if not param_reg:
        return jsonify(lines)
    
    res = []
    for a in lines:
        all = re.findall(param_reg, a)
        if all:
            res.append({
                "findall": all,
                "line": a,
            })
    return jsonify(res)
    
@bp.route('/tongyi/parse-word', methods=['POST'])
def parse_word():
    files = request.json.get('files')
    parse_type = request.json.get('type')

    if parse_type is None:
        return jsonify({"error": "类型空"}), 400
    if not files or not isinstance(files, list):
        return jsonify({"error": "字段 'files' 必须为包含 URL/文件对象 的数组"}), 400

    source = files[0]

    try:
        filename, file_bytes = get_file_bytes(source)
        if not file_bytes:
            return jsonify({"error": "无法获取文件内容"}), 400

        if 'all' in parse_type:
            content = extract_text_from_docx(file_bytes)
            return jsonify({"result": content})

        if 'page' in parse_type or 'line' in parse_type:
            if not filename.endswith('.docx'):
                return jsonify({"error": f"{filename} 不是有效的 .docx 文件"}), 400

            with tempfile.TemporaryDirectory() as tmpdir:
                docx_path = os.path.join(tmpdir, filename)
                pdf_path = docx_path.replace(".docx", ".pdf")

                with open(docx_path, 'wb') as f:
                    f.write(file_bytes.read())
                    file_bytes.seek(0)

                # 转换 docx 为 pdf
                convertWord(docx_path, pdf_path)

                result_page = {}
                result_line = []

                with fitz.open(pdf_path) as doc:
                    for i, page in enumerate(doc, start=1):
                        lines = clean_text(page.get_text())

                        if 'page' in parse_type:
                            # 如果是第2页及以后，去掉首行（页眉）
                            page_lines = lines[1:] if i >= 2 else lines
                            result_page[f"page_{i}"] = {
                                "content": "\n".join(page_lines)
                            }

                        if 'line' in parse_type:
                            for j, line in enumerate(lines):
                                # 第 1 页保留首行，其余页跳过首行
                                if i == 1 and j == 0:
                                    result_line.append(f"【第{i}页】{line}")
                                else:
                                    result_line.append(line)

                if 'page' in parse_type:
                    return jsonify(
                       result_page
                    )
                else:
                    return jsonify(
                        result_line
                    )

        return jsonify({"error": "暂不支持的解析类型"}), 400

    except Exception as e:
        return jsonify({"filename": filename if 'filename' in locals() else 'unknown', "error": str(e)}), 500


def start_document_review_task(filename, files, intention_data):
    app_config = current_app.config.copy()  # 复制当前配置
    def run_task():
        filePath = None
        try:
            # Step 1: 参数提取中
            RedisManager.set(filename, {
                'status': 'pending',
                'progress': TIQU_MIN_PROCESS,
                'message': '审查中...'
            })

            filePath = save_file_to_static(files[0])
            _,text_sections = parse_word_file(filePath, "section")

            big_model_url = app_config.get('LMP_CLOUD_IAS_SERVER') + app_config.get(
                'LMP_CLOUD_IAS_MODEL_SUBPATH')
            big_model_headers = {
                'Content-Type': 'application/json;charset=utf-8',
                'Authorization': app_config.get('LMP_CLOUD_IAS_AUTHORIZATION')
            }

            def call_model_api(section_name, section_content):
                big_model_payload = {
                    "model": "SGGM-NLP-72B-1.3.4-R",
                    "messages": [
                        {"role": "system", "content": AI_CHECK_SYSTEM_PROMPT.replace("${startTime}",_)},
                        {"role": "user", "content": str(section_content)}
                    ],
                    "stream": "false",
                    "temperature": "0.1",
                    "top_p": "0.3",
                    "presence_penalty": "0"
                }
                logger.info(section_name + f"请求体总字符数: {len(json.dumps(big_model_payload))}")
                response = requests.post(big_model_url, headers=big_model_headers, json=big_model_payload, timeout=300)
                response.raise_for_status()
                return section_name, response.json()

            with ThreadPoolExecutor(max_workers=40) as executor:
                future_format = executor.submit(check_document_format_with_page, filePath)

                # 多个section模型并发请求
                futures_model = {
                    executor.submit(call_model_api, sec_name, sec_content): sec_name
                    for sec_name, sec_content in text_sections.items()
                }

                formatResultStr = future_format.result()
                formatResult = json.loads(formatResultStr)

                model_page_data = {}
                done_sections = 0
                total_sections = len(text_sections)

                for future in as_completed(futures_model):
                    try:
                        section_name, response_json = future.result()
                        logger.info(f"{section_name} 模型返回：", response_json)

                        raw_text = response_json.get("choices", [])[0].get("message", {}).get("content", "")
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

                        done_sections += 1
                        # 根据进度动态更新 Redis
                        current_progress = TIQU_MIN_PROCESS + int(
                            (done_sections / total_sections) * (TIQU_MAX_PROCESS - TIQU_MIN_PROCESS)
                        )
                        RedisManager.set(filename, {
                            'status': 'pending',
                            'progress': current_progress,
                            'message': f'模型审查中 {done_sections}/{total_sections}'
                        })
                    except Exception as e:
                        logger.info(f"[ERROR] Section {futures_model[future]} 调用失败: {e}")
                        continue

            # Step 2: 审查
            merged_result = {}
            all_pages = set(formatResult.keys()).union(model_page_data.keys())
            for page in all_pages:
                merged_result[page] = formatResult.get(page, []) + model_page_data.get(page, [])

            RedisManager.set(filename, {
                'status': 'pending',
                'progress': 90,
                'message': '审查中...'
            })

            # Step 3: 完成
            RedisManager.set(filename, {
                'status': 'done',
                'progress': 100,
                'message': '审查完成',
                'result': merged_result
            })

        except Exception as e:
            RedisManager.set(filename, {
                'status': 'error',
                'progress': 100,
                'message': str(e)
            })
        finally:
            if filePath and os.path.exists(filePath):
                os.remove(filePath)

    threading.Thread(target=run_task, daemon=True).start()


@bp.route('/tongyi/check', methods=['POST'])
def tongyi_check():
    req_json = request.get_json()
    # **创建新任务**
    files = req_json.get("files", [])
    if not files:
        return jsonify({"error": "filename 和 files 不能为空"}), 400
    intention_data = extract_intention_data(req_json.get("intention_data", ''))
    task_id = str(uuid.uuid4())

    # 初始化 Redis 状态
    RedisManager.set(task_id, {
        'status': 'pending',
        'progress': 0,
        'message': '任务已提交'
    })
    start_document_review_task(task_id, files, intention_data)
    return jsonify({'output': task_id})


# 优化后（增加重试和模型切换） 2025-8-6
@bp.route('/v7/tongyi/check', methods=['POST'])
def tongyi_check_v7():
    req_json = request.get_json(silent=True) or {}
    files = req_json.get("files", [])
    if not files:
        return jsonify({"error": "files 不能为空"}), 400

    intention_data = extract_intention_data(req_json.get("intention_data", ''))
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


# 核心任务入口（优化后）2025-08-05 #
def start_document_review_task_v7_sync(task_id: str, files: list[bytes], intention_data: dict):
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
            file_path = save_file_to_static(files[0])

            _ , text_blocks= parse_word_file(file_path, "section")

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
                    # 请求体
                    body = {
                        "model": model,
                        "messages": [
                            {
                                "role": "system",
                                "content": AI_CHECK_SYSTEM_PROMPT.replace("${startTime}", _)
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
                        "model": getattr(e, "model", None),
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
                os.remove(file_path)
                logger.info(f"[{task_id}] 临时文件已清理：{file_path}")
    # 以守护线程后台运行
    threading.Thread(target=run_task, daemon=True).start()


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
