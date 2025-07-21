import re
symbols = ['.', ',']
step = 27000

def get_symbol_index(s: str, opts: dict) -> dict | None:
    sindex1 = opts['eindex'] + (len(opts['symbol']) if opts['symbol'] is not None else 0)
    if sindex1 >= len(s):
        # 超出范围
        return None
    elif sindex1 + step >= len(s):
        # 文本结束
        return {
            'sindex': sindex1,
            'eindex': len(s),
            'symbol': None,
        }

    for symbol in symbols:
        idx = s.rfind(symbol, sindex1, sindex1 + step + len(symbol))
        if idx != -1:
            return {
                'sindex': sindex1,
                'eindex': idx,
                'symbol': symbol
            }
    # step太小 -> 文本会被截断
    print('step太短，文本已被截断')
    return {
        'sindex': sindex1,
        'eindex': sindex1 + step,
        'symbol': None
    }
    # return None

def loop(s: str, result: list, opts: dict | None) -> None:
    if opts is None:
        opts = {
            'sindex': 0, #文本截取开始位置
            'eindex': 0, #文本截取结束位置
            'symbol': None #文本截取符号
        }
    opts1 = get_symbol_index(s, opts)
    if opts1 is None:
        # print('opts1 is None')
        return None
    result.append(s[opts1['sindex']: opts1['eindex']])
    # print(s[opts['index']: end_index + 1])
    loop(s, result, opts1)

def replace_match(match):
    # 获取匹配的内容
    char = match.group()
    # 根据匹配的内容返回替换后的字符
    if '，' in char:
        return ','
    elif '。' in char:
        return '.'
    elif ' ' in char:
        return ' '
    elif '\n' in char or '\r' in char:
        return ' '
    # elif char.isspace() or char == '\r' or char ==:  # 空白字符
    return ''
    # return char  # 其他字符保持不变

def replace_text(text):
    pattern = r'[，。\s\n\t]+'
    result = re.sub(pattern, replace_match, text)
    return result

def main(arg1: list[str]) -> dict:
    result = []

    for arg in arg1:
        if isinstance(arg, str):
            # arg = arg.strip()
            arg = replace_text(arg)
            if len(arg) == 0:
                continue
            loop(arg, result, None)
    print()
    print('[workflow_clip_contents] = %s' % [len(a) for a in result])
    
    return {
        "result": result
    }