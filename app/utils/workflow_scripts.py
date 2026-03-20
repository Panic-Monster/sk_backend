# 字符串提取json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
import math
from multiprocessing import Pool
import os
from pathlib import Path
import re
from collections import Counter
from datetime import datetime
import time

from flask import current_app
from openpyxl import load_workbook
import requests
import json

from typing import Any, BinaryIO, Union

from app.utils import workflow_clip_contents
from urllib.parse import unquote, urlparse

from app.utils.docx2htmlUtil import docx2html
from app.utils.path_util import get_static_dir

# FILE_HOST_PORT = '25.215.212.73:9000'
# FILE_HOST_PORT = 'localhost:5000'

'''
从字符串提取键值对转json
'''


def strs2dict(*arg1: tuple[str] | None) -> dict[str, list[str | int | float]]:
    result = {}
    if not isinstance(arg1, tuple):
        return result
    for item in arg1:
        if isinstance(item, str) and item.strip() != "" and item != "无":
            item = re.sub(r'[\s\n\t]+', '', item)
            # 使用正则表达式提取键值对
            # pattern = re.compile(r'"([^"]+)":\s*"?([^",}]+)"?')
            pattern = re.compile(r'"([\w\u4e00-\u9fa5]+)"\s*:\s*(")?([^",}]+)(")?')
            matches = pattern.findall(item)
            for match in matches:
                if match[2] != "无":
                    k, s, v, e = match
                    try:
                        v = v if s == '"' else float(v) if '.' in v else int(v)
                    except Exception as e:
                        print(e)
                        print('[strs2dict] item =', item)
                    if isinstance(result.get(k), list):
                        result[k].append(v)
                    else:
                        result[k] = [v]
    return result


def dect_merge_loop(result, key, value):
    if value == None:
        return None
    if isinstance(value, (str, int, float)):
        if isinstance(result.get(key), list):
            result[key].append(value)
        else:
            result[key] = [value]
    elif isinstance(value, (tuple, list)):
        for a in value:
            dect_merge_loop(result, key, a)
    elif isinstance(value, dict):
        for k, v in value.items():
            dect_merge_loop(result, k, v)
    else:
        print('[dect_merge_loop] error. 未知的参数类型 =', type(value), value)


# 参数合并逻辑
def dict_merge(*dict_data: tuple[dict]) -> dict:
    result = {}
    dect_merge_loop(result, None, dict_data)
    result = {k: sort_by_count_and_deduplicate(v) if v else None for k, v in result.items()}
    result1 = {k: v[0] if v else None for k, v in result.items()}
    return result1, result


# 根据数量排序并去重
def sort_by_count_and_deduplicate(lst):
    # 统计每个元素的出现次数
    count = Counter(lst)
    # 去重并按出现次数降序排序，再按原始顺序稳定排序（如果次数相同）
    unique_elements = sorted(set(lst), key=lambda x: (-count[x], lst.index(x)))
    return unique_elements


# 意图字符串转dict
def intention_str2dict(arg1: str):
    # arg1 = ' 方案类型 = 跨输电线路 电压等级 = ±800kV '
    if not isinstance(arg1, str):
        return {}
    all = re.findall(r'([\w\u4e00-\u9fa5]+)\s*[:=：]\s*([\w\u4e00-\u9fa5]+)', arg1)
    if not all:
        return {}
    result = {a[0]: a[1] for a in all}
    sorted_dict = {k: result[k] for k in sorted(result)}
    # print(result)
    return sorted_dict


# 提取意图参数
def extract_intention_data(arg1: str) -> dict:
    result = {}
    result['方案类型'] = extract_scheme_type(arg1)
    if result['方案类型'] == '跨输电线':
        result['电压等级'] = extract_voltage_level(arg1)
    return result


# 方案类型
def extract_scheme_type(text):
    config = {
        '跨铁路': ['铁路', '高铁'],
        '跨高速': ['高速', '公路'],
        '跨输电线': ['线'],
    }
    result = next((k for k, v in config.items() for a in v if a in text), None)
    return result


# 电压等级
def extract_voltage_level(text):
    """
    从文本中提取电压等级信息
    返回格式: 字符串 (如 "220kV"、"±800kV"、"35千伏") 或 None
    """
    # 匹配带±符号的直流电压（如±800kV）
    dc_pattern = r'[±＋-]\s*\d+\s*[kK千][V伏]'
    # 匹配常规交流电压（220kV、500千伏等）
    ac_pattern = r'\d+\s*[kK千]?\s*[V伏]'

    # 优先匹配直流电压
    match = re.search(dc_pattern, text)
    if not match:
        match = re.search(ac_pattern, text)

    if match:
        # 标准化输出格式
        voltage = match.group()
        # 去除空格
        voltage = re.sub(r'\s+', '', voltage)
        # 统一"千"和"k"
        voltage = voltage.replace('千', 'k').replace('K', 'k')
        # 确保V是大写
        voltage = voltage.replace('v', 'V').replace('伏', 'V')
        return voltage
    return None


def image_enable(g_opts: dict, contents, type):
    if not hasattr(g_opts, '_table_index') or not isinstance(g_opts['_table_index'], int):
        g_opts['_table_index'] = 0
    if '现场勘察记录' in contents[:-1]:
        g_opts['_table_index'] += 1
    if g_opts['_table_index'] > 0:
        if type == '<table>':
            return True
        elif type == '</table>':
            g_opts['_table_index'] -= 1
            return g_opts['_table_index'] > 0
        else:
            return False
    return False


def read_fmted_file(fmted_file):
    filename, file_bytes, opts = fmted_file
    print(f'[read_fmted_file] = {filename}, file_bytes = {file_bytes}')
    content = ''
    t = time.time()
    if not file_bytes:
        content = ''
    elif filename.endswith('.xlsx'):
        wb = load_workbook(file_bytes, data_only=True)
        content = ''
        for sheet in wb.sheetnames:
            ws = wb[sheet]
            content += '\n'.join(['\t'.join([str(cell.value) for cell in row]) for row in ws.iter_rows()])
    elif filename.endswith('.docx'):
        scheme_type = opts.get('scheme_type')
        images_dir = Path(f'app/static/images/{scheme_type}' if scheme_type else 'app/static/images')
        # 创建该目录及其所有不存在的父目录（包括祖父文件夹）
        images_dir.mkdir(parents=True, exist_ok=True)

        file_opts = {
            # 'style_enable': False,
            'image_enable': image_enable,
            # 'enable_elements': ['table', 'img', 'title'],
            # 'disable_elements': ['title'],
            'images_proxy': f'/static/images/{scheme_type}' if scheme_type else 'app/static/images',
            'images_dir': images_dir,
        }
        content = docx2html(file_bytes, filename=filename, opts=file_opts)
    elif filename.endswith('.md') or filename.endswith('.html'):
        content = file_bytes.getvalue().decode('utf-8')
    else:
        print(f'[read_fmted_file] = {filename} 不支持的文件类型')
    print(f'[read_fmted_file] = {filename} 。耗时：{time.time() - t} 秒')
    return {"filename": filename, "content": content}


def read_fmted_files(fmted_files):
    results = []
    t = time.time()
    with Pool(processes=1) as pool:
        results = pool.map(read_fmted_file, fmted_files)
    print(f'[read_fmted_files] 耗时 {time.time() - t} 秒')
    return results


def read_fmted_params_file(fmted_file):
    if not fmted_file:
        return {}
    filename, file_bytes, opts = fmted_file
    print('[read_fmted_params_file] = %s %s' % (filename, file_bytes))
    if not file_bytes:
        return {}
    wb = load_workbook(file_bytes, data_only=True)
    print(wb)
    ws = wb.active
    result = {}
    for row in ws.iter_rows(min_row=2):
        key = row[0].value
        value = row[1].value
        if key is not None:
            result[key] = value
    print(result)
    return result


def get_file_bytes(source):
    t = time.time()
    filename = None
    file_bytes = None
    print(f'[get_file_bytes] source = {source}')
    if hasattr(source, 'read'):  # 已经是文件对象
        if isinstance(source, BytesIO):
            return source
        file_bytes = BytesIO(source.read())
        source.seek(0)  # 重置文件指针
        filename = source.filename
    elif isinstance(source, dict) and isinstance(source.get('url'), str):
        url = source.get('url')
        # if url and not url.startswith('http'):
        #     url = 'http:' + url
        # 命名组：解决转义符号和数字相连变字符的问题
        # url = re.sub('(?P<protocol>https?://|ftp://)[^/]+', r'\g<protocol>%s' % FILE_HOST_PORT, url)

        if "http" not in url:
            url = "http:" + url
            url = re.sub(r"(public)//+", r"\1/", url)
        filename, file_bytes = fetch_large_file_to_bytesio(url)
        if isinstance(source.get('name'), str) and os.path.splitext(source.get('name'))[1]:
            filename = source.get('name')
    elif isinstance(source, (str, Path)):
        if str(source).startswith(('http://', 'https://')):  # 是URL
            # url = re.sub(r'(https?://|ftp://)[^/]+', rf'\1{FILE_HOST_PORT}', url)
            # 命名组：解决转义符号和数字相连变字符的问题
            # source = re.sub('(?P<protocol>https?://|ftp://)[^/]+', r'\g<protocol>%s' % FILE_HOST_PORT, source)
            filename, file_bytes = fetch_large_file_to_bytesio(source)
            # response = requests.get(str(source), timeout=10)
            # response.raise_for_status()
            # return BytesIO(response.content)
        else:
            # 是本地文件路径
            with open(source, 'rb') as f:
                filename = f.name
                file_bytes = BytesIO(f.read())
    else:
        # 将文件流读入内存
        file_bytes = BytesIO(source.read())
        filename = source.filename
    print(f'[get_file_bytes] = {filename} {file_bytes}。source = {source}。耗时：{time.time() - t} 秒')
    return filename, file_bytes


def get_filename_from_cd(content_disposition):
    """从 Content-Disposition 头中提取文件名"""
    if not content_disposition:
        return None

    # 查找 filename* 参数
    fname_star = re.search(r"filename\*=(UTF-8|utf-8)''([^;]+)", content_disposition)
    if fname_star:
        # 解码 URL 编码的文件名
        return unquote(fname_star.group(2))

    # 如果没有找到 filename*，则尝试查找 filename 参数
    fname = re.search(r'filename="([^"]+)"', content_disposition)
    if fname:
        return fname.group(1)

    # 作为最后的选择，尝试不带引号的 filename 参数
    fname = re.search(r'filename=([^;]+)', content_disposition)
    if fname:
        return fname.group(1).strip()

    return None


def get_filename_from_url(url):
    """从 URL 中提取文件名"""
    parsed_url = urlparse(url)
    return os.path.basename(parsed_url.path)


def fetch_large_file_to_bytesio(url, chunk_size=8192):
    try:
        if url.startswith('//'):
            url = 'http:' + url
        response = requests.get(url, stream=True)
        response.raise_for_status()  # 检查请求是否成功

        # 尝试从 Content-Disposition 获取文件名
        content_disposition = response.headers.get('content-disposition')
        filename = get_filename_from_cd(content_disposition)

        # 如果没有找到 Content-Disposition 或者没有文件名，则从 URL 获取
        if not filename:
            filename = get_filename_from_url(url)

        # 解码 URL 编码的文件名（如果有）
        filename = unquote(filename)

        print(f"Detected filename: {filename}")

        byte_stream = BytesIO()

        for chunk in response.iter_content(chunk_size=chunk_size):
            if chunk:  # 过滤掉保持活动连接的空块
                byte_stream.write(chunk)

        # 回到流的开头以便后续读取
        byte_stream.seek(0)
        return filename, byte_stream
    except Exception as e:
        print(f"[fetch_large_file_to_bytesio] Error fetching file: {e}")
        return None, None


def get_request_data(request, clip_content=True):
    req_json = request.get_json()
    # 获取文本字段
    intention_data = req_json.get('intention_data')  # 假设有一个名为 textField 的文本字段
    if not isinstance(intention_data, str):
        raise Exception('intention_data 必须是字符串')

    if 'files' not in req_json:
        raise Exception('No files part in the request')
    files = req_json.get('files')

    print('[get_request_data] files = %s' % json.dumps(files, ensure_ascii=False, indent=4))
    fmted_files = []
    # 并行处理远程文件
    if files:
        t = time.time()
        with ThreadPoolExecutor(max_workers=20) as executor:
            future_to_url = {executor.submit(get_file_bytes, url): url for url in files}
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    filename, file_bytes = future.result()
                    if file_bytes:
                        # file_bytes.seek(0)
                        fmted_files.append((filename, file_bytes, None))
                except Exception as e:
                    print(f"获取 {url} 失败: {str(e)}")
                    # 可以选择添加一个空的BytesIO或者跳过
                    # fmted_files.append(BytesIO())  # 或者直接跳过
        print(f'[get_request_data] 耗时 {time.time() - t} 秒')

    def is_param_file(file):
        try:
            wb = load_workbook(filename=file[1], read_only=True)
            sheet = wb.active
            first_cell = sheet.cell(row=1, column=1).value
            if first_cell is None:
                print("参数文件识别", "false")
                return False
            print("参数文件识别", str(first_cell).strip().replace(" ", "") in ['参数名称'])
            return str(first_cell).strip().replace(" ", "") in ['参数名称']
        except Exception as e:
            print("检测是否是参数文件时出错：", e)
            return False

    # 分离参数文件和其他文件
    param_file = None
    other_files = []

    for file in fmted_files:
        filename = file[0]
        ext = filename.rsplit('.', 1)[-1].lower()
        if ext == 'xlsx':
            if is_param_file(file):
                param_file = file
                continue
        other_files.append(file)

    file_infos = read_fmted_files(other_files)
    if clip_content:
        file_contents_res = workflow_clip_contents.main([a.get('content') for a in file_infos])
        file_contents = file_contents_res.get('result')
    else:
        file_contents = [a.get('content') for a in file_infos]
    data = read_fmted_params_file(param_file)

    intention_data = extract_intention_data(intention_data)
    scheme_type = intention_data.get('方案类型')
    # sleep(1200) 测试dify网关超时
    if not scheme_type:
        raise Exception('方案类型不能为空')
    return scheme_type, data, file_contents


# def get_request_data_v7(request):
#     req_json = request.get_json()
#     # 获取文本字段
#     intention_data = req_json.get('intention_data')  # 假设有一个名为 textField 的文本字段
#     if not isinstance(intention_data, str):
#         raise Exception('intention_data 必须是字符串')
#
#     if 'files' not in req_json:
#         raise Exception('No files part in the request')
#     files = req_json.get('files')
#     print('[get_request_data] files = %s' % json.dumps(files, ensure_ascii=False, indent=4))
#
#     intention_data = extract_intention_data(intention_data)
#     scheme_type = intention_data.get('方案类型')
#     # sleep(1200) 测试dify网关超时
#     if not scheme_type:
#         raise Exception('方案类型不能为空')
#
#     # 4) 用 files 构造 metadata（替代原来从 req_json["metadata"] 获取）
#     metadata = _build_files_info_from_files(files)
#
#     return files, intention_data, scheme_type,metadata
#
# def _build_files_info_from_files(files) -> dict:
#     """
#     将 request.json 里的 files 转为：
#     {
#         "filesInfo": [
#             {"fileUrl": ..., "originalName": ..., "storedName": ...},
#             ...
#         ]
#     }
#     其中 storedName = desc（若 desc 无后缀，则从 url/name 猜出扩展名补上）
#     """
#     # 兼容：files 可能是单个 dict，也可能是 list[dict]
#     if isinstance(files, dict):
#         items = [files]
#     elif isinstance(files, list):
#         items = files
#     else:
#         raise Exception("files 字段格式必须为对象或数组")
#
#     files_info = []
#     for it in items:
#         if isinstance(it,str):
#             break
#         url = it.get("url") or ""
#         name = it.get("name") or ""
#         desc = it.get("desc") or ""  # 也就是 storedName 的主体
#         # 拿扩展名
#         ext = _guess_ext_from_url_or_name(url, name)
#         # desc 可能已经带后缀；如果没有就补上
#         stored = desc
#         if ext and not stored.lower().endswith(ext.lower()):
#             stored = f"{stored}{ext}"
#
#         files_info.append({
#             "fileUrl": url,           # 原样放入即可
#             "originalName": name,     # 显示名
#             "storedName": stored,     # desc + 扩展名
#         })
#
#     return {"filesInfo": files_info}
#
# def _guess_ext_from_url_or_name(url: str | None, name: str | None) -> str:
#     """
#     从 url 或 原始文件名中猜测扩展名，返回形如 '.docx' 或 ''（找不到）
#     """
#     # 先从 URL 的路径部分拿扩展名（忽略查询串）
#     if url:
#         try:
#             path = urlparse(url).path or ""
#             # 处理可能的双斜杠协议相对 URL：//domain/path/file.docx
#             if not path:
#                 # 协议相对时，urlparse 也能拿到 path，这里只是兜底
#                 path = url.split('?', 1)[0]
#             else:
#                 path = path.split('?', 1)[0]
#             ext = os.path.splitext(Path(path).name)[1]
#             if ext:
#                 return ext
#         except Exception:
#             pass
#
#     # 再从原始文件名猜
#     if name:
#         ext = os.path.splitext(name)[1]
#         if ext:
#             return ext
#
#     return ""  # 都没有就返回空


# ========== 工具方法 ==========

def _basename_no_ext(filename: str | None) -> str:
    """去后缀的纯文件名（安全处理 None / 空串）"""
    if not filename:
        return ""
    base = os.path.basename(filename)
    return os.path.splitext(base)[0].strip()


def _guess_ext_from_url_or_name(url: str, name: str) -> str:
    """
    从 url 或 name 猜扩展名（包含点，如 .docx）。若都无扩展名，返回空串。
    优先从 url 取，其次从 name 取。
    """

    def pick(path: str) -> str:
        if not path:
            return ""
        _, ext = os.path.splitext(path)
        return ext or ""

    ext = pick(url)
    if not ext:
        ext = pick(name)
    return ext


def _normalize_files(files: Any) -> list[dict[str, Any]]:
    """
    兼容 files 为 dict 或 list[dict]；并确保元素为 dict。
    """
    if isinstance(files, dict):
        return [files]
    if isinstance(files, list):
        return [x for x in files if isinstance(x, dict)]
    raise Exception("files 字段格式必须为对象或数组")


def _rewrite_file_names_with_metadata(files: list[dict[str, Any]],
                                      meta_files_info: list[dict[str, Any]]) -> None:
    """
    用 metadata.filesInfo[*] 的 storedName 去掉后缀 与 files[*].desc 对比：
    - 若匹配：将该 file 的 name 替换为对应的 originalName
    - 若不匹配：保持原样
    对比规则：先精确匹配；若不命中，再尝试不区分大小写匹配。
    """
    # 1) 构建映射：key = storedName 去后缀；val = originalName
    stored_base_to_original: dict[str, str] = {}
    stored_base_to_original_lower: dict[str, str] = {}

    for item in meta_files_info or []:
        stored_name = (item.get("storedName") or "").strip()
        original_name = (item.get("originalName") or "").strip()
        if not stored_name or not original_name:
            continue
        key = _basename_no_ext(stored_name)
        if key:
            stored_base_to_original[key] = original_name
            stored_base_to_original_lower[key.lower()] = original_name

    if not stored_base_to_original:
        return

    # 2) 遍历 files，尝试匹配 desc
    for f in files:
        desc = (f.get("desc") or "").strip()
        if not desc:
            continue

        # 精确匹配
        new_name = stored_base_to_original.get(desc)
        if not new_name:
            # 不区分大小写匹配（兜底）
            new_name = stored_base_to_original_lower.get(desc.lower())

        if new_name:
            f["name"] = new_name  # 命中则替换


def _build_files_info_from_files(files: list[dict[str, Any]]) -> dict[str, Any]:
    """
    将 files 转为:
    {
        "filesInfo": [
            {"fileUrl": ..., "originalName": ..., "storedName": ...},
            ...
        ]
    }
    其中 storedName = desc（若 desc 无后缀，则从 url/name 猜扩展名补上）
    """
    files_info: list[dict[str, Any]] = []
    for it in files:
        url = it.get("url") or ""
        name = it.get("name") or ""  # originalName
        desc = it.get("desc") or ""

        # 拿扩展名
        ext = _guess_ext_from_url_or_name(url, name)

        # desc 后缀；若没有则补上
        stored = desc
        if ext and not stored.lower().endswith(ext.lower()):
            stored = f"{stored}{ext}"

        files_info.append({
            "fileUrl": url,
            "originalName": name,  # 使用修正后的 name 作为 originalName
            "storedName": stored,
        })

    return {"filesInfo": files_info}


# ========== 主入口 ==========
def get_request_data_v7(request):
    """
    返回：files, intention_data, scheme_type, metadata
    - files: 已根据 metadata.filesInfo 修正 name 的文件列表
    - intention_data: 意图数据（字典）
    - scheme_type: intention_data['方案类型']
    - metadata: 由修正后的 files 重新构造出的 {"filesInfo": [...]} 结构
    """
    req_json = request.get_json(force=True, silent=False)

    # 1) intention_data 校验/解析
    intention_raw = req_json.get('intention_data')
    if not isinstance(intention_raw, (str, dict)):
        raise Exception('intention_data 必须是字符串或对象')

    intention_data = extract_intention_data(intention_raw)
    scheme_type = intention_data.get('方案类型')
    if not scheme_type:
        raise Exception('方案类型不能为空')

    # 2) files 读取与归一化
    if 'files' not in req_json:
        raise Exception('No files part in the request')
    files_input = req_json.get('files')
    print('[get_request_data] files = %s' % json.dumps(files_input, ensure_ascii=False, indent=4))
    files = _normalize_files(files_input)

    # 3) 读入 metadata.filesInfo，用于用 storedName(去后缀) 匹配 desc 并改写 files[*].name
    meta_files_info: list[dict[str, Any]] = []
    metadata_in = req_json.get('metadata') or {}
    if isinstance(metadata_in, dict):
        mfi = metadata_in.get('filesInfo')
        if isinstance(mfi, list):
            meta_files_info = mfi

    # 3.1) 名称修正
    _rewrite_file_names_with_metadata(files, meta_files_info)

    # 4) 调试输出
    try:
        print('[get_request_data_v7] files(after rewrite) = %s' %
              json.dumps(files, ensure_ascii=False, indent=4))
    except Exception:
        pass

    # 5) 用“修正后的 files”构造 metadata
    metadata = _build_files_info_from_files(files)

    return files, intention_data, scheme_type, metadata


def _get_profile_prefix() -> str:
    """
    获取用于拼接访问路径的前缀：
    优先读 Flask 配置的 OWLConfig.profile，其次 owl.profile，最后环境变量。
    仅去掉末尾多余的 "/"，不做其它处理。
    """
    from owl_common.config import OWLConfig
    prefix = OWLConfig.profile
    return str(prefix).rstrip('/')


def _join_prefix(prefix: str, url_path: str) -> str:
    """
    将相对 url（如 /profile/2025/.../a.docx）与前缀拼接。
    - 若 url 已是 http/https/file/ftp 开头的绝对路径，则原样返回。
    - 否则用 prefix + url 拼接（确保只有一个斜杠连接）。
    """
    if not url_path:
        return url_path
    low = url_path.lower()
    if low.startswith(('http://', 'https://', 'file://', 'ftp://')):
        return url_path
    if not prefix:
        # 无前缀则保证以 "/" 开头
        return url_path if url_path.startswith('/') else '/' + url_path
    return f"{prefix}{url_path if url_path.startswith('/') else '/' + url_path}"


def get_request_data_v8(request, is_check=False):
    """
    返回: files, intention_data, scheme_type, metadata
    规则（v8：
    1) 只信 metadata.filesInfo 作为文件清单的来源；
    2) files 与 metadata['filesInfo'] 保持同一对象引用（不做拷贝/转换）；
    3) 就地将每个文件项的 url 用 OWLConfig.profile 作为前缀拼接为可访问地址；
    4) intention_data 允许字符串或对象；scheme_type = intention_data['方案类型']，必须存在。
    """
    req_json: Dict[str, Any] = request.get_json(force=True, silent=False) or {}
    intention_data = ""
    scheme_type = ""
    if not is_check:
        # 1) 解析 intention_data / scheme_type
        intention_raw = req_json.get('intention_data')
        if not isinstance(intention_raw, (str, dict)):
            raise Exception('intention_data 必须是字符串或对象')

        intention_data = extract_intention_data(intention_raw)
        scheme_type = intention_data.get('方案类型')
        if not scheme_type:
            raise Exception('方案类型不能为空')
    print(56666666666)
    print(req_json)
    # 2) 读取 metadata.filesInfo（v8 唯一来源）
    metadata_in = req_json.get('metadata') or {}
    files_info: List[Dict[str, Any]] = []
    if isinstance(metadata_in, dict) and isinstance(metadata_in.get('filesInfo'), list):
        files_info = metadata_in['filesInfo']
    else:
        # 保持类型一致
        files_info = []

    # 3) 原位拼接 url 前缀（不做结构转换）
    prefix = _get_profile_prefix()
    for item in files_info:
        try:
            old_url = item.get('url', '')
            item['url'] = _join_prefix(prefix, old_url)
        except Exception:
            # 保底：出错不影响其它项
            pass

    # 4) files 与 metadata 保持一致（同一引用）
    files = files_info
    metadata = {'filesInfo': files_info}
    print(7777777777777)
    print(metadata)
    # 安全打印
    try:
        # logging.info('[get_request_data_v8] files =', json.dumps(files, ensure_ascii=False, indent=2))
        logging.info('[get_request_data_v8] files = %s',
                     json.dumps(files, ensure_ascii=False, indent=2))
    except Exception:
        pass

    return files, intention_data, scheme_type, metadata


def read_files_v7(files, progress_callback=None, opts={}):
    data = {}
    file_infos = {}
    try:
        fmted_files = []
        index = 0
        # 并行处理远程文件
        if files:
            t = time.time()
            with ThreadPoolExecutor(max_workers=20) as executor:
                future_to_url = {executor.submit(get_file_bytes, url): url for url in files}
                for future in as_completed(future_to_url):
                    url = future_to_url[future]
                    try:
                        filename, file_bytes = future.result()
                        if file_bytes:
                            # file_bytes.seek(0)
                            fmted_files.append((filename, file_bytes, opts))
                    except Exception as e:
                        print(f"获取 {url} 失败: {str(e)}")
                        # 可以选择添加一个空的BytesIO或者跳过
                        # fmted_files.append(BytesIO())  # 或者直接跳过
                    if progress_callback:
                        index += 1
                        progress_callback(math.floor(index / len(files) * 100))
            print(f'[read_files_v7] 耗时 {time.time() - t} 秒')

        def is_param_file(file):
            try:
                wb = load_workbook(filename=file[1], read_only=True)
                sheet = wb.active
                first_cell = sheet.cell(row=1, column=1).value
                if first_cell is None:
                    print("参数文件识别", "false")
                    return False
                print("参数文件识别", str(first_cell).strip().replace(" ", "") in ['参数名称'])
                return str(first_cell).strip().replace(" ", "") in ['参数名称']
            except Exception as e:
                print("检测是否是参数文件时出错：", e)
                return False

        # 分离参数文件和其他文件
        param_file = None
        other_files = []

        for file in fmted_files:
            filename = file[0]
            ext = filename.rsplit('.', 1)[-1].lower()
            if ext == 'xlsx':
                if is_param_file(file):
                    param_file = file
                    continue
            other_files.append(file)

        file_infos = read_fmted_files(other_files)
        # file_contents = [a.get('content') for a in file_infos]
        data = read_fmted_params_file(param_file)
        if progress_callback:
            progress_callback(100)
    except Exception as e:
        print(f"[read_files_v7] 处理文件时出错： {e}")

    return data, file_infos


SrcType = Union[str, Path, bytes, BinaryIO, tuple[str, str], dict, list[Any]]


def read_param_kv_xlsx(src: SrcType, sheet_name: str | None = None) -> dict[str, Any]:
    """
    读取 xlsx 参数表（首列=key，第二列=value，第一行表头），返回 dict。
    支持的 src：
      - 路径: str / Path
      - 二元组/列表: (name, path) 或 [name, path]
      - bytes / 文件对象
      - dict: v8 filesInfo 项（支持 {"url": "...", "rawBytes": b"..."}）
      - list: 自动从列表里挑选第一个像 xlsx 的项（dict/tuple/list/str）
    """

    def _looks_xlsx_name(name: str) -> bool:
        return str(name).lower().endswith((".xlsx", ".xlsm", ".xltx", ".xltm"))

    def _from_mapping(m: dict) -> Tuple[str | None, BinaryIO | None]:
        if m.get("rawBytes") is not None:
            return None, BytesIO(m["rawBytes"])
        if m.get("url"):
            return str(m["url"]), None
        if m.get("path"):
            return str(m["path"]), None
        return None, None

    def _pick_from_list(lst: List[Any]) -> Any:
        # 优先找明显是 xlsx 的
        for it in lst:
            if isinstance(it, dict):
                n = it.get("name") or it.get("url") or ""
                e = it.get("ext") or ""
                t = it.get("type") or ""
                if _looks_xlsx_name(n) or str(e).lower() in {"xlsx", "xlsm", "xltx", "xltm"} or "spreadsheet" in str(
                        t).lower():
                    return it
            elif isinstance(it, (tuple, list)) and len(it) >= 2 and _looks_xlsx_name(str(it[1])):
                return it
            elif isinstance(it, (str, Path)) and _looks_xlsx_name(str(it)):
                return it
        # 找不到就返回第一个
        return lst[0] if lst else None

    path: str | None = None
    fo: BinaryIO | None = None

    # 统一入口解析
    if isinstance(src, list):
        picked = _pick_from_list(src)
        if picked is None:
            raise TypeError("列表为空，无法找到可用的 xlsx 来源")
        src = picked  # 递归走后续分支

    if isinstance(src, (str, Path)):
        path = str(src)
    elif isinstance(src, bytes):
        fo = BytesIO(src)
    elif isinstance(src, tuple) and len(src) >= 2:
        path = str(src[1])
    elif hasattr(src, "read"):  # 文件对象
        fo = src  # type: ignore
    elif isinstance(src, dict):
        p, f = _from_mapping(src)
        path, fo = p, f
        if path is None and fo is None:
            raise TypeError("dict 需要包含 'url'/'path' 或 'rawBytes'")
    else:
        raise TypeError(f"不支持的src类型: {type(src)}")

    # file:// 前缀处理
    if isinstance(path, str) and path.lower().startswith("file://"):
        path = path[7:]

    wb = load_workbook(filename=(fo or path), read_only=True, data_only=True)
    try:
        ws = wb[sheet_name] if sheet_name else wb.active

        rows = ws.iter_rows(values_only=True)
        try:
            next(rows)  # 丢弃表头
        except StopIteration:
            return {}

        def _norm_key(k: Any) -> str:
            return str(k).replace("\u3000", " ").strip()

        kv: Dict[str, Any] = {}
        for row in rows:
            if not row:
                continue
            key = row[0] if len(row) >= 1 else None
            if key is None:
                continue
            k = _norm_key(key)
            if not k:
                continue
            val = row[1] if len(row) >= 2 else None
            if isinstance(val, str):
                val = val.strip()
            kv[k] = val  # 重名 key 以最后一次为准
        return kv
    finally:
        wb.close()


# ==== v8 惰性全局池 + 预热 + 仅主进程创建 ====
V8_WORKER_PIDS = set()


# 放在 v8 区域任意顶层位置（与 _v8_read_fmted_file_from_path 同级）
def _v8_whoami_pid() -> int:
    import os
    return os.getpid()


def v8_refresh_worker_pids() -> None:
    """在父进程里调用：向解析池派发小任务，收集各 worker 的 PID 并缓存到 V8_WORKER_PIDS。"""
    if _V8_STATE.parse_pool is None:
        return
    try:
        futs = [_V8_STATE.parse_pool.submit(_v8_whoami_pid) for _ in range(V8_PARSE_PROCS)]
        pids = {f.result(timeout=5) for f in futs}
        if pids:
            V8_WORKER_PIDS.clear()
            V8_WORKER_PIDS.update(sorted(pids))
    except Exception:
        # 调试工具，失败忽略
        pass


import time
import tempfile
import threading
import multiprocessing as mp
from multiprocessing import current_process
from io import BytesIO
from typing import Any, Dict, Iterable, List, Optional, Tuple

from concurrent.futures import (
    ThreadPoolExecutor,
    ProcessPoolExecutor,
    Future,
    as_completed,
)

# ---------- 参数 ----------
# 下载线程数（下载文件的线程池大小）
V8_DOWNLOAD_THREADS: int = int(os.getenv("READ_FILES_DOWNLOAD_THREADS", "8"))
# 解析进程数（解析文件的进程池大小）注意：如果是多核 CPU，建议设置为 CPU 核心数的
V8_PARSE_PROCS_ENV: int = int(os.getenv("READ_FILES_PARSE_PROCS", str(min(os.cpu_count() or 2, 4))))
# 解析进程数（解析文件的进程池大小），至少为 1
V8_PARSE_PROCS: int = max(1, V8_PARSE_PROCS_ENV)
# 解析队列倍率（背压倍率），用于控制解析任务的并发度 例如：设置为 2 时，表示每个解析进程最多处理
V8_QUEUE_MULT: int = int(os.getenv("READ_FILES_PARSE_QUEUE_MULT", "2"))  # 背压倍率
# 每次请求读取的文件数上限（0 表示不限） # 0 不限；>0 单请求提交上限
V8_PER_REQUEST_MAX: int = int(os.getenv("READ_FILES_PER_REQUEST_MAX", "0"))
# 是否开启日志输出
V8_LOG: bool = os.getenv("READ_FILES_V8_LOG", "1") == "1"


# ---------- 状态池 ----------
class _V8State:
    dl_pool: Optional[ThreadPoolExecutor] = None
    mp_ctx: Optional[mp.context.BaseContext] = None
    parse_pool: Optional[ProcessPoolExecutor] = None
    parse_gate: Optional[threading.Semaphore] = None


_V8_STATE = _V8State()


def _v8_pool_init() -> None:
    """子进程预热：导入重库，降低首任务抖动。"""
    try:
        import docx  # noqa: F401
    except Exception:
        pass
    try:
        from openpyxl import load_workbook  # noqa: F401
    except Exception:
        pass
    try:
        import lxml.etree as ET  # noqa: F401
    except Exception:
        pass
    if V8_LOG:
        # ★ 记录本解析子进程 PID
        V8_WORKER_PIDS.add(os.getpid())
        print(f"[v8] worker ready, pid={os.getpid()}")


def _v8_ensure_pools() -> Tuple[
    Optional[ThreadPoolExecutor],
    Optional[mp.context.BaseContext],
    Optional[ProcessPoolExecutor],
    Optional[threading.Semaphore],
]:
    """
    只在主进程里创建/复用 v8 的全局池；
    子进程里不创建，返回 (None, None, None, None) 表示走同步兜底。
    """
    if current_process().name != "MainProcess":
        return None, None, None, None

    if _V8_STATE.dl_pool is None:
        _V8_STATE.dl_pool = ThreadPoolExecutor(max_workers=max(1, V8_DOWNLOAD_THREADS))

    if _V8_STATE.mp_ctx is None:
        # 强制使用 spawn（Linux/Windows 通用，避免 fork 遗留的锁问题）
        _V8_STATE.mp_ctx = mp.get_context("spawn")

    if _V8_STATE.parse_pool is None:
        _V8_STATE.parse_pool = ProcessPoolExecutor(
            max_workers=V8_PARSE_PROCS,
            mp_context=_V8_STATE.mp_ctx,
            initializer=_v8_pool_init,
        )

    if _V8_STATE.parse_gate is None:
        _V8_STATE.parse_gate = threading.Semaphore(
            max(1, V8_PARSE_PROCS * max(1, V8_QUEUE_MULT))
        )

    return _V8_STATE.dl_pool, _V8_STATE.mp_ctx, _V8_STATE.parse_pool, _V8_STATE.parse_gate


def _v8_spill_to_tmp(filename: str, file_bytes: BytesIO) -> str:
    t0 = time.perf_counter()
    suffix = os.path.splitext(filename)[1] if "." in filename else ""
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
        buf = file_bytes.getbuffer() if hasattr(file_bytes, "getbuffer") else file_bytes
        f.write(buf)
        path = f.name
    if V8_LOG:
        try:
            size = len(buf)  # memoryview/bytes 均支持 len
        except Exception:
            size = -1
        print(
            f"[v8] spill {filename} -> {path} in {(time.perf_counter() - t0) * 1000:.1f} ms, size={size} bytes"
        )
    return path


def _v8_read_fmted_file_from_path(args: Tuple[str, str, Dict[str, Any]]) -> Any:
    filename, path, opts = args
    if V8_LOG:
        print(f"[v8] start parse {filename} (pid={os.getpid()})")
    t0 = time.perf_counter()
    with open(path, "rb") as fp:
        data = fp.read()
    # 保持原业务逻辑：构造 BytesIO 再复用现有的 read_fmted_file
    res = read_fmted_file((filename, BytesIO(data), opts))
    if V8_LOG:
        print(f"[v8] done parse {filename} in {time.perf_counter() - t0:.3f}s")
    return res


# -*- coding: utf-8 -*-
import os, re, uuid, time, threading
from io import BytesIO
from typing import Optional, Iterable, Dict, Any, Tuple, List
from concurrent.futures import Future, as_completed
from datetime import datetime


def read_files_v8(
        files: Optional[Iterable[Any]],
        progress_callback: Optional[Any] = None,
        opts: Optional[Dict[str, Any]] = None,
):
    """
    与 v7 逻辑一致：下载 -> 识别参数 xlsx -> 解析其他文件 -> 返回 (data, file_infos)
    """

    v8_debug_status(_V8_STATE)

    if opts is None:
        opts = {}
    if V8_LOG:
        print(
            f"[v8] cfg: PARSE_PROCS={V8_PARSE_PROCS}, DL_THREADS={V8_DOWNLOAD_THREADS}, "
            f"QUEUE_MULT={V8_QUEUE_MULT}, PER_REQUEST_MAX={V8_PER_REQUEST_MAX}"
        )

    # 惰性获取池（子进程里得到 None 值，走同步兜底）
    dl_pool, mp_ctx, parse_pool, parse_gate = _v8_ensure_pools()

    fmted_files: List[Tuple[str, BytesIO, Dict[str, Any]]] = []
    index: int = 0

    # 1) 下载阶段（I/O）
    if files:
        t0 = time.perf_counter()
        file_list = list(files)

        if dl_pool is None:
            # 子进程兜底：同步下载
            for src in file_list:
                try:
                    filename, file_bytes = get_file_bytes(src)
                    if file_bytes:
                        fmted_files.append((filename, file_bytes, opts))
                except Exception as e:
                    print(f"[read_files_v8] 获取 {src} 失败: {e}")
                finally:
                    index += 1
                    if progress_callback:
                        try:
                            progress_callback(int(index / max(1, len(file_list)) * 100))
                        except Exception:
                            pass
        else:
            fut2src: Dict[Future, Any] = {
                dl_pool.submit(get_file_bytes, src): src for src in file_list
            }
            for fut in as_completed(fut2src):
                src = fut2src[fut]
                try:
                    filename, file_bytes = fut.result()
                    if file_bytes:
                        fmted_files.append((filename, file_bytes, opts))
                except Exception as e:
                    print(f"[read_files_v8] 获取 {src} 失败: {e}")
                finally:
                    index += 1
                    if progress_callback:
                        try:
                            progress_callback(int(index / max(1, len(file_list)) * 100))
                        except Exception:
                            pass

        if V8_LOG:
            print(
                f"[read_files_v8] 下载阶段: {time.perf_counter() - t0:.3f}s, "
                f"成功 {len(fmted_files)}/{len(file_list)}"
            )

    # 2) 识别参数文件（保持原逻辑）
    def is_param_file(file_tuple: Tuple[str, BytesIO, Dict[str, Any]]) -> bool:
        try:
            filename, file_bytes, _ = file_tuple
            if not filename.lower().endswith(".xlsx"):
                return False
            from openpyxl import load_workbook
            wb = load_workbook(filename=file_bytes, read_only=True)
            sheet = wb.active
            first = sheet.cell(row=1, column=1).value
            wb.close()
            hit = (first is not None) and (str(first).strip().replace(" ", "") in ["参数名称"])
            if V8_LOG:
                print(f"[v8] 参数文件识别 {filename}: {hit}")
            return hit
        except Exception as e:
            print("[read_files_v8] 检测是否是参数文件出错：", e)
            return False

    param_file: Optional[Tuple[str, BytesIO, Dict[str, Any]]] = None
    other_files: List[Tuple[str, BytesIO, Dict[str, Any]]] = []
    for ft in fmted_files:
        if ft[0].lower().endswith(".xlsx") and is_param_file(ft):
            param_file = ft
        else:
            other_files.append(ft)

    # 3) 解析其他文件（CPU）
    file_infos: List[Any] = []
    if other_files:
        t1 = time.perf_counter()
        tasks: List[Tuple[int, Tuple[str, str, Dict[str, Any]]]] = []
        tmp_paths: List[str] = []
        try:
            # 3.1 落盘：避免 BytesIO 跨进程拷贝
            ts_spill0 = time.perf_counter()
            for i, (filename, file_bytes, o) in enumerate(other_files):
                path = _v8_spill_to_tmp(filename, file_bytes)
                tmp_paths.append(path)
                tasks.append((i, (filename, path, o)))
            if V8_LOG:
                print(f"[v8] spill-all done in {time.perf_counter() - ts_spill0:.3f}s for {len(tasks)} files")

            # 结果容器显式标注为 List[Any]，避免 IDE 类型告警
            results_ordered: List[Any] = [None] * len(other_files)

            # 3.2 提交/收集
            if parse_pool is None:
                # 子进程兜底：同步解析
                for i, payload in tasks:
                    results_ordered[i] = _v8_read_fmted_file_from_path(payload)
            else:
                ts_sub0 = time.perf_counter()
                fut2idx: Dict[Future, int] = {}

                # （可选）单请求的提交并发上限，避免单个大请求独占所有 worker
                per_req_max = max(1, V8_PER_REQUEST_MAX) if V8_PER_REQUEST_MAX > 0 else None
                per_req_gate = threading.Semaphore(per_req_max) if per_req_max else None

                for i, payload in tasks:
                    assert parse_gate is not None  # 为类型检查器澄清
                    parse_gate.acquire()
                    if per_req_gate:
                        per_req_gate.acquire()
                    fut = parse_pool.submit(_v8_read_fmted_file_from_path, payload)

                    def _release(_f, g1=parse_gate, g2=per_req_gate):
                        g1.release()
                        if g2:
                            g2.release()

                    fut.add_done_callback(_release)
                    fut2idx[fut] = i
                if V8_LOG:
                    print(f"[v8] submit-all done in {time.perf_counter() - ts_sub0:.3f}s")

                ts_col0 = time.perf_counter()
                for fut in as_completed(fut2idx):
                    i = fut2idx[fut]
                    results_ordered[i] = fut.result()
                if V8_LOG:
                    print(f"[v8] collect-all done in {time.perf_counter() - ts_col0:.3f}s")

            file_infos = results_ordered
        finally:
            for p in tmp_paths:
                try:
                    os.unlink(p)
                except OSError:
                    pass

        if V8_LOG:
            print(f"[read_files_v8] 解析阶段: {time.perf_counter() - t1:.3f}s, 解析文件 {len(file_infos)}")

    # 4) 参数文件（保持原逻辑）
    data = read_fmted_params_file(param_file)

    if progress_callback:
        try:
            progress_callback(100)
        except Exception:
            pass

    v8_debug_status(_V8_STATE)

    return data, file_infos


def save_file_to_static(url, source=None):
    """
    下载文件并保存到 app/static/ 目录，自动在文件名中添加时间戳后缀
    :param url: 文件下载地址
    :param source: 可选，包含原始文件名的字典，例如 {'name': 'data.pdf'}
    :return: 保存后的本地路径
    """
    # 下载文件为 BytesIO 对象
    filename, file_bytes = fetch_large_file_to_bytesio(url)

    # 优先使用 source 中提供的文件名
    if source and isinstance(source.get('name'), str):
        filename = source['name']

    # 拆分原始文件名和扩展名
    name_part, ext = os.path.splitext(filename)

    # 生成时间戳后缀
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # 构造新文件名
    new_filename = f"{name_part}_{timestamp}{ext}"

    # 构造保存路径
    static_dir = os.path.join(os.getcwd(), 'app', 'static')
    os.makedirs(static_dir, exist_ok=True)

    save_path = os.path.join(static_dir, new_filename)

    # 保存文件
    with open(save_path, 'wb') as f:
        f.write(file_bytes.getbuffer())

    rel_path = os.path.relpath(save_path, os.getcwd())
    print(f'[save_file_to_static] 文件已保存: {rel_path}')
    return rel_path


def read_files_v9(
        files: Optional[Iterable[Any]],
        progress_callback: Optional[Any] = None,
        opts: Optional[Dict[str, Any]] = None,
):
    """
    v9：下载 -> 识别参数xlsx -> 解析其他文件 -> 返回 (data, file_infos)

    增强：
      1) 不依赖 metadata。直接使用 files[i] 中的 name / id / url。
      2) 下载后立刻持久化到 app/static 或 opts.persist_dir。
      3) 在 file_info 中同时保留 displayName/name、rawBytes、local_path（绝对路径）、ext。
      4) 按跨越类型（scheme_type）配置固定文件。命中者跳过解析池，交由插件处理。
      5) 修复 _v8_read_fmted_file_from_path 的三参数调用（不再对 tasks 进行 enumerate 破坏形态）。
    """
    v8_debug_status(_V8_STATE)

    # ---- opts 与默认 ----
    opts = opts or {}
    scheme_type: str = (opts.get("scheme_type") or "").strip()
    persist_dir: str = (opts.get("persist_dir") or get_static_dir())
    persist_all: bool = bool(opts.get("persist_all", True))

    print(f"当前目录：{get_static_dir()}")

    # 按跨越类型设置“固定文件”正则（可用 opts['fixed_docs_by_scene'] 覆盖）
    fixed_docs_by_scene: Dict[str, Any] = opts.get("fixed_docs_by_scene") or {
        "跨输电线": [r"(现场勘察记录|现场勘察|现场勘查|勘察记录|现场踏勘)"],
        "跨高速": [r"(现场勘察记录|现场勘察|现场勘查|勘察记录|现场踏勘)"],
        "跨铁路": [r"(现场勘察记录|现场勘察|现场勘查|勘察记录|现场踏勘)"],
    }

    def _compile_fixed_regex(scene: str) -> re.Pattern:
        pat_src = fixed_docs_by_scene.get(scene)
        if isinstance(pat_src, list):
            pat = "|".join([f"(?:{p})" for p in pat_src if p])
        elif isinstance(pat_src, str):
            pat = pat_src
        else:
            pat = r"(现场勘察记录|现场勘察|现场勘查|勘察记录|现场踏勘)"
        return re.compile(pat, re.I)

    fixed_doc_re = _compile_fixed_regex(scheme_type)

    if V8_LOG:
        print(
            f"[v9] scene={scheme_type or '-'} persist_dir={persist_dir} persist_all={persist_all} fixed_re={fixed_doc_re.pattern}")

    # ---- 线程/进程池 ----
    dl_pool, mp_ctx, parse_pool, parse_gate = _v8_ensure_pools()

    fmted_files: List[Tuple[str, BytesIO, Dict[str, Any]]] = []
    index: int = 0

    # ---- 下载阶段（I/O）----
    if files:
        file_list = list(files)
        t0 = time.perf_counter()

        def _report(i: int):
            if not progress_callback:
                return
            try:
                progress_callback(int(i / max(1, len(file_list)) * 100))
            except Exception:
                pass

        # 把 BytesIO 直接落到 persist_dir；文件名不加时间戳，避免重复下载
        def _persist_from_bytes(display_name: str, file_id: str, file_bytes: BytesIO) -> str:
            # name_part, ext = os.path.splitext(display_name)
            safe_display = display_name.replace("\\", "_").replace("/", "_").strip() or "file"
            # 用第三方 id 保证唯一；若缺失 id，回退到 uuid
            prefix = (file_id or uuid.uuid4().hex)
            final_name = f"{prefix}_{safe_display}"
            os.makedirs(persist_dir, exist_ok=True)
            abs_path = os.path.join(persist_dir, final_name)
            raw = file_bytes.getvalue() if hasattr(file_bytes, "getvalue") else bytes(file_bytes or b"")
            with open(abs_path, "wb") as f:
                f.write(raw)
            return abs_path

        def _post_download_enrich(src_obj, filename: str, file_bytes: BytesIO) -> Dict[str, Any]:
            # files[i] 结构：{ id, name, url, size, type, ... }
            if isinstance(src_obj, dict):
                display_name = src_obj.get("name") or filename
                file_id = src_obj.get("id") or src_obj.get("desc") or ""
                url = src_obj.get("url") or ""
            else:
                display_name = filename
                file_id = ""
                url = src_obj if isinstance(src_obj, str) else ""

            safe_name = display_name.replace("\\", "_").replace("/", "_").strip()
            ext = os.path.splitext(safe_name)[1].lower()

            # 持久化（避免二次下载）；persist_all=True 或命中固定文件时落盘
            local_path = None
            try:
                if persist_all or fixed_doc_re.search(safe_name):
                    local_path = _persist_from_bytes(safe_name, file_id, file_bytes)
            except Exception as e:
                print(f"[read_files_v9] 持久化失败: {e}")

            raw_content = file_bytes.getvalue() if hasattr(file_bytes, "getvalue") else bytes(file_bytes or b"")
            return {
                "displayName": safe_name,
                "ext": ext,
                "rawBytes": raw_content,
                "local_path": local_path,  # 若存在，插件优先用它
                "_url": url,
                "_id": file_id,
            }

        if dl_pool is None:
            for src in file_list:
                try:
                    filename, file_bytes = get_file_bytes(src)
                    if file_bytes:
                        enrich = _post_download_enrich(src, filename, file_bytes)
                        fmted_files.append((filename, file_bytes, {**opts, **enrich}))
                except Exception as e:
                    print(f"[read_files_v9] 获取 {src} 失败: {e}")
                finally:
                    index += 1
                    _report(index)
        else:
            fut2src: Dict[Future, Any] = {
                dl_pool.submit(get_file_bytes, src): src for src in file_list
            }
            for fut in as_completed(fut2src):
                src = fut2src[fut]
                try:
                    filename, file_bytes = fut.result()
                    if file_bytes:
                        enrich = _post_download_enrich(src, filename, file_bytes)
                        fmted_files.append((filename, file_bytes, {**opts, **enrich}))
                except Exception as e:
                    print(f"[read_files_v9] 获取 {src} 失败: {e}")
                finally:
                    index += 1
                    _report(index)

        if V8_LOG:
            print(
                f"[read_files_v9] 下载阶段: {time.perf_counter() - t0:.3f}s, 成功 {len(fmted_files)}/{len(file_list)}")

    # ---- 识别参数文件（保持 v8 逻辑）----
    def is_param_file(file_tuple: Tuple[str, BytesIO, Dict[str, Any]]) -> bool:
        try:
            filename, file_bytes, _ = file_tuple
            if not filename.lower().endswith(".xlsx"):
                return False
            from openpyxl import load_workbook
            wb = load_workbook(filename=file_bytes, read_only=True)
            sheet = wb.active
            first = sheet.cell(row=1, column=1).value
            wb.close()
            hit = (first is not None) and (str(first).strip().replace(" ", "") in ["参数名称"])
            if V8_LOG:
                print(f"[v9] 参数文件识别 {filename}: {hit}")
            return hit
        except Exception as e:
            print("[read_files_v9] 检测是否是参数文件出错：", e)
            return False

    param_file: Optional[Tuple[str, BytesIO, Dict[str, Any]]] = None
    other_files: List[Tuple[str, BytesIO, Dict[str, Any]]] = []
    for ft in fmted_files:
        if ft[0].lower().endswith(".xlsx") and is_param_file(ft):
            param_file = ft
        else:
            other_files.append(ft)

    # ---- 固定文件分流 + 解析 ----
    file_infos: List[Any] = []
    # 固定文件
    light_infos: List[Dict[str, Any]] = []
    # 普通文件
    normal_files: List[Tuple[str, BytesIO, Dict[str, Any]]] = []

    for filename, file_bytes, o in other_files:
        disp = o.get("displayName") or filename
        if fixed_doc_re.search(disp):
            # 固定文件：跳过解析池
            light_infos.append({
                "displayName": disp,
                "name": disp,
                "ext": o.get("ext"),
                "rawBytes": o.get("rawBytes"),
                "local_path": o.get("local_path"),
                "content": "",  # 插件不需要 HTML 文本
                "tags": ["fixed_doc_candidate"],
            })
        else:
            normal_files.append((filename, file_bytes, o))

    if normal_files:
        t1 = time.perf_counter()
        tasks: List[Tuple[int, Tuple[str, str, Dict[str, Any]]]] = []
        tmp_paths: List[str] = []
        try:
            # 3.1 落盘到临时目录（供解析进程使用）
            ts_spill0 = time.perf_counter()
            for i, (filename, file_bytes, o) in enumerate(normal_files):
                path = _v8_spill_to_tmp(filename, file_bytes)
                tmp_paths.append(path)
                tasks.append((i, (filename, path, o)))
            if V8_LOG:
                print(f"[v9] spill-all done in {time.perf_counter() - ts_spill0:.3f}s for {len(tasks)} files")

            results_ordered: List[Any] = [None] * len(normal_files)

            if parse_pool is None:
                # 子进程兜底：同步解析
                for i, payload in tasks:
                    # payload 形如: (filename, path, o)
                    results_ordered[i] = _v8_read_fmted_file_from_path(payload)
            else:
                ts_sub0 = time.perf_counter()
                fut2idx: Dict[Future, int] = {}

                per_req_max = max(1, V8_PER_REQUEST_MAX) if V8_PER_REQUEST_MAX > 0 else None
                per_req_gate = threading.Semaphore(per_req_max) if per_req_max else None

                # 注意：这里不能 enumerate(tasks) 再传，否则会变成二段结构
                for i, payload in tasks:
                    assert parse_gate is not None
                    parse_gate.acquire()
                    if per_req_gate:
                        per_req_gate.acquire()
                    fut = parse_pool.submit(_v8_read_fmted_file_from_path, payload)

                    def _release(_f, g1=parse_gate, g2=per_req_gate):
                        g1.release()
                        if g2:
                            g2.release()

                    fut.add_done_callback(_release)
                    fut2idx[fut] = i

                if V8_LOG:
                    print(f"[v9] submit-all done in {time.perf_counter() - ts_sub0:.3f}s")

                ts_col0 = time.perf_counter()
                for fut in as_completed(fut2idx):
                    i = fut2idx[fut]
                    results_ordered[i] = fut.result()
                if V8_LOG:
                    print(f"[v9] collect-all done in {time.perf_counter() - ts_col0:.3f}s")

            # 给解析结果补全信息
            enriched_results: List[Any] = []
            for (filename, _fb, o), fi in zip(normal_files, results_ordered):
                if isinstance(fi, dict):
                    fi.setdefault("displayName", o.get("displayName") or filename)
                    fi.setdefault("name", o.get("displayName") or filename)
                    fi.setdefault("ext", o.get("ext"))
                    fi.setdefault("rawBytes", o.get("rawBytes"))
                    if o.get("local_path"):
                        fi.setdefault("local_path", o.get("local_path"))
                enriched_results.append(fi)

            file_infos = enriched_results
        finally:
            # 清理解析临时文件（与持久化目录无关）
            for p in tmp_paths:
                try:
                    os.unlink(p)
                except OSError:
                    pass

        if V8_LOG:
            print(f"[read_files_v9] 解析阶段: {time.perf_counter() - t1:.3f}s, 解析文件 {len(file_infos)}")

    # 合并固定文件
    if light_infos:
        file_infos = light_infos + (file_infos or [])

    # ---- 参数文件（保持原逻辑）----
    data = read_fmted_params_file(param_file)

    if progress_callback:
        try:
            progress_callback(100)
        except Exception:
            pass

    v8_debug_status(_V8_STATE)
    return data, file_infos


# 放在声明 _V8_STATE / 常量同一模块里
try:
    import psutil  # 可选
except Exception:
    psutil = None


def v8_debug_status(_v8_state: Optional[_V8State] = None) -> None:
    """
    打印 v8 的下载线程池 / 解析进程池 / 背压信号量状态（健壮版，不依赖私有属性）。
    """
    state = _v8_state or _V8_STATE

    pid = os.getpid()
    proc_name = current_process().name

    dl_pool = state.dl_pool
    parse_pool = state.parse_pool
    parse_gate = state.parse_gate

    # 线程池的“配置上限”，用我们创建时的参数作为参考
    configured_dl_threads = V8_DOWNLOAD_THREADS

    # 解析进程“配置上限”
    configured_parse_procs = V8_PARSE_PROCS

    # 尝试读私有字段（若存在就显示），否则用“配置上限”
    dl_pool_workers = getattr(dl_pool, "_max_workers", None) if dl_pool else None
    parse_pool_workers = getattr(parse_pool, "_max_workers", None) if parse_pool else None

    # 背压信号量剩余许可（如果实现里没有 _value 就返回 None）
    gate_value = getattr(parse_gate, "_value", None) if parse_gate else None
    gate_capacity = configured_parse_procs * max(1, V8_QUEUE_MULT)

    print("\n=== V8 池运行状态 ===")
    print(f"PID: {pid} ({proc_name})")

    # 下载线程池
    if dl_pool:
        print("下载线程池: 已创建"
              + (
                  f", max_workers={dl_pool_workers}" if dl_pool_workers is not None else f", (配置)={configured_dl_threads}")
              )
    else:
        print("下载线程池: 未创建")

    # 解析进程池
    if parse_pool:
        print("解析进程池: 已创建"
              + (
                  f", max_workers={parse_pool_workers}" if parse_pool_workers is not None else f", (配置)={configured_parse_procs}")
              )
    else:
        print("解析进程池: 未创建")

    # 背压信号量
    if parse_gate:
        if gate_value is not None:
            inflight_est = gate_capacity - gate_value
            print(f"背压信号量: 已创建, 剩余许可≈{gate_value}/{gate_capacity}, 估算在途任务≈{inflight_est}")
        else:
            print(f"背压信号量: 已创建, 容量={gate_capacity}（实现不暴露剩余值）")
    else:
        print("背压信号量: 未创建")

    # 运行时“实际活跃”观察（可选）
    if psutil:
        try:
            p = psutil.Process(pid)
            children = p.children(recursive=False)
            # 解析进程一般是我们这套 ProcessPoolExecutor 的子进程
            print(f"解析子进程(实际): {len(children)} 个, PID={[c.pid for c in children]}")
            v8_refresh_worker_pids()
            if V8_WORKER_PIDS:
                print(f"v8 解析进程 PID（精确）: {sorted(V8_WORKER_PIDS)}")

        except Exception:
            pass
    else:
        print("提示: 未安装 psutil，已跳过实际子进程统计（pip install psutil 可获得更准确信息）")

    # 粗略线程观测（包含下载线程池中的线程，但也包含其他线程）
    try:
        total_threads = threading.active_count()
        print(f"当前进程线程总数(粗略): {total_threads}")
    except Exception:
        pass

    print("====================\n")


if __name__ == '__main__':
    save_file_to_static(
        "https://public-1320390762.cos.ap-guangzhou.myqcloud.com//%E8%B7%A8%E9%AB%98%E9%80%9F%E5%8F%82%E6%95%B0.xlsx")
    # get_file_bytes('//localhost:5000/static/shudianxian/参数.xlsx?name=1')