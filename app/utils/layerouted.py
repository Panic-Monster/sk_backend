
import json
import re
import time

from sqlalchemy.sql import expression

from app.utils.baseUtil import bimports, try_eval
from app.utils.htmlTableUtil import TableUtil, data2html_table, html_table2data
from app.utils.textUtil import del_element, segment_text

reg_util = bimports('app/utils/regUtil.py')

# 现场勘察记录
def layerouted_xckcjl(_files):
    for file in _files:
        # 正则表达式：匹配“现场勘察记录”后连续的<table>标签
        pattern = r'(?:<[^>]*>)?现场勘察记录(?:(?!现场勘察记录).)*?(?:<table[^>]*>(?:(?!</?table>).)+</table>\s*)+'
        # pattern = re.compile(r'(?:<[a-zA-Z\d]+>)?现场勘察记录(?:(?!现场勘察记录).)*?(?:<table[^>]*>(?:(?!</?table>).)+</table>\s*)+', re.DOTALL)
        # pattern.finditer(text, pos=1)
        res = re.search(pattern, file.get('content'), re.DOTALL)
        if res:
            return res.group()
    return ''

# 生成杆塔范围正则表达式
def generate_mileage_regex(a, b):
    # 提取 a 和 b 的主数字部分
    num_a = int(re.search(r'\d+', a).group())
    num_b = int(re.search(r'\d+', b).group())
    if num_a > num_b:
        num_a, num_b = num_b, num_a
    # 生成正则表达式
    regex_pattern = rf'N({num_a}\+\d+'
    for num in range(num_a + 1, num_b):
        regex_pattern += rf'|{num}\+\d+|{num}(?:\+\d+)?'
    regex_pattern += rf'|{num_b}\+\d+)|N{num_b}(?:\+\d+)?'

    return regex_pattern

# 杆塔明细表
def layerouted_gtmxb(_files, start_tower, end_tower):
    for file in _files:
        # 正则表达式：匹配“杆塔明细表”后连续的<table>标签
        # pattern = r'(?:<[^>]*>)?杆塔明细表(?:(?!杆塔明细表|</?table[^>]*>).)*?(?:<table[^>]*>(?:(?!</?table>).)+</table>\s*)+'
        pattern = r'(?:<[^>]*>)?杆塔明细表(?:(?!杆塔明细表|</?table[^>]*>).)*?(?:<table[^>]*>(?:(?!</?table>).)+</table>\s*)+'
        res = re.search(pattern, file.get('content'), re.DOTALL)
        if res:
            html_tables = re.findall(r'<table[^>]*>(?:(?!</?table>).)+</table>', res.group(), re.DOTALL)
            data = [a for html_table in html_tables for a in html_table2data(html_table)]
            html_table = TableUtil(data)
            
            tower_range_reg = generate_mileage_regex(start_tower, end_tower)
            kcoord, vcoords, direction = html_table.find_coords(
                # value_reg=r"N00[1-9]|N01[0-2]", key_reg="塔号"
                value_reg=tower_range_reg, key_reg=r".*?塔\s*号.*"
            )
            values = html_table.get_values(vcoords)

            values1_0 = html_table.get_values(
                html_table.find_coords(
                    value_reg=r"[\dA-Z\-]+\-[\dA-Z\-]+\-[\dA-Z\-]+(?:\-\d+)?",
                    key_reg=r".*?塔\s*型.*",
                    direction=direction,
                    cross_key_coords=vcoords,
                )[1]
            )
            values1_1 = html_table.get_values(
                html_table.find_coords(
                    value_reg=r"(?:[\dA-Z\-]+\-[\dA-Z\-]+\-[\dA-Z\-]+\-)?\d+",
                    key_reg=r".*?呼\s*高.*",
                    direction=direction,
                    cross_key_coords=vcoords,
                )[1]
            )
            values1 = [a if a == b else f"{a}-{b}" for a, b in zip(values1_0, values1_1)]

            values2 = html_table.get_values(
                html_table.find_coords(
                    value_reg=r"[左右]\d+[°度](?:\d+[′分])?",
                    key_reg=r".*?转\s*角.*",
                    direction=direction,
                    cross_key_coords=vcoords,
                )[1]
            )

            values3 = html_table.get_values(
                html_table.find_coords(
                    value_reg=r"\d+",
                    key_reg=r".*?档\s*距.*",
                    direction=direction,
                    cross_key_coords=vcoords,
                )[1]
            )

            values4 = html_table.get_values(
                html_table.find_coords(
                    value_reg=r"(?=.*[跨拆])(?=.*线).+",
                    direction=direction,
                    cross_key_coords=vcoords,
                )[1]
            )

            _data = list(zip(values, values1, values2, values3, values4))

            dj1 = _data[0][3]
            jcky1 = _data[0][4]
            dj_1 = _data[-1][3]
            jcky_1 = _data[-1][4]
            _data.insert(0, ('塔高', '杆塔型式-呼高', '转角度数', '档距（m）', '交叉跨越'))
            _data.insert(1, ('张力场', '', '', dj1, jcky1))
            _data.append(('牵引场', '', '', dj_1, jcky_1))
            table_attrs = {
                'class': 'special-table-wrapper'
            }
            table = data2html_table(_data, table_attrs=table_attrs)
            return table
    return ''

# 父文本格式
def layerouted_fwbgs(_process_pool, _files, expression_map):
    t = time.time()
    param_reg_map = {k:try_eval(v, reg_util) for k,v in expression_map.items()}
    data = [(a, param_reg_map) for a in _files]
    # new_files = _process_pool.apply(layerouted_fwbgs_process_task, [(_files, param_reg_map)])
    new_files = _process_pool.map(layerouted_fwbgs_process_task, data)
                
    sum0 = sum([len(a.get('content')) for a in _files])
    sum1 = sum([len(a.get('content')) for a in new_files])
    print()
    print(f'[layerouted_fwbgs] 总 截取前的字符数 = {sum0}')
    print(f'[layerouted_fwbgs] 总 截取后的字符数 = {sum1}')
    print(f'[layerouted_fwbgs] 总 排除的文本比例：{(1-sum1/sum0)*100} %')
    
    print(f'[layerouted_fwbgs] const time = {time.time() -t} s')
    return new_files

def layerouted_fwbgs_process_task(args):
    t = time.time()
    _file, param_reg_map = args
    if not isinstance(_file, dict):
        return _file
    content = _file.get('content')
    if not isinstance(content, str) or not content:
        return _file
    
    segment_contents = segment_text(content)
    contents = [del_element(a) for a in segment_contents]
    # 正则匹配
    _contents = {}
    for i,item in enumerate(contents):
        # print(f'[layerouted_fwbgs] filename = {_file.get('filename')}, progress = {i+1}/{len(contents)}')
        # print(f'[layerouted_fwbgs] item = {item}')
        # 排除已经匹配过的??? 降低了权重，可能会使结果不准
        for key,reg in param_reg_map.items():
            try:
                all = re.findall(reg, item, re.DOTALL)
                if all:
                    # print()
                    # print(f'key = {key}, reg = {reg}, data = {all}')
                    _contents[item] = None
                    break
                # else:
                #     print()
                #     print(f'key = {key}, reg = {reg}, data = {all}')
            except Exception as e:
                print(f'[layerouted_fwbgs_process_task] key = {key}, reg = {reg}, err = {e}')
    _content = ''.join(list(_contents))
    print()
    print(f'[layerouted_fwbgs_process_task] {_file.get('filename')} 截取前的字符数 = {len(content)}')
    print(f'[layerouted_fwbgs_process_task] {_file.get('filename')} 截取后的字符数 = {len(_content)}')
    print(f'[layerouted_fwbgs_process_task] {_file.get('filename')} 排除的文本比例：{(1-len(''.join(_content))/len(content))*100} %')
    print(f'[layerouted_fwbgs_process_task] const time = {time.time() -t} s')
    return {
        **_file,
        'content': _content
    }


def layerouted_fwbgs_v8(_process_pool, _files, expression_map):
    t = time.time()
    # A) 分类：章节级 / 段级
    section_rules = []
    normal_reg_map = {}
    for k, v in expression_map.items():
        try:
            val = try_eval(v, reg_util)
            # print(f'[FWB] {k} -> type={type(val)} repr={repr(val)[:200]}')
        except Exception as e:
            print(f'[FWB] {k} eval error: {e}')
            continue
        if isinstance(val, dict) and val.get("__type__") == "__SECTION__":
            section_rules.append(val)
        else:
            normal_reg_map[k] = val

    # B) 章节级预处理：顺序扫描 _files，命中后把片段挂到 __sections，不改 content
    fixed_sections = {}  # {idx: {section_name: html}}

    for rule in section_rules:
        already = any(rule["section_name"] in d for d in fixed_sections.values())
        if rule.get("first_only", True) and already:
            continue

        for idx, f in enumerate(_files):
            # 优先用原始文件名
            fn = (f.get("__display_filename")
                  or f.get("originalName")
                  or f.get("filename") or f.get("name") or "").strip()
            rx = rule.get("filename_regex")
            if rx and not rx.search(fn):
                # 文件名不匹配，跳过
                continue

            html = f.get("content") or ""
            m_start = rule["start"].search(html)
            if not m_start:
                continue

            start_pos = m_start.start() if rule.get("include_start") else m_start.end()
            m_end = rule["end"].search(html, m_start.end())
            end_pos = m_end.start() if m_end else len(html)

            sec = html[start_pos:end_pos]

            # 可选：去掉切片后的“第一行子节标题”（如 4.1 / 4.1.1）
            if rule.get("drop_first_subheading", True):
                sub = re.compile(
                    r'^\s*<p[^>]*>\s*\d{1,3}(?:\s*[.．、]\s*\d{1,3})+\s*[^<]*?</p>\s*',
                    re.S
                )
                sec = sub.sub("", sec, count=1)

            if sec:
                fixed_sections.setdefault(idx, {})[rule["section_name"]] = sec
                if rule.get("first_only", True):
                    break

    # C) 发到进程池：把“命中的章节片段”随同传给子任务；其它逻辑不变
    data = [(i, a, normal_reg_map, fixed_sections.get(i)) for i, a in enumerate(_files)]
    new_files = _process_pool.map(layerouted_fwbgs_process_task_v8, data)

    # D) 统计
    sum0 = sum(len(a.get('content') or '') for a in _files)
    sum1 = sum(len(a.get('content') or '') for a in new_files)
    print(f'\n[layerouted_fwbgs_v7] 前={sum0} 后={sum1} 排除={(1 - (sum1 / sum0))*100 if sum0 else 0:.2f}%')
    print(f'[layerouted_fwbgs_v7] const time = {time.time() - t} s')
    return new_files


def layerouted_fwbgs_process_task_v8(args):
    t = time.time()
    idx, _file, normal_reg_map, fixed_section_dict = args
    if not isinstance(_file, dict):
        return _file

    origin = _file.get('content')
    if not isinstance(origin, str) or not origin:
        return _file

    # === A) 命中章节：把片段挂到 __sections；不改 content，后续照常切段 ===
    extra = {}
    if isinstance(fixed_section_dict, dict) and fixed_section_dict:
        extra["__sections"] = {**fixed_section_dict}  # e.g. {'工程概况': '<p>...</p>'}

    # === B) 原来的“切段 + 段内正则命中才保留”的逻辑（保持不变）===
    segment_contents = segment_text(origin)
    contents = [del_element(a) for a in segment_contents]

    kept = {}
    for item in contents:
        for key, reg in normal_reg_map.items():
            try:
                if re.findall(reg, item, re.DOTALL):
                    kept[item] = None
                    break
            except Exception as e:
                print(f'[layerouted_fwbgs_process_task_v7] key={key}, err={e}')

    _content = ''.join(kept.keys())

    print(f'\n[layerouted_fwbgs_process_task_v7] {_file.get("filename")} 前={len(origin)} 后={len(_content)} 用时={time.time()-t:.3f}s')

    return {
        **_file,
        **extra,          # ← 章节片段放在这里
        'content': _content
    }




        