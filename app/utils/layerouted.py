
import re
import traceback

from sqlalchemy.sql import expression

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
def layerouted_fwbgs(_files, expression_map):
    res = []
    for _file in _files:
        if not isinstance(_file, dict):
            continue
        content = _file.get('content')
        if not isinstance(content, str) or not content:
            continue
        _fmted_file_contents = set()
        
        for k,v in expression_map.items():
            if not isinstance(v, str) or not v:
                continue
            try:
                all = re.finditer(v, content, re.DOTALL)
                data = [(a.group(), a.start(), a.end()) for a in list(all)]
                if data:
                    print()
                    print(f'[layerouted_fwbgs] key = {k}, expression = {v}, data = {data}')
                else:
                    print()
                    print(f'[layerouted_fwbgs] 未匹配。key = {k}, expression = {v}, data = {data}')
            except Exception as e:
                print()
                print(f'[layerouted_fwbgs] error。key = {k}, expression = {v}')
                print(e)
                # traceback.print_exc()
        