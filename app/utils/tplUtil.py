# 模板引擎
import ast
import logging
from collections import defaultdict
import json
from multiprocessing import Pool
import os
from pathlib import Path
import re

import  requests

from app.utils.layerouted import layerouted_fwbgs
from app.utils import workflow_clip_contents
from configs.index import get_sankua_config, get_sankua_tuili_db_data
from app.utils.baseUtil import bimports, bpath, btranslate, gfloat, try_eval
from app.utils.sankuaUtil import huitu_thread_pool_executor, tiqu_prompt, tiqu_thread_pool_executor, tuili_prompt, \
    tuili_thread_pool_executor,count_set
from app.utils.workflow_scripts import dict_merge
from typing import Optional, Dict, Any, Union
from configs import app_config

logger = logging.getLogger(__name__)


# 创建字符映射表
translation_table = str.maketrans({
    '‘': "'",  # 中文左单引号替换为英文单引号
    '’': "'",  # 中文右单引号替换为英文单引号
    '“': '"',  # 中文左双引号替换为英文双引号
    '”': '"'  # 中文右双引号替换为英文双引号
})

start_symbol = '${'
end_symbol = '}'

newmath_util = bimports(bpath('app/utils/newmath.py'), bpath('app/utils/kuagaosu.py'), bpath('app/utils/kuatielu.py'))

fmt_util = bimports(bpath('app/utils/fmtUtil.py'))

table_util = bimports(bpath('app/utils/tableUtil.py'))
base_type_util = bimports(bpath('app/utils/baseTypeUtil.py'))
layerouted_util = bimports(bpath('app/utils/layerouted.py'))


def fmt_param_value(value, fmt_config_item):
    # 配置不存在
    if not isinstance(fmt_config_item, str) or fmt_config_item.strip() == '':
        return value
    # 值为空
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    try:
        val = eval(fmt_config_item, {**fmt_util, "value": value})
        return val
    except Exception as e:
        logger.error(f'格式化失败：{e}')
        logger.error(f'fmt_config_item ={fmt_config_item}')
    return None


def fmt_param_data(data: dict, fmt_config: dict):
    data1 = {}
    for k, v in data.items():
        if k not in fmt_config:
            # 不需要格式化
            data1[k] = v
            continue
        if isinstance(v, list):
            new_list = []
            for a in v:
                a1 = fmt_param_value(a, fmt_config[k])

                if a1 is None:
                    # 排除不满足格式的
                    logger.info(f'[fmt_param_data] 排除不满足格式的:{k}{a}{fmt_config[k]}')
                    continue
                new_list.append(a1)
            # if not new_list:
            #     continue
            data1[k] = new_list
        else:
            a1 = fmt_param_value(v, fmt_config[k])
            if a1 is None:
                # 排除不满足格式的
                logger.info(f'[fmt_param_data] 排除不满足格式的:{k}{a}{fmt_config[k]}')
                continue
            data1[k] = a1

    return data1

def tpl_config_group(config:list, group_key:str|None) -> dict[str|None, list[dict]]:
    grouped = defaultdict(list)
    for item in config:
        grouped[item.get(group_key)].append(item)
    res = dict(grouped)
    return res

def tpl_run_test(tpl_content: str, file_contents: list[str], tiankong_data: dict, process_pool):
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)

    sankua_config = get_sankua_config(*key_map_origin_key.keys())
    sankua_group_config = defaultdict(list)
    default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config}

    # logger.info('default_data =')
    # logger.info(json.dumps(default_data, ensure_ascii=False, indent=4))
    logger.info('默认数据')

    for item in sankua_config:
        sankua_group_config[item.get('推理规则')].append(item)

    # 提取 { '电压等级': '电压等级' }
    tiqu_key_dict = {a.get('参数名称'): a.get('提取') for a in sankua_group_config.get(None, []) if a.get('提取')}
    tiqu_items = list(tiqu_key_dict.items())
    tiqu_chunks = [
        dict(tiqu_items[i:i + app_config.TIQU_SIZE])
        for i in range(0, len(tiqu_items), app_config.TIQU_SIZE)
    ]
    tiqu_res = process_pool.apply(tiqu_thread_pool_executor, [(file_contents, tiqu_chunks)])
    tiqu_data1, tiqu_data = dict_merge(*tiqu_res)

    # logger.info('tiqu_data =')
    # logger.info(json.dumps(tiqu_data, ensure_ascii=False, indent=4))
    logger.info('提取完成')

    # 分组推理
    # tuili_dict_rules1 = [({a.get('参数名称'): a.get('推理') for a in v}, k) for k,v in sankua_group_config.items() if k is not None]
    # tuili_dict1 = {a.get('参数名称'): a.get('推理') for k,v in sankua_group_config.items() for a in v if k is not None}
    # # 推理
    # kv_pairs = [(a.get('参数名称'), a.get('推理')) for a in sankua_group_config.get(None, []) if a.get('推理')]
    # tuili_dict_rules2 = [
    #     ({a[0]: a[1] for a in kv_pairs[i:i + app_config.TUILI_SIZE]},)
    #     for i in range(0, len(kv_pairs), app_config.TUILI_SIZE)
    # ]
    # tuili_dict2 = {a.get('参数名称'): a.get('推理') for a in sankua_group_config.get(None, []) if a.get('推理')}
    # # 排除推理的默认值
    # tuili_dict = {**tuili_dict1, **tuili_dict2}
    # tuili_data = {k:v for k,v in {**default_data, **tiqu_data1}.items() if k not in tuili_dict}
    # # chunks: dict, params, rules, data
    # tuili_chunks = [(a[0] if a else None, tuili_data, a[1] if len(a)>1 else None, get_sankua_tuili_db_data(*a[0].keys())) for a in [*tuili_dict_rules1, *tuili_dict_rules2]]
    # tuili_res = process_pool.apply(tuili_thread_pool_executor, [tuili_chunks])
    # tuili_data1, tuili_data = dict_merge(*tuili_res)

    # logger.info('tuili_data1 =')
    # logger.info(json.dumps(tuili_data1, ensure_ascii=False, indent=4))
    # logger.info('推理完成')

    # 计算
    # def try_eval(*args):
    #     try:
    #         res = eval(*args)
    #         return res
    #     except Exception as e:
    #         # logger.info(f'未知函数 {args}')
    #         logger.info('args =', args[0])
    #         logger.info('计算函数运行异常：', e, '')
    # jisuan_key_dict = {a.get('参数名称'): a.get('计算') for a in sankua_group_config.get(None, []) if a.get('计算')}
    # jisuan_data = {k: try_eval(v, {**default_data, **tiqu_data1, **tuili_data1}, newmath_util) for k,v in jisuan_key_dict.items()}

    # logger.info('jisuan_data =')
    # logger.info(json.dumps(jisuan_data, ensure_ascii=False, indent=4))
    # logger.info('计算完成')

    # 绘图
    # huitu_key_dict = {a.get('参数名称'): a.get('绘图') for a in sankua_group_config.get(None, []) if a.get('绘图')}
    # huitu_data = process_pool.apply(huitu_thread_pool_executor, [(huitu_key_dict, {**tiqu_data1, **tuili_data1, **jisuan_data})])

    # logger.info('huitu_data =')
    # logger.info(json.dumps(huitu_data, ensure_ascii=False, indent=4))
    # logger.info('绘图完成')

    # for k, v in {**tiqu_data, **tuili_data, **jisuan_data, **huitu_data}.items():
    #     if k in key_map_origin_key and v is not None:
    #         content = content.replace(key_map_origin_key[k], str(v))

    # 填空 绘图 计算 推理 提取 默认
    all_data = {
        # "填空": tiankong_data,
        # "绘图": huitu_data,
        # "计算": jisuan_data,
        # "推理": tuili_data,
        "提取": tiqu_data,
        # "默认": default_data,
    }
    return key_map_origin_key, all_data


def tpl_run(tpl_content: str, file_contents: list[str], tiankong_data: dict, process_pool, *param_types: tuple):
    if param_types is None or not param_types:
        param_types = ('提取', '计算', '推理', '绘图')

    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    sankua_config = get_sankua_config(*key_map_origin_key.keys())
    sankua_group_config = defaultdict(list)
    fmt_config = {a.get('参数名称'): a.get('格式化') for a in sankua_config}
    tiankong_data = fmt_param_data(tiankong_data, fmt_config)

    # logger.info('default_data =')
    # logger.info(json.dumps(default_data, ensure_ascii=False, indent=4))
    logger.info('默认数据')
    huitu_data = {}
    jisuan_data = {}
    tuili_data = {}
    tiqu_data = {}
    default_data = {}
    # if '计算' in param_types or '推理' in param_types or '绘图' in param_types:
    default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config if a.get('参数名称')}
    default_data = fmt_param_data(default_data, fmt_config)

    for item in sankua_config:
        sankua_group_config[item.get('推理规则')].append(item)

    if '提取' in param_types:
        # 提取 { '电压等级': '电压等级' }
        tiqu_key_dict = {a.get('参数名称'): a.get('提取') for a in sankua_group_config.get(None, []) if a.get('提取')}
        tiqu_items = list(tiqu_key_dict.items())
        tiqu_chunks = [
            dict(tiqu_items[i:i + app_config.TIQU_SIZE])
            for i in range(0, len(tiqu_items), app_config.TIQU_SIZE)
        ]
        tiqu_res = process_pool.apply(tiqu_thread_pool_executor, [(file_contents, tiqu_chunks)])
        tiqu_res1 = [fmt_param_data(a, fmt_config) for a in tiqu_res]
        tiqu_data1, tiqu_data = dict_merge(*tiqu_res1)

        # logger.info('tiqu_data =')
        # logger.info(json.dumps(tiqu_data, ensure_ascii=False, indent=4))
        logger.info('提取完成')
        # 排查提取时的默认值
        if '推理' not in param_types and '推理' not in param_types and '推理' not in param_types:
            default_data = {k: v for k, v in default_data.items() if k in tiqu_data1 or k in tiankong_data}

    if '计算' in param_types:  # 计算
        jisuan_key_dict = {a.get('参数名称'): a.get('计算') for a in sankua_group_config.get(None, []) if a.get('计算')}
        jisuan_data = {k: try_eval(str(v).translate(translation_table), {**default_data, **tiqu_data1, **tiankong_data, **newmath_util}) for k, v in
                       jisuan_key_dict.items()}
        jisuan_data = fmt_param_data(jisuan_data, fmt_config)

        logger.info('jisuan_data =')
        logger.info(json.dumps(jisuan_data, ensure_ascii=False, indent=4))
        logger.info('计算完成')

    if '推理' in param_types:
        # 分组推理
        tuili_dict_rules1 = [({a.get('参数名称'): a.get('推理') for a in v}, k) for k, v in sankua_group_config.items()
                             if k is not None]
        tuili_dict1 = {a.get('参数名称'): a.get('推理') for k, v in sankua_group_config.items() for a in v if
                       k is not None}
        # 推理
        kv_pairs = [(a.get('参数名称'), a.get('推理')) for a in sankua_group_config.get(None, []) if a.get('推理')]
        tuili_dict_rules2 = [
            ({a[0]: a[1] for a in kv_pairs[i:i + app_config.TUILI_SIZE]},)
            for i in range(0, len(kv_pairs), app_config.TUILI_SIZE)
        ]
        tuili_dict2 = {a.get('参数名称'): a.get('推理') for a in sankua_group_config.get(None, []) if a.get('推理')}
        # 排除推理的默认值
        tuili_dict = {**tuili_dict1, **tuili_dict2}
        tuili_data = {k: v for k, v in {**default_data, **tiqu_data1, **jisuan_data, **tiankong_data}.items() if
                      k not in tuili_dict}
        # chunks: dict, params, rules, data
        tuili_chunks = [
            (a[0] if a else None, tuili_data, a[1] if len(a) > 1 else None, get_sankua_tuili_db_data(*a[0].keys())) for a
            in [*tuili_dict_rules1, *tuili_dict_rules2]]
        tuili_res = process_pool.apply(tuili_thread_pool_executor, [tuili_chunks])
        tuili_data1, tuili_data = dict_merge(*tuili_res)
        tuili_data1 = fmt_param_data(tuili_data1, fmt_config)
        tuili_data = fmt_param_data(tuili_data, fmt_config)

        # logger.info('tuili_data1 =')
        # logger.info(json.dumps(tuili_data1, ensure_ascii=False, indent=4))
        logger.info('推理完成')

    if '绘图' in param_types:
        huitu_key_dict = {a.get('参数名称'): a.get('绘图') for a in sankua_group_config.get(None, []) if a.get('绘图')}
        huitu_data = process_pool.apply(huitu_thread_pool_executor, [
            (huitu_key_dict, {**default_data, **tiqu_data1, **tuili_data1, **jisuan_data, **tiankong_data})])

        logger.info('huitu_data =')
        logger.info(json.dumps(huitu_data, ensure_ascii=False, indent=4))
        logger.info('绘图完成')

    # 填空 绘图 计算 推理 提取 默认
    all_data = {
        "填空": tiankong_data,
        "绘图": huitu_data,
        "计算": jisuan_data,
        "推理": tuili_data,
        "提取": tiqu_data,
        "默认": default_data,
    }
    return key_map_origin_key, all_data


def content2tpl_data(tpl_content: str):
    key_map_origin_key = {}
    default_data = {}
    # 正则表达式匹配 ${xxx}，并提取 xxx
    pattern = re.compile(r'\$\{[^}]*\}')
    all = pattern.findall(tpl_content)
    for origin_key in all:
        expression = origin_key[len(start_symbol):-len(end_symbol)].strip()
        index = expression.find('=')
        key = expression[:index] if index != -1 else expression
        key = re.sub(r'\s+', '', key)
        value = expression[index + 1:].strip() if index != -1 else ''
        if value == '':
            default_data[key] = None
        else:
            try:
                # logger.info(origin_key, value)
                value = fmt_value(value)
                # 默认值 + 默认html标签
                value = eval(value)
                default_data[key] = value
            except Exception as e:
                # logger.info('获取模板数据 error:', e)
                # logger.info(f'模板数据 error: origin_key = {origin_key} \n')
                default_data[key] = value

        key_map_origin_key[key] = [*key_map_origin_key[key], origin_key] if key in key_map_origin_key and isinstance(
            key_map_origin_key[key], list) else [origin_key]

    return key_map_origin_key, default_data


def fmt_value(val):
    if not isinstance(val, str):
        return val
    val = val.translate(translation_table)
    # 定义一个正则表达式模式，匹配整数或小数
    pattern = r'^-?[\d\s]+(\.[\d\s]+)?$'
    # 使用 re.match 检查字符串是否匹配模式
    if re.match(pattern, val):
        return val.replace(' ', '')
    return val


def tpl_tiqu_prompts(tiqu_config: dict = {}, file_contents: list[str] = []):
    tiqu_items = list(tiqu_config.items())
    tiqu_chunks = [
        dict(tiqu_items[i:i + app_config.TIQU_SIZE])
        for i in range(0, len(tiqu_items), app_config.TIQU_SIZE)
    ]
    prompts = [tiqu_prompt(file_content, tiqu_config) for file_content in file_contents for tiqu_config in tiqu_chunks]

    return prompts


def get_tpl_data(tpl_name='带电跨越110kV牌林线专项施工方案.html'):
    tpl_path = Path(f'app/static/{tpl_name}').resolve()
    with open(tpl_path, "r", encoding="utf-8") as f:
        tpl_content = f.read()
        key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
        return tpl_content, key_map_origin_key, tpl_default_data
    return '', {}, {}


def get_tpl_config(tpl_name='带电跨越110kV牌林线专项施工方案.html'):
    tpl_content, key_map_origin_key, tpl_default_data = get_tpl_data(tpl_name)
    if not tpl_content:
        return tpl_content, key_map_origin_key, tpl_default_data, {}, {}

    sankua_config = get_sankua_config(*key_map_origin_key.keys())
    # sankua_group_config = defaultdict(list)
    # for item in sankua_config:
    #     sankua_group_config[item.get('推理规则')].append(item)
    return tpl_content, key_map_origin_key, tpl_default_data, sankua_config


def tpl_jisuan(jisuan_config={}, data={}):
    jisuan_data = {k: try_eval(str(v).translate(translation_table), {**data, **newmath_util}) for k, v in jisuan_config.items()}
    # jisuan_data = fmt_param_data(jisuan_data, fmt_config)

    # logger.info('jisuan_data =')
    # logger.info(json.dumps(jisuan_data, ensure_ascii=False, indent=4))
    # logger.info('计算完成')
    return jisuan_data


def tpl_tuili_prompts(tuili_config={}, data={}):
    tuili_group_config = defaultdict(list)
    for k, v in tuili_config.items():
        tuili_group_config[v[1]].append((k, v[0]))
    # 分组推理
    tuili_dict_rules1 = [({a[0]: a[1] for a in v}, k) for k, v in tuili_group_config.items() if k is not None]
    tuili_dict1 = {a[0]: a[1] for k, v in tuili_group_config.items() for a in v if k is not None}
    # 推理
    kv_pairs = [(a[0], a[1]) for a in tuili_group_config.get(None, ()) if len(a) > 1]
    tuili_dict_rules2 = [
        ({a[0]: a[1] for a in kv_pairs[i:i + app_config.TUILI_SIZE]},)
        for i in range(0, len(kv_pairs), app_config.TUILI_SIZE)
    ]
    tuili_dict2 = {a[0]: a[1] for a in tuili_group_config.get(None, []) if len(a) > 1}
    # 排除推理的默认值
    tuili_dict = {**tuili_dict1, **tuili_dict2}
    tuili_data = {k: v for k, v in data.items() if k not in tuili_dict}
    # chunks: dict, params, rules, data
    tuili_prompts = [
        tuili_prompt(a[0] if a else None, tuili_data, a[1] if len(a) > 1 else None, get_sankua_tuili_db_data(*a[0].keys()))
        for a in [*tuili_dict_rules1, *tuili_dict_rules2]]

    return tuili_prompts


def tpl_huitu(huitu_config={}, data={}, process_pool=None):
    if process_pool is None:
        return {}

    huitu_data = process_pool.apply(huitu_thread_pool_executor, [(huitu_config, data)])
    return


def tpl_tiqu(tpl_content: str, file_contents: list[str], tiankong_data: dict, config_filename: str, process_pool):
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())
    fmt_config = {a.get('参数名称'): a.get('格式化') for a in sankua_config}

    # logger.info('default_data =')
    # logger.info(json.dumps(default_data, ensure_ascii=False, indent=4))
    logger.info('默认数据')
    default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config if a.get('参数名称')}

    default_data = fmt_param_data(default_data, fmt_config)
    tiankong_data = {k: v for k, v in tiankong_data.items() if k in default_data}

    # 提取 { '电压等级': '电压等级' }
    tiqu_key_dict = {a.get('参数名称'): a.get('提取') for a in sankua_config if a.get('提取')}
    tiqu_items = list(tiqu_key_dict.items())
    tiqu_chunks = [
        dict(tiqu_items[i:i + app_config.TIQU_SIZE])
        for i in range(0, len(tiqu_items), app_config.TIQU_SIZE)
    ]
    tiqu_res = process_pool.apply(tiqu_thread_pool_executor, [(file_contents, tiqu_chunks)])
    tiqu_res1 = [fmt_param_data(a, fmt_config) for a in tiqu_res]
    tiqu_data1, tiqu_data = dict_merge(*tiqu_res1)

    # logger.info('tiqu_data =')
    # logger.info(json.dumps(tiqu_data, ensure_ascii=False, indent=4))
    logger.info('提取完成')
    # 排查提取时的默认值
    default_data = {k: v for k, v in default_data.items() if k in tiqu_data1 or k in tiankong_data}

    # 填空 绘图 计算 推理 提取 默认
    all_data = {
        "填空": tiankong_data,
        "提取": tiqu_data,
        "默认": default_data,
    }
    return key_map_origin_key, all_data


def tpl_tiqu_v7(tpl_content: str, file_infos: list, tiankong_data: dict, config_filename: str, process_pool, taskId):
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    # TEST: 手动添加key
    # key_map_origin_key['现场勘察记录'] = None
    # key_map_origin_key['杆塔明细表'] = None
    
    sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())
    fmt_config = {a.get('参数名称'): a.get('格式化') for a in sankua_config if a.get('格式化')}
    
    # 格式和父文本处理
    fwb_expression_map = {a.get('参数名称'):a.get('父文本格式') for a in sankua_config if a.get('参数名称') and a.get('父文本格式')}
    new_file_infos = layerouted_fwbgs(process_pool, file_infos, fwb_expression_map)

    logger.info('默认数据start')
    default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config if a.get('参数名称')}
    default_data = fmt_param_data(default_data, fmt_config)
    # logger.info('default_data =')
    # logger.info(json.dumps(default_data, ensure_ascii=False, indent=4))
    logger.info('默认数据end')

    logger.info('填空start')
    tiankong_data = {k: v for k, v in tiankong_data.items() if k in default_data}
    logger.info('填空end')

    logger.info('提取start')
    # 提取支持的类型：python, tiqu_prompt, function
    tiqu_config = [a for a in sankua_config if a.get('参数名称') and a.get('提取')]
    tiqu_dict = {a.get('参数名称'): a.get('提取') for a in tiqu_config}
    tiqu_type_group = tpl_config_group(tiqu_config, '类型')
    # python脚本执行
    tiqu_python_data = {a.get('参数名称'):try_eval(str(a.get('提取')).translate(translation_table), {**default_data, **tiankong_data}) for a in tiqu_type_group.get('python', [])}
    # function
    function_config = tiqu_type_group.get('function', [])
    layerouted_gtmxb_index, layerouted_gtmxb_key, layerouted_gtmxb_value = next(((i, a.get('参数名称'), a.get('提取')) for i,a in enumerate(function_config) if 'layerouted_gtmxb' in a.get('提取')), (None, None, None))
    if layerouted_gtmxb_index is not None:
        function_config.pop(layerouted_gtmxb_index)
    tiqu_function_data = {a.get('参数名称'):try_eval(str(a.get('提取')).translate(translation_table), {**default_data, **tiqu_python_data, **tiankong_data, '_files': file_infos, **layerouted_util}) for a in function_config}
    # 提示词提取
    tiqu_prompt_dict = {a.get('参数名称'): a.get('提取') for a in [*tiqu_type_group.get('tiqu_prompt', []), *tiqu_type_group.get(None, [])]}
    tiqu_prompt_items = list(tiqu_prompt_dict.items())
    tiqu_prompt_chunks = [
        dict(tiqu_prompt_items[i:i + app_config.TIQU_SIZE])
        for i in range(0, len(tiqu_prompt_items), app_config.TIQU_SIZE)
    ]
    # 文本切割
    file_contents = workflow_clip_contents.main([a.get('content') for a in new_file_infos if a.get('content')]).get('result', [])
    
    tiqu_prompt_data = process_pool.apply(tiqu_thread_pool_executor, [(file_contents, tiqu_prompt_chunks, taskId)])
    tiqu_prompt_data1 = [fmt_param_data(a, fmt_config) for a in tiqu_prompt_data]
    tiqu_prompt_merge1, tiqu_prompt_merge = dict_merge(*tiqu_prompt_data1)
    tiqu_data = {**tiqu_prompt_merge1, **tiqu_python_data, **tiqu_function_data}
    # logger.info('tiqu_data =')
    # logger.info(json.dumps(tiqu_data, ensure_ascii=False, indent=4))
    if layerouted_gtmxb_value:
        gtmxb_value = try_eval(layerouted_gtmxb_value, {**default_data, **tiqu_data, **tiankong_data, '_files': file_infos, **layerouted_util})
        tiqu_data[layerouted_gtmxb_key] = gtmxb_value
    loss_keys = [k for k, v in tiqu_dict.items() if k not in tiqu_data]
    
    logger.info(f'提取loss_keys = {json.dumps(loss_keys, ensure_ascii=False, indent=4)}' )
    logger.info('提取end')
    
    # 只返回提取和填空的默认值
    default_data = {k: v for k, v in default_data.items() if k in tiqu_data or k in tiankong_data}

    # 填空 绘图 计算 推理 提取 默认
    all_data = {
        "填空": tiankong_data,
        "提取": tiqu_data,
        "默认": default_data,
    }
    return key_map_origin_key, all_data

def tpl_tuili(tpl_content: str, tiankong_data: dict, config_filename: str, process_pool,scheme_type:str):
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())

    fmt_config = {a.get('参数名称'): a.get('格式化') for a in sankua_config}
    default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config if a.get('参数名称')}
    default_data = fmt_param_data(default_data, fmt_config)

    loss_keys = [k for k, v in key_map_origin_key.items() if k not in default_data]
    logger.info('loss_keys = ', loss_keys, '')
    sankua_group_config = defaultdict(list)
    tiankong_data = fmt_param_data(tiankong_data, fmt_config)
    # logger.info('default_data =')
    # logger.info(json.dumps(default_data, ensure_ascii=False, indent=4))
    logger.info('默认数据')

    for item in sankua_config:
        sankua_group_config[item.get('推理规则')].append(item)

    def extract_vars(expr):
        # 解析表达式并提取变量名
        try:
            tree = ast.parse(expr, mode='eval')
            return sorted({node.id for node in ast.walk(tree) if isinstance(node, ast.Name)})
        except Exception as e:
            logger.info(f"提取变量失败：{e}")
            return []
        
    logger.info('计算开始')
    jisuan_key_dict = {a.get('参数名称'): a.get('计算') for a in sankua_group_config.get(None, []) if a.get('计算')}

    jisuan_data = {k: try_eval(str(v).translate(translation_table), {**default_data, **tiankong_data, **newmath_util}) for k, v in jisuan_key_dict.items()}
    jisuan_data = fmt_param_data(jisuan_data, fmt_config)
    jisuan_keys_loss = [k for k, v in jisuan_key_dict.items() if k not in jisuan_data]
    logger.info('jisuan_keys_loss = ', jisuan_keys_loss)
    logger.info('jisuan_data =')
    logger.info(json.dumps(jisuan_data, ensure_ascii=False, indent=4))
    logger.info('计算完成')

    # 分组推理
    logger.info('推理开始')
    tuili_dict_rules1 = [({a.get('参数名称'): a.get('推理') for a in v}, k) for k, v in sankua_group_config.items() if
                         k is not None]
    tuili_dict1 = {a.get('参数名称'): a.get('推理') for k, v in sankua_group_config.items() for a in v if k is not None}
    # 推理
    kv_pairs = [(a.get('参数名称'), a.get('推理')) for a in sankua_group_config.get(None, []) if a.get('推理')]
    tuili_dict_rules2 = [
        ({a[0]: a[1] for a in kv_pairs[i:i + app_config.TUILI_SIZE]},)
        for i in range(0, len(kv_pairs), app_config.TUILI_SIZE)
    ]
    tuili_dict2 = {a.get('参数名称'): a.get('推理') for a in sankua_group_config.get(None, []) if a.get('推理')}
    # 排除推理的默认值
    tuili_dict = {**tuili_dict1, **tuili_dict2}
    tuili_data = {k: v for k, v in {**default_data, **jisuan_data, **tiankong_data}.items() if k not in tuili_dict}
    # chunks: dict, params, rules, data
    tuili_chunks = [(a[0] if a else None, tuili_data, a[1] if len(a) > 1 else None, get_sankua_tuili_db_data(*a[0].keys()))
                    for a in [*tuili_dict_rules1, *tuili_dict_rules2]]
    tuili_res = process_pool.apply(tuili_thread_pool_executor, [tuili_chunks])
    tuili_res1 = [fmt_param_data(a,fmt_config) for a in tuili_res]
    tuili_data1, tuili_data = dict_merge(*tuili_res1)
    tuili_keys_loss = [k for k, v in tuili_dict.items() if k not in tuili_data1]
    logger.info('tuili_keys_loss = ', tuili_keys_loss)
    logger.info('tuili_data =')
    logger.info(json.dumps(tuili_data1, ensure_ascii=False, indent=4))
    logger.info('推理完成')
    
    # 绘图
    logger.info('绘图开始')
    huitu_key_dict = {a.get('参数名称'): a.get('绘图') for a in sankua_group_config.get(None, []) if a.get('绘图')}
    huitu_data = process_pool.apply(huitu_thread_pool_executor, [
        (huitu_key_dict, {**default_data, **tuili_data1, **jisuan_data, **tiankong_data})])
    huitu_keys_loss = [k for k, v in huitu_key_dict.items() if k not in huitu_data]
    logger.info('huitu_keys_loss = ', huitu_keys_loss)
    logger.info('huitu_data =')
    logger.info(json.dumps(huitu_data, ensure_ascii=False, indent=4))
    logger.info('绘图完成')

    logger.info("计算书开始")
    count_param = {**default_data,**tuili_data,**huitu_key_dict,**tiankong_data}
    if scheme_type=="跨输电线":
        scheme_type="1"
    elif scheme_type=="跨铁路":
        scheme_type="2"
    else:
        scheme_type="3"
    count_param.update({"type": scheme_type})
    # count_param.update({"type":scheme_type,"paramName":"计算参数","paramValue":"50"})
    jisuanshu_data = process_pool.apply(count_set,(count_param,))


    logger.info("jisuanshu_data =")
    logger.info(json.dumps(jisuanshu_data,ensure_ascii=False,indent=4))
    jisuan_data = {**jisuan_data,**jisuanshu_data}
    logger.info('计算书完成')
    
    # 表格
    def try_eval_table(*args):
        try:
            res = eval(*args)
            return res
        except Exception as e:
            # logger.info(f'未知函数 {args}')
            logger.info('args =', args[0])
            logger.info('表格函数运行异常：', e, '')

    logger.info('表格开始')
    table_key_dict = {a.get('参数名称'): a.get('表格') for a in sankua_group_config.get(None, []) if a.get('表格')}

    table_data = {k: try_eval_table(v, {**default_data, **tuili_data, **jisuan_data, **huitu_data, **tiankong_data}, table_util) for k, v in table_key_dict.items()}
    table_data = fmt_param_data(table_data, fmt_config)
    table_keys_loss = [k for k, v in table_key_dict.items() if k not in table_data]
    logger.info('table_keys_loss = ', table_keys_loss)
    logger.info('table_data =')
    logger.info(json.dumps(table_data, ensure_ascii=False, indent=4))
    logger.info('表格完成')

    # 填空 绘图 计算 推理 提取 默认
    all_data = {
        "填空": tiankong_data,
        "绘图": huitu_data,
        "计算": jisuan_data,
        "推理": tuili_data,
        "表格": table_data,
        # "提取": tiqu_data,
        "默认": default_data,
    }
    return key_map_origin_key, all_data

TUILI_MIN_PROGRESS = 40
TUILI_MAX_PROGRESS = 90
def tpl_tuili_v7(tpl_content: str, tiankong_data: dict, config_filename: str, process_pool, scheme_type: str, progress_callback=None):
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': TUILI_MIN_PROGRESS, 'message': '计算中...'})
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())

    fmt_config = {a.get('参数名称'): a.get('格式化') for a in sankua_config if a.get('格式化')}
    default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config if a.get('参数名称')}
    default_data = fmt_param_data(default_data, fmt_config)

    loss_keys = [k for k, v in key_map_origin_key.items() if k not in default_data]
    logger.info(f'loss_keys = {loss_keys} ')
    tiankong_data = fmt_param_data(tiankong_data, fmt_config)
    # logger.info('default_data =')
    # logger.info(json.dumps(default_data, ensure_ascii=False, indent=4))
    logger.info('默认数据')

    logger.info('计算开始')
    jisuan_key_dict = {a.get('参数名称'): a.get('计算') for a in sankua_config if a.get('计算')}
    jisuan_data = {k: try_eval(str(v).translate(translation_table), {**default_data, **tiankong_data, **newmath_util}) for k, v in jisuan_key_dict.items()}
    jisuan_data = fmt_param_data(jisuan_data, fmt_config)
    jisuan_keys_loss = [k for k, v in jisuan_key_dict.items() if k not in jisuan_data]
    logger.info(f'jisuan_keys_loss = {jisuan_keys_loss}')
    logger.info('jisuan_data =')
    logger.info(json.dumps(jisuan_data, ensure_ascii=False, indent=4))
    logger.info('计算完成')
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': 50, 'message': '推理中...'})
        
    # 分组推理
    logger.info('推理开始')
    tuili_config = [a for a in sankua_config if a.get('参数名称') and a.get('推理')]
    tuili_dict = {a.get('参数名称'):a.get('推理') for a in tuili_config }
    tuili_rule_group = tpl_config_group(tuili_config, '推理规则')
    tuili_dict_rules1 = [({a.get('参数名称'): a.get('推理') for a in v}, k) for k, v in tuili_rule_group.items() if k]
    # 提取支持的类型：python, tuili_prompt
    tuili_type_group = tpl_config_group(tuili_config, '类型')
    # python脚本执行
    tuili_python_data = {a.get('参数名称'):try_eval(str(a.get('推理')).translate(translation_table), {**default_data, **jisuan_data, **tiankong_data, **base_type_util}) for a in tuili_type_group.get('python', [])}
    # 推理
    tuili_dict1 = {a.get('参数名称'):a.get('推理') for a in [*tuili_type_group.get('tuili_prompt', []), *tuili_type_group.get(None, [])]}
    tuili_prompt_items = list(tuili_dict1.items())
    tuili_dict_rules2 = [
        (dict(tuili_prompt_items[i:i + app_config.TUILI_SIZE]), None)
        for i in range(0, len(tuili_prompt_items), app_config.TUILI_SIZE)
    ]
    # 排除推理的默认值
    tuili_input_data = {k: v for k, v in {**default_data, **jisuan_data, **tuili_python_data, **tiankong_data}.items() if k not in tuili_config}
    # chunks: tuili_config, data, rules, db_data
    tuili_chunks = [(a[0] if a else None, tuili_input_data, a[1] if len(a) > 1 else None, get_sankua_tuili_db_data(*a[0].keys()))
                    for a in [*tuili_dict_rules1, *tuili_dict_rules2]]
    tuili_res = process_pool.apply(tuili_thread_pool_executor, [tuili_chunks])
    tuili_res1 = [fmt_param_data(a, fmt_config) for a in tuili_res]
    tuili_prompt_merge1, tuili_prompt_merge = dict_merge(*tuili_res1)
    tuili_data = {**tuili_python_data, **tuili_prompt_merge1}
    tuili_keys_loss = [k for k, v in tuili_dict.items() if k not in tuili_data]
    logger.info(f'tuili_keys_loss = {tuili_keys_loss}')
    logger.info('tuili_data =')
    logger.info(json.dumps(tuili_data, ensure_ascii=False, indent=4))
    logger.info('推理完成')
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': 70, 'message': '绘图中...'})
        
    # 绘图
    logger.info('绘图开始')
    huitu_key_dict = {a.get('参数名称'): a.get('绘图') for a in sankua_config if a.get('绘图')}
    huitu_data = process_pool.apply(huitu_thread_pool_executor, [
        (huitu_key_dict, {**default_data, **jisuan_data, **tuili_data, **tiankong_data})])
    huitu_keys_loss = [k for k, v in huitu_key_dict.items() if k not in huitu_data]
    logger.info(f'huitu_keys_loss = {huitu_keys_loss}')
    logger.info('huitu_data =')
    logger.info(json.dumps(huitu_data, ensure_ascii=False, indent=4))
    logger.info('绘图完成')
    
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': 80, 'message': '生成计算书中...'})
    logger.info("计算书开始")
    count_param = {**default_data, **jisuan_data, **tuili_data, **tiankong_data}
    if scheme_type == "跨输电线":
        scheme_type = "1"
    elif scheme_type == "跨铁路":
        scheme_type = "2"
    else:
        scheme_type = "3"
    count_param.update({"type": scheme_type})
    # count_param.update({"type":scheme_type,"paramName":"计算参数","paramValue":"50"})
    jisuanshu_data = process_pool.apply(count_set, (count_param,))

    logger.info("jisuanshu_data =")
    logger.info(json.dumps(jisuanshu_data, ensure_ascii=False, indent=4))
    jisuan_data = {**jisuan_data, **jisuanshu_data}
    logger.info('计算书完成')
    
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': 85, 'message': '生成表格中...'})
    # 表格
    logger.info('表格开始')
    table_key_dict = {a.get('参数名称'): a.get('表格') for a in sankua_config if a.get('表格')}

    table_data = {
        k: try_eval(str(v).translate(translation_table), {**default_data, **jisuan_data, **tuili_data, **huitu_data, **tiankong_data, **table_util})
        for k, v in table_key_dict.items()}
    table_data = fmt_param_data(table_data, fmt_config)
    table_keys_loss = [k for k, v in table_key_dict.items() if k not in table_data]
    logger.info(f'table_keys_loss = {table_keys_loss}' )
    logger.info('table_data =')
    logger.info(json.dumps(table_data, ensure_ascii=False, indent=4))
    logger.info('表格完成')
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': TUILI_MAX_PROGRESS, 'message': '生成表格完成...'})
    # 填空 绘图 计算 推理 提取 默认
    all_data = {
        "填空": tiankong_data,
        "绘图": huitu_data,
        "计算": jisuan_data,
        "推理": tuili_data,
        "表格": table_data,
        # "提取": tiqu_data,
        "默认": default_data,
    }
    return key_map_origin_key, all_data

def generic_request(
        url: str,
        method: str = "GET",
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: int = 10,
) -> Union[Dict[str, Any], None]:
    """
    通用的接口请求函数，支持 GET/POST/PUT/PATCH/DELETE 方法。

    Args:
        url: 请求的 URL 地址。
        method: HTTP 方法，默认为 "GET"。
        params: 查询参数（仅 GET 请求使用），字典格式。
        data: 表单数据（POST/PUT/PATCH 使用），字典格式。
        json: JSON 数据（POST/PUT/PATCH 使用），字典格式。
        headers: 请求头，字典格式。
        timeout: 请求超时时间（秒），默认为 10。

    Returns:
        成功时返回 JSON 格式的响应数据，失败时返回 None。
    """
    try:
        # 统一小写处理方法名
        method = method.upper()

        # 默认请求头（可根据需要扩展）
        if headers is None:
            headers = {"Content-Type": "application/json"}

        # 根据方法类型选择请求方式
        if method == "GET":
            response = requests.get(url, params=params, headers=headers, timeout=timeout)
        elif method in ["POST", "PUT", "PATCH"]:
            # 优先使用 json 参数，其次使用 data
            if json is not None:
                response = requests.request(method, url, json=json, headers=headers, timeout=timeout)
            elif data is not None:
                response = requests.request(method, url, data=data, headers=headers, timeout=timeout)
            else:
                raise ValueError("POST/PUT/PATCH 请求必须提供 data 或 json 参数")
        elif method == "DELETE":
            response = requests.delete(url, headers=headers, timeout=timeout)
        else:
            raise ValueError(f"不支持的 HTTP 方法: {method}")

        # 检查响应状态码
        response.raise_for_status()
        return response.json()  # 返回 JSON 格式的响应数据

    except requests.exceptions.RequestException as e:
        logger.error(f"请求失败: {e}")
        return None
    except ValueError as e:
        logger.error(f"参数错误: {e}")
        return None
if __name__ == '__main__':
    pass


