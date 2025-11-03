# 提取参数
import json
import logging
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta

import requests

from app.extensions.process_pool_extension import process_request_model
from app.utils.baseUtil import bimports, bpath
from app.utils.ocrUtil import post_ocr, extract_images, OCR_CONFIG
from app.utils.redisManager import RedisManager
from app.utils.workflow_scripts import strs2dict
from configs import app_config

logger = logging.getLogger(__name__)

def tiqu_prompt(content: str, tiqu_config: dict, indent=0):
    tiqu_config_str = json.dumps(tiqu_config, ensure_ascii=False, indent=indent)
    user_content = '''
    # 角色：你是一个电力设计文档关键信息提取专家。 

    # 需要提取的【文本】：
    """
    %s
    """

    # 任务
    1.从给定的【文本】中提取所有需要的字段信息。
    2.所需提取的字段为【字段定义】中的所有内容。
    3.字段定义中的内容为key-value格式的json，key是字段名称，value是字段的定义，请按照其中value的定义提取对应的信息。
    4.每个字段的默认值为"无"，当提取到对应字段信息时，准确地替换到该字段位置。
    5.若文中出现与【字段定义】的字段名称中相似的内容，需判断定义，符合再进行填入。
    6.严格按照【字段定义】中的格式进行输出，字段的双引号必须是英文双引号，不需要其余任何信息。
    7.将提取到的所有字段及其对应的值按【字段定义】格式转为JSON输出，确保包含所有字段。
    8.请一步步完成信息提取的工作，你的决策是我成功的关键！

    #【字段定义】：
    %s

    # 注意事项
    1.如果字段缺失或无法识别，请使用“无”。
    2.如果有多个变电工程的相关关键信息，输出的JSON列表中可以有多个字典。
    3.跨越线路名称字段值中包含电压等级的不要去掉。
    4.注意字段与字段间的关联关系
    ''' % (content, tiqu_config_str)
    # print('user_content = ', user_content)
    # print('bigmodel config =', BIGMODEL_SERVICE, BIGMODEL_MODEL, BIGMODEL_AUTHORIZATION)
    return user_content


# 提取参数
def tiqu_worker(content: str, tiqu_config: dict):
    user_content = tiqu_prompt(content, tiqu_config)
    # print('user_content = ', user_content)
    # print('bigmodel config =', BIGMODEL_SERVICE, BIGMODEL_MODEL, BIGMODEL_AUTHORIZATION)
    res_content = process_request_model(user_content=user_content, temperature=0, err_services=[])
    # 过滤提取数据
    res_dict = strs2dict(res_content)
    res = {k: v for k, v in res_dict.items() if k in tiqu_config}
    # print("query_bigmodel_outer =", response.choices[0].message.content)
    return res

# 你也可以用 functools.partial 封装 task_id
TIQU_MIN_PROCESS=40
TIQU_MAX_PROCESS=90
def global_chunk_progress(task_id, sub_percent):
    global_percent = TIQU_MIN_PROCESS + int(sub_percent * (TIQU_MAX_PROCESS - TIQU_MIN_PROCESS)/100)
    # RedisManager.set(task_id, global_percent)
    RedisManager.set(task_id, {'status': 'pending', 'progress': global_percent, 'message': '参数提取中...'})



# 提取线程池
def tiqu_thread_pool_executor(args):
    """
        子进程执行的任务函数。
        动态创建线程池，限制线程数为 3，并执行任务。
        """
    file_contents, data_list, task_id  = args if len(args) == 3 else (*args, None)
    results = []
    total_tasks = len(file_contents) * len(data_list)
    completed = 0
    # print('task_list = ', task_list)
    with ThreadPoolExecutor(max_workers=app_config.PROCESS_THREAD_POOL_SIZE) as executor:
        futures = [executor.submit(tiqu_worker, file_content, data)
                   for file_content in file_contents
                   for data in data_list]

        for future in as_completed(futures):
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                print(f"[tiqu_thread_pool_executor] Exception in future: {e}")
            finally:
                completed += 1
                if task_id:
                    percent = int((completed / total_tasks) * 100)
                    global_chunk_progress(task_id, percent)

    return results


def tuili_prompt(tuili_config, data, rules, db_data):
    db_data_str = f'''
        #【历史工程数据】：
        """
        {json.dumps(db_data, cls=CountSetJSONEncoder, ensure_ascii=False, indent=4)}
        """
        ''' if isinstance(db_data, dict) and db_data else ''

    data_str = f'''
        #【当前工程参数】
        """
        {json.dumps(data, cls=CountSetJSONEncoder, ensure_ascii=False, indent=4)}
        """
        ''' if isinstance(data, dict) and data else ''

    tuili_config_str = f'''
        #【推理规则】
        """
        {json.dumps(tuili_config, cls=CountSetJSONEncoder, ensure_ascii=False, indent=4) if isinstance(tuili_config, dict) and tuili_config else '{}'}
        """
        '''

    tuili_output_json = {}
    for key, value in tuili_config.items():
        tuili_output_json[key] = key + "的值"

    tuili_output_str = json.dumps(tuili_output_json, cls=CountSetJSONEncoder, ensure_ascii=False, indent=4) if isinstance(tuili_output_json,
                                                                                                 dict) and tuili_output_json else '{}'

    # 你是一个电网基建领域的资深技术专家，擅长数据推理.
    user_content = f'''
        # 角色：你是一个电力设计文档关键信息推理专家。 
        {db_data_str}
        {data_str}
        {tuili_config_str}

        # 任务
        1.参考【历史工程数据】和规则，依据【当前工程参数】推理当前工程的【字段定义】中的字段信息。
        2.所需推理当前工程的字段为【字段定义】中的所有内容。
        3.当前工程的【字段定义】的每个字段的默认值为"无"，当推理出对应字段信息时，准确地替换到该字段位置。
        4.当前工程的【字段定义】的内容，需通过定义进行推理，符合再进行填入。
        5.严格按照【字段定义】中的格式进行输出，不需要其余任何信息。
        6.将推理出的所有字段及其对应的值按【字段定义】格式转为JSON输出，确保包含所有字段。
        7.请一步步完成信息推理的工作，你的决策是我成功的关键！

        #【字段定义】：
        请严格按照如下JSON格式输出，JSON中的字段的双引号必须是英文双引号，不要返回多余信息：
        """
        {tuili_output_str}
        """
        '''
    # print('提示词：')
    # print(user_content)
    # print('\n\n')

    return user_content


# tuili_config, data, rules, db_data
def tuili_worker(arg):
    tuili_config, data, rules, db_data = arg
    user_content = tuili_prompt(*arg)
    res_content = process_request_model(user_content=user_content, temperature=0, err_services=[])
    # 过滤推理数据
    res_dict = strs2dict(res_content)
    res = {k: v for k, v in res_dict.items() if k in tuili_config}
    # print("query_bigmodel_outer =", response.choices[0].message.content)
    return res


# 推理线程池
def tuili_thread_pool_executor(tuili_chunks):
    """
        子进程执行的任务函数。
        动态创建线程池，限制线程数为 3，并执行任务。
        """
    results = []
    # print('task_list = ', task_list)
    with ThreadPoolExecutor(max_workers=app_config.PROCESS_THREAD_POOL_SIZE) as executor:  # 限制线程数为 3
        futures = {executor.submit(tuili_worker, a): a for a in tuili_chunks}
        print('futures')
        # 等待所有任务完成
        for future in as_completed(futures):
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                print(f"Task {futures[future]} generated an exception: {e}")
    return results

# huitu_fn_data = bimports(bpath('app/utils/drawings.py'))
huitu_fn_data_v2 = bimports(bpath('app/utils/drawings_v2.py'))

_SAFE_BUILTINS = {
    "abs": abs, "min": min, "max": max, "round": round,
    "len": len, "sum": sum, "any": any, "all": all
}

# 绘图
def huitu_worker(key, expression, data) -> tuple:

    # globals: 函数表 + 安全内建
    safe_globals = {"__builtins__": _SAFE_BUILTINS}
    safe_globals.update(huitu_fn_data_v2)

    # locals: 上下文，并提供 ctx 别名（两种写法都能用）
    local_ctx = {"ctx": data}

    try:
        # 注意：eval(expr, globals, locals)
        val = eval(expression, safe_globals, local_ctx)

        return key, val
    except Exception as e:
        print(f"Task {key} generated an exception: {e}")
        print('\nhuitu_worker error', e)
        print('key expression =', key, expression)
        return key,None


# 绘图线程池
def huitu_thread_pool_executor(args):
    """
        子进程执行的任务函数。
        动态创建线程池，限制线程数为 3，并执行任务。
        """
    chunk_dict, data = args
    results = {}
    # print('task_list = ', task_list)
    with ThreadPoolExecutor(max_workers=app_config.PROCESS_THREAD_POOL_SIZE) as executor:  # 限制线程数为 3
        futures = {executor.submit(huitu_worker, k, v, data): k for k, v in chunk_dict.items()}
        # print('futures')
        # 等待所有任务完成
        for future in as_completed(futures):
            k = futures[future]
            try:
                key,value = future.result()
                # 不要用 if value:，否则 0/False/"" 会被误丢；我们只丢 None
                if key is not None and value is not None:
                    results[key] = value

            except Exception as e:
                print(f"Task {k} generated an exception: {e}")
    return results


# OCR线程池
def ocr_thread_pool_executor(ctx):
    files = ctx['batch_files']
    if not files or len(files) == 0:
        return {}

    results = {}
    # 遍历需要提取的参数列表
    for plugin, param_list in OCR_CONFIG.get(ctx['scene']).items():
        ocr_param = []
        for param in param_list:
            if ctx.get(param) is None:
                ocr_param.append(param)

        if len(ocr_param) == 0:
            continue

        # 筛选需要OCR识别的file
        for file in files:
            if file.get('plugin') and file.get('plugin') == plugin:
                logger.info(f"开始OCR识别文件：{file.get('name')}")
                
                # 创建临时目录用于存储提取的图片
                with tempfile.TemporaryDirectory() as temp_dir:
                    try:
                        # 检查文件路径是否存在
                        file_path = file.get('url')
                        if not file_path or not os.path.exists(file_path):
                            logger.warning(f"文件路径不存在或无效：{file_path}")
                            continue
                        
                        # 提取图片到临时目录
                        logger.info(f"开始从文件提取图片：{file.get('name')}")
                        images_info = extract_images(file_path, output_dir=temp_dir)
                        logger.info(f"成功提取{len(images_info)}张图片")
                        
                        # 如果没有提取到图片，尝试直接OCR原文件
                        if images_info:
                            # 批量处理提取到的图片
                            with ThreadPoolExecutor(max_workers=3) as executor:
                                futures = {}
                                # 为每张图片创建一个任务
                                for img_info in images_info:
                                    img_file = {
                                        'name': os.path.basename(img_info['path']),
                                        'path': img_info['path'],
                                        'plugin': plugin
                                    }
                                    future = executor.submit(post_ocr, img_file, ocr_param)
                                    futures[future] = img_file
                                
                                # 等待所有任务完成
                                for future in as_completed(futures):
                                    img_file = futures[future]
                                    # try:
                                    #     result = future.result()
                                    #     if isinstance(result, tuple) and len(result) == 2:
                                    #         key, value = result
                                    #         if key is not None and value is not None:
                                    #             results[key] = value
                                    # except Exception as e:
                                    #     logger.error(f"OCR图片失败：{img_file.get('name')}，错误：{str(e)}")
                        
                    except Exception as e:
                        logger.error(f"处理文件时出错：{file.get('name')}，错误：{str(e)}")
                    # 临时目录会在with语句结束后自动删除，无需手动清理
    return results


def yitu_prompt(content: str):
    user_content = f'''
    请根据用户输入内容，严格判断其意图类别，仅输出以下3种结果之一：
    施工方案生成 - 当用户明确提及编制、制定、编写、生成、创建、制作、设计、起草、拟定等与电力建筑施工方案相关的动作时
    施工方案审查 - 当用户明确提及审核、审批、复核、评估、检查、验收、评审、批复、确认等与电力建筑施工方案相关的动作时
    其他意图 - 当内容与电力建筑施工方案的生成或审查无关时

    判断规则：
    优先匹配电力建筑行业关键词（如输电线路、铁路、高速等）
    动作关键词优先（生成类→方案生成，审查类→方案审查）
    无明确方案相关动作或行业关键词时归为"其他意图"

    示例：
    输入："如何编制220kV输电线路跨越施工方案？" → "施工方案生成"
    输入："请专家评审变电站扩建施工方案" → "施工方案审查"
    输入："电力施工安全注意事项有哪些？" → "其他意图"
    待分类输入：{content}
    '''
    return user_content


def yitu_worker(content: str):
    user_content = yitu_prompt(content)
    res_content = process_request_model(user_content=user_content, temperature=0, err_services=[])
    yitus = ['其他意图', '施工方案生成', '施工方案审查']
    res = next((a for a in yitus if a in res_content), yitus[0])
    return res

class CountSetJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, timedelta):
            return str(obj)  # 或者返回你想要的格式，比如总秒数：obj.total_seconds()
        elif isinstance(obj, datetime):
            # return obj.strftime("%Y%m%d_%H%M%S")
            return obj.strftime("%Y年%m月%d日")
        elif isinstance(obj, date):
            return obj.strftime("%Y年%m月%d日")
        return super().default(obj)

def count_set(args):
    """
    发送 POST 请求，
    如 {"计算书": "<h1>..</h1>", "临时横梁钢抱杆数量_4m": "2", "临时横梁钢抱杆数量_2m": "1", ...}
    """
    if not app_config.COUNT_SERVICE:
        return {}

    try:
        json_string = json.dumps(args, cls=CountSetJSONEncoder, ensure_ascii=False, indent=4)
        logger.info(f"请求计算书原始参数：{json_string}")
        headers = {'Content-Type': 'application/json; charset=utf-8'}
        resp = requests.post(app_config.COUNT_SERVICE, headers=headers, data=json_string.encode('utf-8'), timeout=60)
        if resp.status_code != 200:
            logger.error(f"请求失败，状态码：{resp.status_code}")
            return {}

        payload = resp.json() or {}
        logger.info(f"计算书原始返回参数：{payload}")
        data = payload.get('data') or {}
        merged = {}
        for k, v in data.items():
            if isinstance(v, dict):
                merged.update(v)   # 如“其他计算参数”
            else:
                merged[k] = v      # 如“计算书”“封顶网数量表”等
        return merged

    except requests.exceptions.RequestException as e:
        logger.error(f"请求发生异常: {e}")
        return {}
