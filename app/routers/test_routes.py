from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path
import re
import time

import uuid

from flask import Blueprint, Response, request, jsonify
import requests

from app.utils.baseUtil import bimports, bpath
from app.utils.bench_read_files import bench_read_file
from app.utils.docx2html import word_to_html
import logging

from app.utils.html2docx import html_to_word
from app.utils.sankuaUtil import tiqu_prompt
from app.utils.tplUtil import content2tpl_data, tpl_tiqu_v8
from app.utils.workflow_scripts import extract_intention_data, read_fmted_file
from configs.index import get_sankua_config
import concurrent.futures
from flask import current_app

from owl_common.descriptor.serializer import JsonSerializer

executor = concurrent.futures.ThreadPoolExecutor()

bp = Blueprint('shudianxian', __name__, url_prefix='/')

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)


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
    filename = match1.groups()[0] if match1 else 'shudianxian.html'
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

    key_map, all_data = tpl_tiqu_v8(tpl_content, [file_info], {}, config_filename,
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


# 测试计算书
@bp.route('/test/jisuanshu', methods=['POST'])
def test_jisuanshu():
    req_json = request.get_json()
    return jsonify({'data': [{'计算书': json.dumps(req_json, ensure_ascii=False, indent=4)}]})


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


@bp.route('/v7/test/readfile', methods=['POST'])
@JsonSerializer()
def test_bench_read_files():
    bench_read_file()
    return jsonify({'status': True})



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
