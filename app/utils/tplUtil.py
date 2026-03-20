# 模板引擎
import ast
import json
import logging
import os
import re
import time
from collections import defaultdict
from typing import Optional, Dict, Any, Union

import requests
from pathlib import Path
from app.utils.fmtUtil import remove_units_except_special_shapes
from app.config.extract_config import EXTRACT_CONFIG
from app.config.field_rules import FIELD_RULES
from app.extensions.registry_plugin import REGISTRY, load_plugins, detect_and_run_plugins_v2
from app.services.home_service import apply_formula
from app.utils.baseUtil import bimports, bpath, try_eval
from app.utils.build_all_data import align_options_excluding_selected, fill_options_from_config
from app.utils.sankuaUtil import huitu_thread_pool_executor, tiqu_prompt, tiqu_thread_pool_executor, tuili_prompt, \
    tuili_thread_pool_executor, count_set, ocr_thread_pool_executor
from app.utils.tableUtil import pick_lin_shi_heng_liang_version
from app.utils.tableUtil import render_table
from app.utils.workflow_scripts import dict_merge
from configs import app_config
from configs.index import get_sankua_config, get_sankua_tuili_db_data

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
                logger.info(f'[fmt_param_data] 排除不满足格式的:{k}{a1}{fmt_config[k]}')
                continue
            data1[k] = a1

    return data1


def tpl_config_group(config: list, group_key: str | None) -> dict[str | None, list[dict]]:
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
        jisuan_data = {k: try_eval(str(v).translate(translation_table),
                                   {**default_data, **tiqu_data1, **tiankong_data, **newmath_util}) for k, v in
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
            (a[0] if a else None, tuili_data, a[1] if len(a) > 1 else None, get_sankua_tuili_db_data(*a[0].keys())) for
            a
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
    jisuan_data = {k: try_eval(str(v).translate(translation_table), {**data, **newmath_util}) for k, v in
                   jisuan_config.items()}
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
        tuili_prompt(a[0] if a else None, tuili_data, a[1] if len(a) > 1 else None,
                     get_sankua_tuili_db_data(*a[0].keys()))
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


def _try_eval_table(expr: str, base_ctx: dict):
    """
    与之前 eval(expr, ctx, table_util) 等价：
    - globals = base_ctx（参数池），并额外提供别名 ctx/context 指向同一池
    - locals  = table_util（render_table/from_table/pick 等）
    """
    if not isinstance(expr, str) or not expr.strip():
        return None
    locals_env = getattr(table_util, '__dict__', table_util)
    # 不修改原字典，临时做一份 globals 并补充别名
    globals_env = dict(base_ctx)
    globals_env.setdefault('ctx', base_ctx)
    globals_env.setdefault('context', base_ctx)
    return eval(expr, globals_env, locals_env)


def eval_tables(stage_name: str,
                san_kua_config: list[dict],
                ctx_sources: dict,
                translation_table,
                fmt_config) -> dict:
    logger.info(f'表格start - {stage_name}')

    # 读取所有配置了【表格】表达式的行
    table_key_dict = {a.get('参数名称'): a.get('表格')
                      for a in san_kua_config if a.get('表格') and a.get('类型') == 'function'}

    # 统一上下文与求值
    table_data = {}
    for k, expr in table_key_dict.items():
        try:
            code = str(expr).translate(translation_table)
            # 统一走专用入口，兼容 render_table / 旧有 table_xxx
            val = _try_eval_table(code, ctx_sources)
            table_data[k] = val
        except Exception as e:
            logger.error(f'[表格函数异常][{stage_name}] {k} = {e}')

    # 格式化与缺失项统计
    table_data = fmt_param_data(table_data, fmt_config)
    table_keys_loss = [k for k in table_key_dict.keys() if k not in table_data]

    logger.info(f'table_keys_loss({stage_name}) = {table_keys_loss}')
    logger.info(f'table_data({stage_name})')
    logger.info(f'表格end - {stage_name}', )
    return table_data


def eval_functions(stage_name: str,
                   sankua_config: list[dict],
                   ctx_sources: dict,
                   translation_table,
                   fmt_config,
                   only_missing_keys: set[str] | None = None) -> dict:
    """
    逐项执行 类型=function 的【提取】表达式。
    - only_missing_keys: 若提供，则仅计算这些 key（例如只补缺失）
    """
    logger.info(f'function start - {stage_name}')

    func_rows = [a for a in sankua_config
                 if a.get('参数名称') and a.get('提取') and a.get('类型') == 'function'
                 and (only_missing_keys is None or a.get('参数名称') in only_missing_keys)]

    out = {}
    for row in func_rows:
        k, expr = row['参数名称'], row['提取']
        try:
            code = str(expr).translate(translation_table)
            val = try_eval(code, ctx_sources)
            out[k] = val
        except Exception as e:
            logger.error('[function异常][%s] %s = %s', stage_name, k, e)

    out = fmt_param_data(out, fmt_config)
    logger.info(f'function end - {stage_name}')
    return out


def _parse_plugin_binding(raw: str) -> dict | None:
    # 形如 "plugin:emergency_team_v7" 或 "plugin:site_survey_v6"
    raw = (raw or "").strip()
    if not raw.startswith("plugin:"):
        return None
    return {"plugin": raw[len("plugin:"):].strip(), "args": {}}


def _propagate_binding(auto_binding: dict, auto_keys: set) -> dict:
    """
    “锚点扩散”：
      只要某插件在本批字段中有任意一个显式绑定（plugin:xxx），
      就把它能提供的其它字段（与 auto_keys 的交集）也视作绑定到该插件，
      这样你只需在某个代表性字段配一次 plugin:xxx，整组字段都由该插件写入。
    """
    # 确保插件已加载
    if not REGISTRY:
        load_plugins("app.extensions.plugin")

    bound_pids = {cfg.get("plugin") for cfg in auto_binding.values() if isinstance(cfg, dict) and cfg.get("plugin")}
    for pid in bound_pids:
        plug = REGISTRY.get(pid)
        if not plug:
            continue
        for k in (plug.provides & auto_keys):
            auto_binding.setdefault(k, {"plugin": pid, "args": {}})
    return auto_binding


def make_ctx_for_project_team(file_infos: list[dict], scheme_type: str) -> dict:
    """
    入参 file_infos：即 v8 的 metadata.filesInfo 列表，每项形如：
      {
        "url": "D:/owl/uploadPath/profile/2025/09/08/xxx.docx",
        "name": "1、现场勘察记录.docx",
        "desc": "750471c7...",
        "id": "...",
        "ext": "docx",
        "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "size": 888885,
        # （可选）"rawBytes": b"..."
      }

    返回 ctx：{"scene": scheme_type, "batch_files": [...]}，供主插件使用。
    - 必要字段：name / ext / url
    - 保留 rawBytes（若存在）
    - 透传 id/desc/type/size（可选，不影响解析）
    """

    def pick_name(fi: Dict) -> str:
        url = fi.get("url") or ""
        return (
                fi.get("name")
                or fi.get("displayName")
                or fi.get("filename")
                or (os.path.basename(url) if url else "unknown.docx")
        )

    def norm_ext(fi: Dict) -> str:
        ext = (fi.get("ext") or "").strip().lower()
        if not ext:
            # 从 name/url 推断
            cand = fi.get("name") or fi.get("url") or ""
            _, ext2 = os.path.splitext(cand)
            if ext2:
                return ext2.lower()
            return ".docx"
        # v8 的 ext 多为 "docx" 这类无点后缀，这里统一成带点
        return ext if ext.startswith(".") else f".{ext}"

    batch_files: list[Dict] = []
    for fi in (file_infos or []):
        if not isinstance(fi, dict):
            continue

        item = {
            "name": pick_name(fi),
            "ext": norm_ext(fi),
            "url": fi.get("url"),
        }

        # 可选直读：保留 rawBytes
        if "rawBytes" in fi:
            item["rawBytes"] = fi["rawBytes"]

        # 透传一些辅助字段（不影响主解析）
        for k in ("id", "desc", "type", "size"):
            if k in fi:
                item[k] = fi[k]

        batch_files.append(item)

    return {"scene": scheme_type, "batch_files": batch_files}


def tpl_tiqu_v8(tpl_content: str, file_infos: list, tiankong_data: dict, config_filename: str, process_pool, taskId,
                metadata=None, scheme_type=None):
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    # TEST: 手动添加key
    # key_map_origin_key['现场勘察记录'] = None
    # 1、根据类型读取配置表信息
    sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())
    fmt_config = {a.get('参数名称'): a.get('格式化') for a in sankua_config if a.get('格式化')}

    sankua_dict = {item["参数名称"]: item.get("默认值") for item in sankua_config if item.get("参数名称")}

    # # 2、处理file_infos，添加映射关系 在“父文本格式处理”前：为文件贴上显示名,这里主要是为了处理固定文件的场景
    # file_infos = attach_display_names(file_infos, metadata)

    # 3、这段逻辑处理自动匹配文件,使用插件的方式，如果有固定文件注册对应的插件即可，无需调整这里代码
    logger.info("独立文件自动识别参数-start")
    total_start = time.time()
    auto_items = [a for a in sankua_config if (a.get('类型') or '').strip() == 'backend_auto_calc']
    # 需要自动识别的参数
    auto_keys = {a['参数名称'] for a in auto_items if a.get('参数名称')}

    # 解析“提取”列的 plugin 绑定（锚点）
    auto_binding = {}
    for a in auto_items:
        b = _parse_plugin_binding(a.get('提取') or '')
        if b:
            auto_binding[a['参数名称']] = b

    # 锚点扩散：一行绑定，全组跟随
    auto_binding = _propagate_binding(auto_binding, auto_keys)

    # 准备上下文
    ctx = make_ctx_for_project_team(file_infos, scheme_type)

    auto_calc_data = {}
    if auto_keys:
        # 特殊配置优先处理
        if scheme_type in EXTRACT_CONFIG:
            plugins = EXTRACT_CONFIG.get(scheme_type, {}).get('plugins', {})
            priorities = EXTRACT_CONFIG.get(scheme_type, {}).get('priorities', {})
            # 遍历执行插件
            for plugin_id, fields in plugins.items():
                plug = REGISTRY.get(plugin_id)
                if not plug:
                    continue

                plugin_keys = plug.provides & auto_keys & set(fields)
                if not plugin_keys:
                    continue

                # 生成插件绑定变量
                bindings = {key: {'plugin': plugin_id} for key in plugin_keys}

                plugin_data = detect_and_run_plugins_v2(
                    # 调高识别阈值，进一步降低误判，默认设置为 0.7
                    file_infos, plugin_keys, binding=bindings, ctx=ctx, threshold=0.7
                )

                # 根据priorities优先级配置判断取值，key如果无旧值，直接赋值，如果已有值，再与配置项比对判断是否覆盖旧值
                for key, new_value in plugin_data.items():
                    if key not in auto_calc_data:
                        # 如果旧值不存在，直接使用新值
                        auto_calc_data[key] = new_value
                        # 记录绑定关系
                        auto_binding[key] = {'plugin': plugin_id}
                    else:
                        # 如果旧值已存在，根据优先级判断是否覆盖
                        old_plugin_id = auto_binding.get(key, {}).get('plugin') if key in auto_binding else None
                        new_plugin_id = plugin_id

                        should_replace = _should_replace_by_priority(
                            key, old_plugin_id, new_plugin_id, priorities
                        )
                        if should_replace:
                            auto_calc_data[key] = new_value
                            auto_binding[key] = {'plugin': plugin_id}

                ctx.update(auto_calc_data)

            # 处理完成后排除掉已获取到值的配置项
            auto_keys = auto_keys - auto_calc_data.keys()
            # 同时从auto_bindings中移除已获取到值的字段
            for key in auto_calc_data.keys():
                if key in auto_binding:
                    del auto_binding[key]

        rest_data = detect_and_run_plugins_v2(
            file_infos, auto_keys, binding=auto_binding, ctx=ctx, threshold=0.75
        )
        auto_calc_data.update(rest_data)

        # 统一格式化单位
        auto_calc_data = fmt_param_data(auto_calc_data, fmt_config)
        # 更新提取从固定文件提取到的参数
        sankua_dict.update(auto_calc_data)
        ctx.update(auto_calc_data)

        total_time = time.time() - total_start
        logger.info(f"独立文件自动识别参数完成-end，总耗时: {total_time:.3f}秒")

    # 4、格式和父文本处理
    # fwb_expression_map = {a.get('参数名称'):a.get('父文本格式') for a in sankua_config if a.get('参数名称') and a.get('父文本格式')}
    # new_file_infos = layerouted_fwbgs_v8(process_pool, file_infos, fwb_expression_map)

    logger.info('默认数据start')
    default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config
                    if a.get('参数名称') and a.get('默认值') != 'default'}
    default_data = fmt_param_data(default_data, fmt_config)
    # logger.info('default_data =')
    # logger.info(json.dumps(default_data, ensure_ascii=False, indent=4))
    logger.info('默认数据end')

    # 4、处理填空也就是用户自己上传的Excel参数，这一版暂时无（2025-08-29）
    logger.info('填空start')
    tiankong_data = {k: v for k, v in tiankong_data.items() if k in default_data}
    logger.info('填空end')

    # 5、提示词提取（大模型）
    logger.info('提取start')
    # 提取支持的类型：python, tiqu_prompt, function
    tiqu_config = [a for a in sankua_config if a.get('参数名称') and a.get('提取')]
    tiqu_dict = {a.get('参数名称'): a.get('提取') for a in tiqu_config}
    tiqu_type_group = tpl_config_group(tiqu_config, '类型')
    # python脚本执行
    tiqu_python_data = {
        a.get('参数名称'): try_eval(str(a.get('提取')).translate(translation_table), {**default_data, **tiankong_data})
        for a in tiqu_type_group.get('python', [])}

    # 提示词提取
    tiqu_prompt_dict = {a.get('参数名称'): a.get('提取') for a in
                        [*tiqu_type_group.get('tiqu_prompt', []), *tiqu_type_group.get(None, [])]}
    tiqu_prompt_items = list(tiqu_prompt_dict.items())
    tiqu_prompt_chunks = [
        dict(tiqu_prompt_items[i:i + app_config.TIQU_SIZE])
        for i in range(0, len(tiqu_prompt_items), app_config.TIQU_SIZE)
    ]
    # # 文本切割
    # file_contents = workflow_clip_contents.main([a.get('content') for a in new_file_infos if a.get('content')]).get('result', [])
    #
    # tiqu_prompt_data = process_pool.apply(tiqu_thread_pool_executor, [(file_contents, tiqu_prompt_chunks, taskId)])
    # tiqu_prompt_data1 = [fmt_param_data(a, fmt_config) for a in tiqu_prompt_data]
    # tiqu_prompt_merge1, tiqu_prompt_merge = dict_merge(*tiqu_prompt_data1)
    # # 先合并 python + prompt
    # tiqu_data = {**tiqu_prompt_merge1, **tiqu_python_data}

    tiqu_data = {}

    # 6、提取类型为 function，并且提取配置的为方法的项，排除python和tiqu_prompt已经计算过的
    loss_keys_before_func = [k for k, _ in tiqu_dict.items() if k not in tiqu_data]
    if loss_keys_before_func:
        full_ctx = {**default_data, **tiqu_data,
                    **tiankong_data, '_files': file_infos, **table_util}
        # 仅计算缺失的 function 项
        tiqu_function_data = eval_functions(
            'func_after_prompt',
            sankua_config,
            full_ctx,
            translation_table,
            fmt_config,
            only_missing_keys=set(loss_keys_before_func)
        )
        tiqu_data.update(tiqu_function_data)
    loss_keys = [k for k, v in tiqu_dict.items() if k not in tiqu_data]
    logger.info(f'提取loss_keys = {json.dumps(loss_keys, ensure_ascii=False, indent=4)}')
    logger.info('提取end')

    ## 7、 开始处理类型为 function，表格配置函数的字段
    table_ctx = {**default_data, **tiqu_data, **tiankong_data}
    table_data = eval_tables('tiqu',
                             sankua_config,
                             table_ctx,
                             translation_table,
                             fmt_config)
    # 只返回提取、填空、表格里用到的默认值
    # default_data = {k: v for k, v in default_data.items()
    #                 if k in tiqu_data or k in tiankong_data or k in table_data}

    ## 8、AB表预览数据
    preview_data = {}
    if scheme_type == "跨高速":
        # 跨高速特殊情况处理：施工工器具配置表默认选择“适用于承力索受力小于30kN的施工工况”
        preview_data = build_preview_data({}, False, "跨高速", "施工工器具配置表", "适用于承力索受力小于30kN的施工工况")
        preview_data["施工工器具配置表类型"] = "适用于承力索受力小于30kN的施工工况"

    # 9、OCR识别
    logger.info('OCR识别开始')
    ocr_data = process_pool.apply(ocr_thread_pool_executor, [ctx])
    logger.info(f'ocr_data ={json.dumps(ocr_data, ensure_ascii=False, indent=4)}')
    logger.info(json.dumps(ocr_data, ensure_ascii=False, indent=4))
    logger.info('OCR识别完成')
    if ocr_data:
        # 返回全部参数
        all_data = {
            "全部": {**sankua_dict, **default_data, **tiankong_data, **tiqu_data, **table_data, **preview_data, **ocr_data},
        }
    else:
        all_data = {
            "全部": {**sankua_dict, **default_data, **tiankong_data, **tiqu_data, **table_data, **preview_data}
        }
    all_data = fill_options_from_config(all_data, scheme_type)
    # all_data = {
    #     "默认": default_data,
    #     "填空": tiankong_data,
    #     "提取": tiqu_data,
    #     "表格": table_data,
    # }
    return key_map_origin_key, all_data


def tpl_tuili(tpl_content: str, tiankong_data: dict, config_filename: str, process_pool, scheme_type: str):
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

    jisuan_data = {k: try_eval(str(v).translate(translation_table), {**default_data, **tiankong_data, **newmath_util})
                   for k, v in jisuan_key_dict.items()}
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
    tuili_chunks = [
        (a[0] if a else None, tuili_data, a[1] if len(a) > 1 else None, get_sankua_tuili_db_data(*a[0].keys()))
        for a in [*tuili_dict_rules1, *tuili_dict_rules2]]
    tuili_res = process_pool.apply(tuili_thread_pool_executor, [tuili_chunks])
    tuili_res1 = [fmt_param_data(a, fmt_config) for a in tuili_res]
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
    count_param = {**default_data, **tuili_data, **huitu_key_dict, **tiankong_data}
    if scheme_type == "跨输电线":
        scheme_type = "1"
    elif scheme_type == "跨铁路":
        scheme_type = "2"
    else:
        scheme_type = "3"
    count_param.update({"type": scheme_type})
    # count_param.update({"type":scheme_type,"paramName":"计算参数","paramValue":"50"})
    jisuanshu_data = process_pool.apply(count_set, (count_param,))

    logger.info(json.dumps(jisuanshu_data, ensure_ascii=False, indent=4))
    jisuan_data = {**jisuan_data, **jisuanshu_data}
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

    table_data = {
        k: try_eval_table(v, {**default_data, **tuili_data, **jisuan_data, **huitu_data, **tiankong_data}, table_util)
        for k, v in table_key_dict.items()}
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


def tpl_tuili_v8(tpl_content: str, tiankong_data: dict, config_filename: str, process_pool, scheme_type: str,
                 progress_callback=None):
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': TUILI_MIN_PROGRESS, 'message': '计算中...'})
    key_map_origin_key, tpl_default_data = content2tpl_data(tpl_content)
    sankua_config = get_sankua_config(config_filename, *key_map_origin_key.keys())

    # sankua_dict = {item["参数名称"]: item.get("默认值") for item in sankua_config if item.get("参数名称")}

    fmt_config = {a.get('参数名称'): a.get('格式化') for a in sankua_config if a.get('格式化')}
    # 这里默认值只取不为default的（default表示未设置默认值）
    # default_data = {a.get('参数名称'): a.get('默认值') for a in sankua_config
    #                 if a.get('参数名称')  and a.get('默认值')!= 'default'}
    # 这一步是 提取之后所有的参数
    default_data = tiankong_data

    loss_keys = [k for k, v in key_map_origin_key.items() if k not in default_data]
    logger.info(f'loss_keys = {loss_keys} ')
    # tiankong_data = fmt_param_data(tiankong_data, fmt_config)
    # logger.info('default_data =')
    # logger.info(json.dumps(default_data, ensure_ascii=False, indent=4))
    logger.info('默认数据')

    # logger.info('计算开始')
    jisuan_key_dict = {a.get('参数名称'): a.get('计算') for a in sankua_config if a.get('计算')}
    jisuan_data = {k: try_eval(str(v).translate(translation_table), {**default_data, **tiankong_data, **newmath_util})
                   for k, v in jisuan_key_dict.items()}
    jisuan_data = fmt_param_data(jisuan_data, fmt_config)
    jisuan_keys_loss = [k for k, v in jisuan_key_dict.items() if k not in jisuan_data]
    logger.info(f'jisuan_keys_loss = {jisuan_keys_loss}')
    logger.info(f'jisuan_data = {jisuan_data}')
    logger.info(json.dumps(jisuan_data, ensure_ascii=False, indent=4))
    logger.info('计算完成')
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': 50, 'message': '推理中...'})

    # # 分组推理
    # logger.info('推理开始')
    # tuili_config = [a for a in sankua_config if a.get('参数名称') and a.get('推理')]
    # tuili_dict = {a.get('参数名称'):a.get('推理') for a in tuili_config }
    # tuili_rule_group = tpl_config_group(tuili_config, '推理规则')
    # tuili_dict_rules1 = [({a.get('参数名称'): a.get('推理') for a in v}, k) for k, v in tuili_rule_group.items() if k]
    # # 提取支持的类型：python, tuili_prompt
    # tuili_type_group = tpl_config_group(tuili_config, '类型')
    # # python脚本执行
    # tuili_python_data = {a.get('参数名称'):try_eval(str(a.get('推理')).translate(translation_table), {**default_data, **jisuan_data, **tiankong_data, **base_type_util}) for a in tuili_type_group.get('python', [])}
    # # 推理
    # tuili_dict1 = {a.get('参数名称'):a.get('推理') for a in [*tuili_type_group.get('tuili_prompt', []), *tuili_type_group.get(None, [])]}
    # tuili_prompt_items = list(tuili_dict1.items())
    # tuili_dict_rules2 = [
    #     (dict(tuili_prompt_items[i:i + app_config.TUILI_SIZE]), None)
    #     for i in range(0, len(tuili_prompt_items), app_config.TUILI_SIZE)
    # ]
    # # 排除推理的默认值
    # tuili_input_data = {k: v for k, v in {**default_data, **jisuan_data, **tuili_python_data, **tiankong_data}.items() if k not in tuili_config}
    # # chunks: tuili_config, data, rules, db_data
    # tuili_chunks = [(a[0] if a else None, tuili_input_data, a[1] if len(a) > 1 else None, get_sankua_tuili_db_data(*a[0].keys()))
    #                 for a in [*tuili_dict_rules1, *tuili_dict_rules2]]
    # tuili_res = process_pool.apply(tuili_thread_pool_executor, [tuili_chunks])
    # tuili_res1 = [fmt_param_data(a, fmt_config) for a in tuili_res]
    # tuili_prompt_merge1, tuili_prompt_merge = dict_merge(*tuili_res1)
    # tuili_data = {**tuili_python_data, **tuili_prompt_merge1}
    # tuili_keys_loss = [k for k, v in tuili_dict.items() if k not in tuili_data]
    # logger.info(f'tuili_keys_loss = {tuili_keys_loss}')
    # logger.info('tuili_data =')
    # logger.info(json.dumps(tuili_data, ensure_ascii=False, indent=4))
    # logger.info('推理完成')

    tuili_data = {}

    if progress_callback:
        progress_callback({'status': 'pending', 'progress': 70, 'message': '生成计算书中...'})

    logger.info("计算书开始")
    count_param = {**default_data, **jisuan_data, **tuili_data, **tiankong_data}
    # 更新传给计算书的单位
    # attach_units_for_calc(count_param)
    if scheme_type == "跨输电线":
        scheme_type = "1"
    elif scheme_type == "跨高速":
        scheme_type = "2"
    elif scheme_type == "跨铁路":
        scheme_type = "3"
    else:
        scheme_type = "4"
    count_param.update({"type": scheme_type})
    # count_param.update({"type":scheme_type,"paramName":"计算参数","paramValue":"50"})
    jisuanshu_data = process_pool.apply(count_set, (count_param,))
    logger.info(f"jisuanshu_data：{json.dumps(jisuanshu_data, ensure_ascii=False, indent=4)}")
    jisuan_data = {**jisuan_data, **jisuanshu_data}
    logger.info('计算书完成')

    # 特殊情况处理
    preview_data = {}
    if scheme_type == "1":
        # 跨输电线——手动对字段“放线段跨越及线体概述”赋值
        preview_data = build_preview_data(tiankong_data, True, "跨输电线", "放线段跨越及线体概述",
                                          tiankong_data['导地线参数表类型'])
    elif scheme_type == "2":
        # 跨高速——计算完成需要对施工工器具配置进行更新
        # 获取承载力大小字段的值并从N转换为kN
        try:
            value = float(jisuan_data.get('事故动载状态承载索水平张力', 0))
        except (ValueError, TypeError):
            value = 0.0
        bearing_capacity = value / 1000

        # 根据承载力大小判断并调用不同的build_preview_data，并给相应字段赋值
        if bearing_capacity > 30:
            logger.info(f"承载力值为 {bearing_capacity:.2f}kN > 30kN，使用适用于承力索受力大于30kN，小于48kN的施工工况")
            preview_data = build_preview_data({}, True, "跨高速", "施工工器具配置表",
                                              "适用于承力索受力大于30kN，小于48kN的施工工况")
            preview_data["施工工器具配置表类型"] = "适用于承力索受力大于30kN，小于48kN的施工工况"
        else:
            logger.info(f"承载力值为 {bearing_capacity:.2f}kN ≤ 30kN，使用适用于承力索受力小于30kN的施工工况")
            preview_data = build_preview_data({}, True, "跨高速", "施工工器具配置表",
                                              "适用于承力索受力小于30kN的施工工况")
            preview_data["施工工器具配置表类型"] = "适用于承力索受力小于30kN的施工工况"
    # 跨铁路特殊情况处理：计算完成需要单位进行处理
    js = {}
    if scheme_type == "3":
        html_table = count_param.get("施工人员配置计划表")
        logger.info(html_table)
        totals = re.findall(r'<td[^>]*>合计</td>\s*<td[^>]*>(\d+)</td>', html_table)
        total_people = 0
        if totals:
            total1 = int(totals[0])  # 第一个合计值
            total2 = int(totals[1])  # 第二个合计值
            total_people = total1 + total2
        else:
            logger.info("未找到合计值")
        js = remove_units_except_special_shapes(jisuan_data)
        js.update({"投入施工班组总人数数量": str(total_people)})
    if progress_callback:
        progress_callback({'status': 'pending', 'progress': 80, 'message': '绘图中...'})

    # 绘图
    logger.info('绘图开始')
    huitu_key_dict = {a.get('参数名称'): a.get('绘图') for a in sankua_config if a.get('绘图')}
    huitu_data = process_pool.apply(huitu_thread_pool_executor, [
        (huitu_key_dict, {**default_data, **tuili_data, **tiankong_data, **jisuan_data, **preview_data})])
    huitu_keys_loss = [k for k, v in huitu_key_dict.items() if k not in huitu_data]
    logger.info(f'huitu_keys_loss = {huitu_keys_loss}')
    logger.info('huitu_data =')
    logger.info(json.dumps(huitu_data, ensure_ascii=False, indent=4))
    logger.info('绘图完成')

    if progress_callback:
        progress_callback({'status': 'pending', 'progress': 85, 'message': '生成表格中...'})

    # 表格
    table_ctx = {
        **default_data, **jisuan_data, **tuili_data, **tiankong_data, **table_util
    }

    # 这个方法处理 类型为switch的（主要是A/B表中还有切换）
    switch_items = [a for a in sankua_config if str(a.get('类型')).strip() == 'switch']
    for item in switch_items:
        pname = item.get('参数名称')
        if pname == '临时横梁悬吊介绍类型':
            # 这个依赖计算书的结果，只能放在推理步骤（计算书在推理阶段）
            lh_version = pick_lin_shi_heng_liang_version(jisuan_data)
            # default_data[pname] = lh_version
            table_ctx[pname] = lh_version

    # 处理表格表达式
    table_data = eval_tables('tuili', sankua_config, table_ctx, translation_table, fmt_config)

    if progress_callback:
        progress_callback({'status': 'pending', 'progress': TUILI_MAX_PROGRESS, 'message': '生成表格完成...'})

    # 填空 绘图 计算 推理 提取 默认
    # all_data = {
    #     "填空": tiankong_data,
    #     "绘图": huitu_data,
    #     "计算": jisuan_data,
    #     "推理": tuili_data,
    #     "表格": table_data,
    #     # "提取": tiqu_data,
    #     "默认": default_data,
    # }

    # 这里直接返回所有的参数，默认这里就不处理了，提取阶段已经处理的default_data
    # tiankong_data 就是提取阶段提取的所有值，**huitu_data, **jisuan_data, **tuili_data, **table_data 这些都是后续更新的，需要覆盖前面的
    all_data = {
        "全部": {**default_data, **tiankong_data, **jisuan_data, **tuili_data, **table_data, **huitu_data,
                 **preview_data, **js},
    }

    all_data = align_options_excluding_selected(all_data, scheme_type)

    return key_map_origin_key, all_data


def build_preview_data(ctx, need_html, scheme_type, type_name, version):
    # 渲染表格，填充 ctx['_table_vals']
    _html = render_table(type_name, version, ctx, scheme_type)
    raw_vals = (ctx.get('_table_vals', {}) or {}).get(type_name, {}) or {}
    # 从配置读取规则，这里为了区分跨输电线、跨输电线、跨铁路的规则 需要在配置里面补上
    rules = FIELD_RULES.get((scheme_type + "_" + type_name, version), [])
    vals = {}
    for rule in rules:
        raw_key = rule['raw_key']
        display_key = rule.get('display_key')
        formula = (rule.get('formula') or "").strip()

        # 1) 显式常量优先：rule['const']
        if 'const' in rule:
            vals[raw_key] = rule['const']
            continue

        # 2) display_key 使用常量写法
        if _is_literal_display_key(display_key):
            vals[raw_key] = _unwrap_literal(display_key)
            continue

        # 3) 常规：从表格抽取值
        raw_value = raw_vals.get(display_key)

        # 3.1 无公式：原样返回
        if not formula:
            vals[raw_key] = raw_value
            continue

        # 3.2 有公式：安全执行
        try:
            vals[raw_key] = apply_formula(formula, raw_value)
        except Exception as e:
            # 失败兜底为原值，并记录日志
            try:
                logger.exception(
                    "apply_formula failed | table=%s, version=%s, raw_key=%s, display_key=%s, formula=%s, err=%s",
                    type_name, version, raw_key, display_key, formula, e
                )
            except Exception:
                pass
            vals[raw_key] = raw_value
    if need_html:
        vals.update({type_name: _html})
    return vals


_LITERAL_PREFIXES = ("const:", "literal:")


def _is_literal_display_key(s: object) -> bool:
    """判断 display_key 是否表示字面常量"""
    if not isinstance(s, str):
        return False
    if s.startswith(_LITERAL_PREFIXES):
        return True
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"', "`"):
        return True
    return False


def _unwrap_literal(s: str) -> str:
    """把字面常量写法还原成值"""
    if s.startswith(_LITERAL_PREFIXES):
        return s.split(":", 1)[1]
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"', "`"):
        return s[1:-1]
    return s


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


def _should_replace_by_priority(key, old_plugin, new_plugin, priorities):
    """判断是否应该用新插件值替换旧值"""
    priority_config = priorities.get(key)
    if not priority_config:
        return True  # 无配置时默认覆盖

    if isinstance(priority_config, str):
        priority_list = [priority_config]
    elif isinstance(priority_config, list):
        priority_list = priority_config
    else:
        return True  # 配置不合理时默认覆盖

    old_priority = priority_list.index(old_plugin) if old_plugin in priority_list else len(priority_list)
    new_priority = priority_list.index(new_plugin) if new_plugin in priority_list else len(priority_list)

    # 优先级数字越小优先级越高
    return new_priority < old_priority


if __name__ == '__main__':
    pass


