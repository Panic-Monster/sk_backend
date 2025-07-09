import math
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from io import BytesIO
import json
import os
from pathlib import Path
import re
import time

import fitz
from PIL import Image
from urllib.parse import urljoin
import uuid

from flask import Blueprint, Response, request, jsonify, current_app, stream_with_context
import pandas as pd
import requests
from app.extensions.process_pool_extension import process_request_model
from app.services.message_service import MessageService
from app.services.user_service import UserService
from app.utils.baseUtil import bimports, bpath, gfloat
from app.utils.docx2html import word_to_html
from app.utils.exceptions import handle_error
import logging

from app.utils.html2docx import html_to_word
from app.utils.jsonUtil import CustomJSONEncoder
from app.utils.parseWordUtil import extract_text_from_docx, clean_text, convertWord, parse_word_file, \
    AI_CHECK_SYSTEM_PROMPT
from app.utils.requestProxy import request_proxy
from app.utils.requestUtil import request_model
from app.utils.sankuaUtil import count_set, tiqu_prompt, yitu_worker, TIQU_MIN_PROCESS, TIQU_MAX_PROCESS
from app.utils.tplUtil import content2tpl_data, get_tpl_config, tpl_jisuan, tpl_tiqu, tpl_tuili, tpl_tuili_prompts, \
    tpl_tuili_v7, tpl_tiqu_v7, TUILI_MIN_PROGRESS
from app.utils.uploadUtil import upload_json2xlsx, upload_markdown
from app.utils.workflow_scripts import dict_merge, extract_intention_data, get_request_data, get_request_data_v7, \
    read_files_v7, strs2dict, get_file_bytes, save_file_to_static, read_fmted_file
from configs.index import get_sankua_config
from app.utils.verify import check_document_format_with_page
import concurrent.futures
from flask import current_app
from threading import Lock
import traceback
executor = concurrent.futures.ThreadPoolExecutor()
from app.utils.redisManager import RedisManager
bp = Blueprint('home', __name__, url_prefix='/')

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)

@bp.route('/', methods=['GET'])
@handle_error
def home():
    logger.info('home')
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
        print('[app_markdown] error')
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
                print('[save_plane_section_file] No such file or directory')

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

    # print('tiqu_data =')
    # print(json.dumps(tiqu_data, ensure_ascii=False, indent=4))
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
    print('test_tpl')
    req_json = request.get_json()
    tpl_type = req_json.get('tpl_type', '跨高速')
    col_type = req_json.get('col_type', '默认值')
    xlsx_name = f'{tpl_type}.xlsx'
    filepath = Path(f'configs/{xlsx_name}').resolve()
    data = get_sankua_config(filepath)
    default_data = {a.get('参数名称'): a.get(col_type) for a in data if a.get(col_type)}

    print('word_to_html')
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
    # print(images_dir)
    tpl_content = word_to_html(docx_path, images_dir, images_proxy)
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    default_data = {k: v for k, v in default_data.items() if k in key_map_origin_key}
    print('insert_data')
    for k, v in default_data.items():
        # v = data.get(k, v)
        origin_keys = key_map_origin_key.get(k)
        for origin_key in origin_keys:
            tpl_content = tpl_content.replace(origin_key, str(v))
    # 将内容写入txt文件
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(tpl_content)
    print("word_to_html 处理完成！", time.time() - time1)

    print('html_to_word')
    images_dir = Path(f'app/static/images/{tpl_type}').resolve()
    img_dir = "/mnt/cloud_dist/data/"
    img_dict = {"static": images_dir, "draw": img_dir}
    out_docx_name = f'{tpl_type}_{str(uuid.uuid4())}.docx'
    out_docx_path = Path(f'app/static/{out_docx_name}').resolve()
    # 打开并读取HTML文件
    with open(html_path, 'r', encoding='utf-8') as file:
        content = file.read()
    print(images_dir, img_dir)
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
    print("通义平台文件内容",data)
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
    # file_contents = [
    #     "跨越线路名称=测试跨越线路,跨越线路电压等级=测试跨越线路电压等级,封网宽度='8米',导线风偏值='2.2米',导线直径='10nm',被跨越线路停电及封网日期='2025年9月13日-2025年9月14日',被跨越线路停电及拆除绝缘网日期='2025年9月18日-2025年9月19日'"
    # ]

    def background_task():
        with app.app_context():
            try:
                data, file_contents = read_files_v7(files, progress_callback = lambda progress: RedisManager.set(filename, {'status': 'pending','progress':math.floor(progress * TIQU_MIN_PROCESS/100), 'message':'文件读取中...'}))
                tpl_path = Path(f'app/static/{scheme_type}.html').resolve()
                with open(tpl_path, "r", encoding="utf-8") as f:
                    tpl_content = f.read()

                config_filename = f'{scheme_type}.xlsx'
                RedisManager.set(filename, {'status': 'pending', 'progress': TIQU_MIN_PROCESS, 'message': '参数提取中...'})
                key_map, all_data = tpl_tiqu_v7(tpl_content, file_contents, data, config_filename,
                         current_app.extensions["process_pool_extension"].process_pool,filename)
                RedisManager.set(filename, {'status': 'pending','progress':TIQU_MAX_PROCESS, 'message':'生成文件中...'})
                file_path = upload_json2xlsx(filename, all_data)
                RedisManager.set(filename, {'status': 'done','progress':100, 'message':'提取完成'})
            except Exception as e:
                RedisManager.update(filename, status='error', message=str(e), trace=traceback.format_exc())
    RedisManager.set(filename, {'status': 'pending','progress':0, 'message':'文件读取中...'})

    executor.submit(background_task)
    return jsonify({'output': filename})

@bp.route('/v7/tongyi/tuili', methods=['POST'])
def tongyi_tuili_v7():
    files, intention_data, scheme_type = get_request_data_v7(request)
    filename = f'{scheme_type}参数_推理_{uuid.uuid4()}.xlsx'
    app = current_app._get_current_object()

    def background_task():
        data, file_contents = read_files_v7(files, progress_callback=lambda progress: RedisManager.set(filename, {'status': 'pending', 'progress': math.floor(progress * TUILI_MIN_PROGRESS/ 100), 'message': '文件读取中...'}))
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
        print(e)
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
    print("Username:", username)
    print("Description:", description)
    print("Filename:", uploaded_file.filename)

    # 读取文件内容（如果是文本文件）
    try:
        content = uploaded_file.read().decode('utf-8')  # 读取并解码为字符串
        uploaded_file.seek(0)  # 如果后续还需要使用文件对象，记得重置指针
        print("文件内容前50字：", content[:50])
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
def proxy_request(subpath):
    # 1. 构建目标URL（保留原始查询参数）
    query_string = request.query_string.decode('utf-8')
    target_url = urljoin(current_app.config.get('LMP_CLOUD_IAS_SERVER'), subpath) + (f"?{query_string}" if query_string else "")
    content_type = request.headers.get('Content-Type')
    if subpath == current_app.config.get('LMP_CLOUD_IAS_CHAT_SUBPATH'):
        if 'application/json' in content_type:
            stream = request.get_json().get('stream')
            body = request.get_json()
            question = None
            if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
                question = body.get('text')
            else:
                question = next((a for a in body['messages'] if a.get('role') == 'user'), {}).get('content')
            message_data = {k: body.get(k) for k in ['appKey', 'agentId', 'agentVersion', 'sessionId', 'files'] if body.get(k)}
            if stream:
                authorization = current_app.config.get('LMP_CLOUD_IAS_AUTHORIZATION')
                headers = {k: v for k, v in request.headers if k.lower() != 'host'}
                if authorization and 'Authorization' not in headers:
                    headers['Authorization'] = authorization
                json_data = request.get_json(silent=True) or {}
                # contents = []
                # def generate():
                #     # with requests.request("POST", url=url, headers=headers, data=json.dumps(request_data), stream=True) as r:
                #     with requests.request(
                #         method=request.method,
                #         url=target_url,
                #         headers=headers,
                #         json=json_data,
                #         # data=data,
                #         # files=files,
                #         cookies=request.cookies,
                #         stream=True,  # 关键：启用流式传输
                #         allow_redirects=False,
                #     ) as r:
                #         for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                #             if chunk:
                #                 yield chunk  # 直接转发给前端
                                
                #                 # 解析 data: 行，提取 content 字段
                #                 lines = chunk.strip().splitlines()
                #                 for line in lines:
                #                     if line.startswith("data:"):
                #                         index = line.find('{')
                #                         if index < 0:
                #                             continue
                #                         data_str = line[index:]
                #                         if data_str:
                #                             try:
                #                                 data = json.loads(data_str)
                #                                 # ['choices'][0]['delta']['content']
                #                                 content = None
                #                                 # print('data = %s' % json.dumps(data, ensure_ascii=False, indent=4))
                #                                 if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
                #                                     content = data['answer']
                #                                 else:
                #                                     content = data['choices'][0]['delta']['content']
                #                                 if content:
                #                                     contents.append(content)
                #                             except json.JSONDecodeError:
                #                                 pass  # 忽略非 JSON 内容
                #     full_content = "".join(contents)
                #     # print('full_content = %s' % full_content)
                #     data = {
                #         **message_data,
                #         'question': question,
                #         'answer': full_content,
                #     }
                #     MessageService.create(data)

                def generate():
                    contents = []  # 用于收集流式内容
                    try:
                        with requests.request(
                            method=request.method,
                            url=target_url,
                            headers=headers,
                            json=json_data,
                            cookies=request.cookies,
                            stream=True,
                            allow_redirects=False,
                        ) as r:
                            # 先处理流式响应
                            for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                                if chunk:
                                    yield chunk  # 直接转发给前端
                                    
                                    # 解析 data: 行，提取 content 字段
                                    lines = chunk.strip().splitlines()
                                    for line in lines:
                                        index = line.find('{')
                                        if index < 0:
                                            continue
                                        data_str = line[index:]
                                        if data_str:
                                            try:
                                                data = json.loads(data_str)
                                                content = None
                                                if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
                                                    content = data['answer']
                                                else:
                                                    content = data['choices'][0]['delta']['content']
                                                if content:
                                                    contents.append(content)
                                            except json.JSONDecodeError:
                                                pass  # 忽略非 JSON 内容
                            
                            # 流式传输完成后，保存消息
                            full_content = "".join(contents)
                            data = {
                                **message_data,
                                'question': question,
                                'answer': full_content,
                            }
                            MessageService.create(data)  # 创建消息记录
                            
                    except Exception as e:
                        # 处理异常情况
                        current_app.logger.error(f"Error during streaming: {str(e)}")
                        # 可以选择在这里也保存部分内容或错误信息
                        if contents:  # 如果有部分内容，尝试保存
                            try:
                                partial_content = "".join(contents)
                                data = {
                                    **message_data,
                                    'question': question,
                                    'answer': partial_content,
                                }
                                MessageService.create(data)
                            except Exception as inner_e:
                                current_app.logger.error(f"Error saving partial message: {str(inner_e)}")
                        raise  # 重新抛出异常
                
                return Response(
                    stream_with_context(generate()),
                    status=200,
                    # headers=response_headers,
                    content_type='text/event-stream'
                )
            else:
                res = request_proxy(request, target_url, current_app.config.get('LMP_CLOUD_IAS_AUTHORIZATION'))
                answer = None
                if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
                    answer = res.json['result']
                else:
                    answer = res.json['choices'][0]['message']['content']
                data = {
                    **message_data,
                    'question': question,
                    'answer': answer,
                }
                message = MessageService.create(data)
                return res
        else:
            raise Exception('[proxy_request] 不支持的请求类型 = %s' % content_type)
    else:
        res = request_proxy(request, target_url, current_app.config.get('LMP_CLOUD_IAS_AUTHORIZATION'))
        return res

# 人工智能平台千问接口代理
# http://25.215.212.21:80/xlm-gateway-jsvhhg/sfm-api-gateway/gateway/agent/api/clearSession
@bp.route('/xlm-gateway-jsvhhg/<path:subpath>', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH'])
def proxy_request1(subpath):
    # TODO: text/event-stream 返回会阻塞
    # 1. 构建目标URL（保留原始查询参数）
    query_string = request.query_string.decode('utf-8')
    target_url = urljoin(current_app.config.get('XLM_GATEWAY_JSVHHG_SERVICE'), subpath) + (f"?{query_string}" if query_string else "")
    
    res = request_proxy(request, target_url, current_app.config.get('XLM_GATEWAY_JSVHHG_AUTHORIZATION'))
    return res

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
        print('full_content = %s' % "".join(full_content))
    return Response(generate(), mimetype="text/event-stream")

# 将提示词完整打印出来
# 传入提示词，调用大模型惊醒提取测试
@bp.route('/test/tiqu_prompt', methods=['POST'])
def test_get_prompt():
    intention_data = request.form.get('intention_data')  # 假设有一个名为 textField 的文本字段
    if not isinstance(intention_data, str):
        raise Exception('intention_data 必须是字符串')
    file = request.files.get('file')
    # 获取文件内容为 BytesIO 对象
    file_bytesio = BytesIO(file.read())
    # 重置文件指针位置（因为 read() 会移动指针到末尾）
    file_bytesio.seek(0)
    file_read_res = read_fmted_file((file.filename, file_bytesio))
    content = file_read_res.get('content')

    intention_data = extract_intention_data(intention_data)
    scheme_type = intention_data.get('方案类型')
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

    model = request.args.get('model')
    url = request.args.get('url')
    authorization = request.args.get('authorization')
    temperature = gfloat(request.args.get('temperature', 0))
    user_content = request.data.decode('utf-8')
    res_content = request_model(url=url, model=model, user_content=user_content, temperature=temperature, authorization=authorization)
    res_dict = strs2dict(res_content)

    config_filename = f'{scheme_type}.xlsx'
    tpl_path = Path(f'app/static/{scheme_type}.html').resolve()
    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())
    tiqu_config = {a.get('参数名称'): a.get('提取') for a in sankua_config if a.get('参数名称') and a.get('提取') }
    tiqu_data = {k: v for k, v in res_dict.items() if k in tiqu_config}
    loss_keys = {k: v for k, v in tiqu_config.items() if k not in res_dict}
    return jsonify({ 'tiqu_data': tiqu_data, 'loss_keys': loss_keys })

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


@bp.route('/tongyi/check/test', methods=['POST'])
def tongyi_check_test():
    req_json = request.get_json()
    if req_json is None:
        raise Exception("请求参数不能为空")
    files = req_json.get("files", [])
    intention_data = extract_intention_data(req_json.get("intention_data", ''))
    scheme_type = intention_data.get('方案类型')
    filePath = save_file_to_static(files[0])

    text = parse_word_file(filePath, "page")
    print("文档解析效果", text)

    # 构建大模型请求数据
    headers = {
        "Authorization": "Bearer sk-8705f4338d454032a7b04beda4a9e7c5",
        "Content-Type": "application/json"
    }
    agentRequestBody = {
        "input": {"prompt": text},
        "parameters": {},
        "debug": {}
    }
    agentUrl = "https://dashscope.aliyuncs.com/api/v1/apps/ec81fe82eeb540bc8a452f592e36a212/completion"

    # 异步并行两个耗时操作
    with ThreadPoolExecutor(max_workers=2) as executor:
        future_format = executor.submit(check_document_format_with_page, filePath)
        future_model = executor.submit(requests.post, agentUrl, headers=headers, data=json.dumps(agentRequestBody))

        formatResultStr = future_format.result()
        formatResult=json.loads(formatResultStr)
        print("格式脚本检查效果", formatResult)

        response = future_model.result()
        response.raise_for_status()
        response_json = response.json()
        print("审查功能大模型返回", response_json)

    # 用完之后删除文件
    if os.path.exists(filePath):
        os.remove(filePath)

    try:
        # 提取 JSON
        raw_text = response_json.get("output", {}).get("text", "")
        match = re.search(r'```json\n(.*?)\n```', raw_text, re.DOTALL)
        if not match:
            raise ValueError("未找到合法的 JSON 内容")
        extracted_json_str = match.group(1)
        page_data = json.loads(extracted_json_str)
        print("模型审查返回数据", page_data)

        # 合并
        merged_result = {}
        all_pages = set(formatResult.keys()).union(page_data.keys())
        for page in all_pages:
            merged_result[page] = formatResult.get(page, []) + page_data.get(page, [])
        print("审查合并结果", merged_result)
        return jsonify(merged_result)

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route('/tongyi/check', methods=['POST'])
def tongyi_check():
    req_json = request.get_json()
    if req_json is None:
        raise Exception("请求参数不能为空")

    files = req_json.get("files", [])
    intention_data = extract_intention_data(req_json.get("intention_data", ''))
    scheme_type = intention_data.get('方案类型')

    file_path = save_file_to_static(files[0])
    try:
        # 先解析 word 文本
        text = parse_word_file(file_path, "page")
        print("文档解析效果", text)

        # 准备大模型参数
        big_model_url = current_app.config.get('LMP_CLOUD_IAS_SERVER') + current_app.config.get(
            'LMP_CLOUD_IAS_MODEL_SUBPATH')
        big_model_headers = {
            'Content-Type': 'application/json;charset=utf-8',
            'Authorization': current_app.config.get('LMP_CLOUD_IAS_AUTHORIZATION')
        }
        big_model_payload = {
            "model": "SGGM-NLP-72B-1.3.4-R",
            "messages": [
                {"role": "system", "content": AI_CHECK_SYSTEM_PROMPT},
                {"role": "user", "content": text}
            ],
            "stream": False,
            "temperature": "0.1",
            "top_p": "0.3",
            "presence_penalty": "0"
        }

        # 使用 ThreadPoolExecutor 并发执行两个耗时操作
        future_format = executor.submit(check_document_format_with_page, file_path)
        future_model = executor.submit(requests.post, big_model_url, headers=big_model_headers,
                                       data=json.dumps(big_model_payload))
        # 等待执行结果
        format_result_str = future_format.result()
        response = future_model.result()
        response.raise_for_status()
        response_json = response.json()

        print("格式脚本检查效果", format_result_str)
        print("审查功能大模型返回", response_json)

        format_result = json.loads(format_result_str)
        raw_text = response_json.get("choices", [])[0].get("message", {}).get("content", "")

        # 提取 JSON 内容
        match = re.search(r'```json\n(.*?)\n```', raw_text, re.DOTALL)
        if not match:
            raise ValueError("未找到合法的 JSON 内容")

        extracted_json_str = match.group(1)
        page_data = json.loads(extracted_json_str)
        print("模型审查格式化数据", page_data)

        # 合并 formatResult 和 page_data
        merged_result = {}
        all_pages = set(format_result.keys()).union(set(page_data.keys()))
        for page in all_pages:
            merged_result[page] = format_result.get(page, []) + page_data.get(page, [])
        print("审查合并结果", merged_result)

        return jsonify(merged_result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)
