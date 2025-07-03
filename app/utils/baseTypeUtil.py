
import math
import re

def gfloat(s, default_value=None) -> float|int|None:
    """将带单位的字符串转换为浮点数"""
    if isinstance(s, (int, float)):
        return s
    elif isinstance(s, str):
        # 去除前后空格
        # s = s.strip()
        s = re.sub(r'\s+', '', s)
        # 使用正则表达式匹配数字（包括小数）
        finds = re.findall(r'-?\d+(?:\.\d+)?', s)
        return float(finds[0]) if finds else default_value
    else:
        print(f"[bfloat] 未知输入 '{s}'\n")
        return default_value


def gint(s, default_value=None) -> int|None:
    """将带单位的字符串转换为整数"""
    if isinstance(s, int):
        return s
    elif isinstance(s, str):
        res = gfloat(s, default_value)
        return None if res == None else math.floor(res)
    else:
        raise ValueError(f"[bfloat] 未知输入 '{s}'\n")