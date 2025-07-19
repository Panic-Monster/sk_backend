# 字符串提取json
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
from openpyxl import load_workbook
import requests
import json

from app.utils import workflow_clip_contents
from urllib.parse import unquote, urlparse

from app.utils.docx2htmlUtil import docx2html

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
    content = ''.join(contents)
    if '现场勘察记录' in content:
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
    return {"filename": filename, "content": content }
    

def read_fmted_files(fmted_files):
    results = []
    t = time.time()
    with Pool(processes=20) as pool:
        results = pool.map(read_fmted_file, fmted_files)
    print(f'[read_fmted_files] 耗时 {time.time() - t} 秒')
    return results

def read_fmted_params_file(fmted_file):
    if not fmted_file:
        return {}
    filename, file_bytes = fmted_file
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
                        fmted_files.append((filename, file_bytes))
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
                print("参数文件识别","false")
                return False
            print("参数文件识别",str(first_cell).strip().replace(" ", "") in ['参数名称'])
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


def get_request_data_v7(request):
    req_json = request.get_json()
    # 获取文本字段
    intention_data = req_json.get('intention_data')  # 假设有一个名为 textField 的文本字段
    if not isinstance(intention_data, str):
        raise Exception('intention_data 必须是字符串')

    if 'files' not in req_json:
        raise Exception('No files part in the request')
    files = req_json.get('files')
    print('[get_request_data] files = %s' % json.dumps(files, ensure_ascii=False, indent=4))
    
    intention_data = extract_intention_data(intention_data)
    scheme_type = intention_data.get('方案类型')
    # sleep(1200) 测试dify网关超时
    if not scheme_type:
        raise Exception('方案类型不能为空')
    
    return files, intention_data, scheme_type

def read_files_v7(files, progress_callback=None, opts={}):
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
                    progress_callback(math.floor(index/len(files) * 100))
        print(f'[read_files_v7] 耗时 {time.time() - t} 秒')

    def is_param_file(file):
        try:
            wb = load_workbook(filename=file[1], read_only=True)
            sheet = wb.active
            first_cell = sheet.cell(row=1, column=1).value
            if first_cell is None:
                print("参数文件识别","false")
                return False
            print("参数文件识别",str(first_cell).strip().replace(" ", "") in ['参数名称'])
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



if __name__ == '__main__':
    save_file_to_static("https://public-1320390762.cos.ap-guangzhou.myqcloud.com//%E8%B7%A8%E9%AB%98%E9%80%9F%E5%8F%82%E6%95%B0.xlsx")
    # get_file_bytes('//localhost:5000/static/test/参数.xlsx?name=1')