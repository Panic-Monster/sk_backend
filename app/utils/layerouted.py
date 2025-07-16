
import re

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