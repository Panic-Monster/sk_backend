
import json
import re
import time

from sqlalchemy.sql import expression

from app.utils.baseUtil import bimports, try_eval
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
        