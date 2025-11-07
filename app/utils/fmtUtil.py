# 单位格式化
import math
import re
import types
import string

# 长度单位映射
length_map = {
    "km": 1000,
    "m": 1,
    "M": 1,
    "cm": 0.01,
    "mm": 0.001,
    "um": 1e-6,
    "nm": 1e-9,
    "千米": 1000,
    "米": 1,
    "厘米": 0.01,
    "毫米": 0.001,
    "微米": 1e-6,
    "纳米": 1e-9,
}

# 重量/力单位映射
weight_map = {
    "t": 1000,  # 吨，1000千克
    "吨": 1000,  # 中文"吨"
    "kg": 1,  # 千克
    "g": 0.001,  # 克
    "mg": 1e-6,  # 毫克
    "ug": 1e-9,  # 微克
    "kN": 101.9716,  # 千牛，约等于101.9716千克
    "N": 0.1019716,  # 牛顿，约等于0.1019716千克
}

# 角度单位映射
angle_map = {
    "°": 1, "度": 1,
    # "'": 1 / 60,
    "′": 1 / 60, "分": 1 / 60,
    # '"': 1 / 3600,
    "″": 1 / 3600, "秒": 1 / 3600,
    # "rad": 57.29578
}

# 密度单位映射
density_map = {
    "kg/m3": 1,  # 千克每立方米
    "kg/m³": 1,  # 千克每立方米（带立方符号）
    "g/cm3": 1000,  # 克每立方厘米
    "g/cm³": 1000,  # 克每立方厘米（带立方符号）
    "t/m3": 1000,  # 吨每立方米
    "t/m³": 1000,  # 吨每立方米（带立方符号）
    "kg/L": 1000,  # 千克每升
    "g/L": 1,  # 克每升
    "mg/cm3": 1,  # 毫克每立方厘米
    "mg/cm³": 1,  # 毫克每立方厘米（带立方符号）
}

INT_PATTERN = r'\d+'
FLOAT_PATTERN = r'\d*\.\d+'
NUMBER_PATTERN = rf'{FLOAT_PATTERN}|{INT_PATTERN}'
# length_map weight_map angle_map density_map
LENGTH_UNIT_PATTERN = '|'.join(length_map.keys())
LENGTH_UNIT_PATTERN2 = '|'.join([f'{a}[2²]' for a in length_map.keys()])
ALL_UNITS_PATTERN = '|'.join([*length_map.keys(), *weight_map.keys(), *angle_map.keys(), *density_map.keys()])
ALL_SYMBOL_PATTERN = r'Φ|~|×|\*|\-'
PATTERN = rf'{NUMBER_PATTERN}|{ALL_UNITS_PATTERN}|{ALL_SYMBOL_PATTERN}'
ALL_PATTERN = r'.*'

pattern_map = {
    'float': FLOAT_PATTERN,
    'int': INT_PATTERN,
    'number': NUMBER_PATTERN,

    'length_unit': LENGTH_UNIT_PATTERN,
    'length_unit2': LENGTH_UNIT_PATTERN2,
    'all_unit': ALL_UNITS_PATTERN,

    'Φ': r'Φ',
    '*': r'×|\*|x',

    'all_symbol': ALL_SYMBOL_PATTERN,
    'all': ALL_PATTERN,
}

# OR = lambda *patterns: '|'.join(patterns)
# AND = lambda *patterns: '|'.join(patterns)
NOT = lambda pattern: rf'(?!{pattern})'


# def or(*patterns):
#     '|'.join(patterns)

# def not(*patterns):


# 文本按指定模式分割
def re_split(text, *patterns):
    if not isinstance(text, (int, float, str)):
        return []
    text = str(text)
    pattern = '|'.join(patterns)
    arr = re.split(pattern, text)
    arr = [float(a) if re.match(FLOAT_PATTERN, a) else int(a) if re.match(INT_PATTERN, a) else a for a in arr if
           len(a) > 0]
    return arr


def re_search(text, *patterns):
    if not isinstance(text, (int, float, str)):
        return None
    text = str(text)
    pattern = ''.join([f'({a})' for a in patterns])
    search = re.search(pattern, text)
    if search:
        return search.groups()
    # return (None for _ in patterns)


# 文本按指定模式匹配
def re_match(text, *patterns):
    if not isinstance(text, (int, float, str)):
        return None
    text = str(text)
    pattern = ''.join([f'({a})' for a in patterns])
    m = re.match(pattern, text)
    if m:
        return m.groups()
    # return (None for _ in patterns)


def re_finditer(text, *patterns):
    if not isinstance(text, (int, float, str)):
        return None
    text = str(text)
    pattern = '|'.join(patterns)
    finditer = [(m.group(), m.start(), m.end()) for m in re.finditer(pattern, text)]
    return finditer


def my_round(value, decimal=None):
    if isinstance(value, str) and re.match(NUMBER_PATTERN, value):
        try:
            value = float(value)
        except ValueError as e:
            print(f'[my_round] value = {value}, err = {e}')
            return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value == int(value):
            return int(value)
        if isinstance(decimal, int):
            if decimal == 0:
                return int(value)
            return round(value, decimal)
        return value
    return None


# pattern_units: 'number',('number',2),'length_unit'
def match(value, *pattern_units):
    patterns = []
    decimal_map = {}
    for i, a in enumerate(pattern_units):
        if isinstance(a, str) and a in pattern_map:
            patterns.append(pattern_map.get(a))
        elif isinstance(a, (tuple, list)):
            if len(a) >= 1 and a[0] in pattern_map:
                patterns.append(pattern_map.get(a[0]))
            if len(a) >= 2:
                decimal_map[i] = a[1]
        else:
            print(f'match 传值错误 = {pattern_units}')
            continue
    m = re_match(value, *patterns)
    m1 = [str(my_round(a, decimal_map[i])) if i in decimal_map else a for i, a in enumerate(m)]
    return ''.join(m1)


# 添加
# 将 null 转换为 None
def preprocess_input(value):
    """
    预处理输入，将 null 转换为 None，递归处理字典和列表
    :param value: 输入值（可以是字典、列表、字符串、null 等）
    :return: 处理后的值（null 转换为 None）
    """
    if value == "null" or value is None:
        return None
    if isinstance(value, dict):
        return {k: preprocess_input(v) for k, v in value.items()}
    if isinstance(value, list):
        return [preprocess_input(v) for v in value]
    return value


# 清洗字符串，移除所有标点符号
def clean_string(s: str) -> str:
    """
    清洗字符串，移除标点符号和空格，并处理 null
    :param s: 输入字符串（如 '普通土。' 或 '普 通 土' 或 'null'）
    :return: 清洗后的字符串，或 None（如果输入是 null）
    """
    s = preprocess_input(s)
    if s is None:
        return None
    if not isinstance(s, str):
        return s
    # 移除所有标点符号（包括中文和英文标点）
    chinese_punctuation = '。！？，；：（）【】《》“”‘’、．'
    all_punctuation = string.punctuation + chinese_punctuation
    translator = str.maketrans('', '', all_punctuation)
    s = s.translate(translator)
    # 移除所有空格（包括首尾和中间空格）
    s = re.sub(r'\s+', '', s)
    return s.strip()


"""
分离数值和单位
"""


def split_value_unit(s) -> tuple:
    """
    分离数值和单位，处理 null
    """
    s = preprocess_input(s)
    if s is None:
        return None, None
    # 支持更多特殊字符，包括^, ², ·, (, ) 等
    m = re.match(r'^\s*(\d[\d\s]*\.?[\d\s]*)([a-zA-Z0-9\s\^\/\·\(\)²³\u4e00-\u9fff°′″]*)$', s)
    if m:
        value = m.group(1)  # 数值部分
        value = re.sub(r"\s+", "", value)
        target_unit = m.group(2)  # 单位部分
        target_unit = re.sub(r"\s+", "", target_unit)
        if target_unit == '':
            target_unit = None
        return float(value) if '.' in value else int(value), target_unit
    return None, None  # 未匹配到


"""
分离前缀、数值和单位
"""


def split_prefix_value_unit(s) -> tuple:
    # 支持更多特殊字符，包括^, ², ·, (, ) 等
    m = re.match(r'^([\s\D]*)(\d[\d\s]*\.?[\d\s]*)([a-zA-Z0-9\s\^\/\·\(\)²\u4e00-\u9fff]*)$', s)
    if m:
        prefix = m.group(1)  # 前缀部分
        prefix = re.sub(r"\s+", "", prefix)
        value = m.group(2)  # 数值部分
        value = re.sub(r"\s+", "", value)
        target_unit = m.group(3)  # 单位部分
        target_unit = re.sub(r"\s+", "", target_unit)
        if target_unit == '':
            target_unit = None
        return prefix, float(value) if '.' in value else int(value), target_unit
    return None, None, None  # 未匹配到


"""
分离角度：度 分 秒
"""


def split_angle(a: str) -> tuple:
    pattern = r'^([\d\s]+\.?[\d\s]*[度°])?([\d\s]+\.?[\d\s]*[分′])?([\d\s]+\.?[\d\s]*[秒″])?\s*$|^([\d\s]+\.?[\d\s]*)$'
    m = re.search(pattern, str(a), re.VERBOSE)
    if not m:
        return None, None, None, None, None, None
    groups = m.groups()
    groups = list(groups)
    if groups[3]:
        groups[0] = groups[3]
    groups.pop(3)
    groups = tuple(b for a in groups for b in split_value_unit(a if isinstance(a, str) else ''))
    # print(groups)
    return groups


"""
格式化单位：转换单位大小写
"""


def fmt_unit(unit: str, mp: dict = {}):
    if mp:
        unit = next((k for k, v in mp.items() if k.lower() == unit.lower()), None)
    return unit


"""
格式化单位：转换单位大小写
"""


def get_unit_ratio(unit: str, mp: dict = {}, default_ratio=None):
    unit_ratio = next((v for k, v in mp.items() if isinstance(unit, str) and k.lower() == unit.lower()), default_ratio)
    return unit_ratio


"""
a: 输入
target_unit: 格式化后的单位
decimal: 小数个数
mp: 单位换算map
"""


def fmt_fn(value: int | float, source_unit: str = '', target_unit: str = '', decimal=None, mp: dict = {},
           replacelamb=None):
    if isinstance(replacelamb, types.LambdaType):
        value, source_unit = replacelamb(value, source_unit)
    # print(n, u)
    if value is None: return None
    if mp:
        # 获取默认单位
        if source_unit is None:
            source_unit = next((k for k, v in mp.items() if v == 1), None)
        else:
            # 支持大小写匹配
            source_unit = next((k for k, v in mp.items() if k.lower() == source_unit.lower()), None)
        # 单位不满足
        if source_unit not in mp or target_unit not in mp:
            return None
        # 单位换算
        value = value * mp[source_unit] / mp[target_unit]
    else:
        pass
    # 保留n位小数
    value = my_round(value, decimal)
    # 添加单位
    if target_unit:
        value = f'{value}{target_unit}'
    return value


def fmt_length(a, target_unit='', decimal=2, default_value=None):
    # 预处理输入
    a = preprocess_input(a)
    if a is None:
        return None
    # 分离
    n, unit = split_value_unit(a)
    if n is None:
        return None
    # 默认单位
    if not target_unit and default_value:
        default_n, default_unit = split_value_unit(default_value)
        target_unit = default_unit
    default_ratio = get_unit_ratio(target_unit, length_map, 1)
    # 标准化单位
    ratio = get_unit_ratio(unit, length_map, default_ratio)
    # 单位换算
    value = n * ratio / default_ratio
    # 保留小数
    value = my_round(value, decimal)
    # 添加单位
    value = f'{value}{target_unit}'
    # 返回
    return value


# 电压单位映射
voltagelevel = {
    'V': 1,
    'kV': 1000,
    'MV': 1000000,  # 添加兆伏
    '伏': 1,
    '千伏': 1000,
    '兆伏': 1000000,
}


def fmt_voltagelevel(a, target_unit='', decimal=0, default_value=''):
    # 分离
    p, n, u = split_prefix_value_unit(a)
    if p and p != '±':
        return None
    # 默认单位
    if not target_unit and default_value:
        default_p, default_n, default_unit = split_prefix_value_unit(default_value)
        target_unit = default_unit
    default_ratio = get_unit_ratio(target_unit, voltagelevel, 1)
    # 标准化单位
    ratio = get_unit_ratio(u, voltagelevel, default_ratio)
    # 单位换算
    value = n * ratio / default_ratio
    # 保留小数
    value = my_round(value, decimal)
    # 添加单位
    value = f'{p}{value}{target_unit}'
    # 返回
    return value


def fmt_weight(a, target_unit='', decimal=2, default_value=''):
    # 分离
    # 将给定的重量值a分解为数值和单位
    n, unit = split_value_unit(a)

    # 默认单位
    # 如果未指定目标单位但提供了默认值，则使用默认值的单位作为目标单位
    if not target_unit and default_value:
        default_n, default_unit = split_value_unit(default_value)
        target_unit = default_unit

    # 获取目标单位与基准单位（默认为1）之间的换算比例
    target_ratio = get_unit_ratio(target_unit, weight_map, 1)

    # 标准化单位
    # 获取原单位与目标单位之间的换算比例
    ratio = get_unit_ratio(unit, weight_map, target_ratio)

    # 单位换算
    # 将原数值转换为目标单位下的数值
    value = n * ratio / target_ratio

    # 保留小数
    # 如果decimal是整数，则根据decimal的值保留小数位数；否则直接取整
    value = my_round(value, decimal)

    # 添加单位
    # 将计算得到的数值与目标单位拼接成字符串
    value = f'{value}{target_unit}'

    # 返回
    # 返回格式化后的重量字符串
    return value


# 修改
def fmt_count(a, target_unit='', decimal=0, default_value=''):
    # 分离
    n, unit = split_value_unit(a)
    if not isinstance(n, int):
        return None
    # 清洗单位（如果有）
    unit = clean_string(unit) if unit else unit
    # 默认单位
    if not target_unit and default_value:
        default_n, default_unit = split_value_unit(default_value)
        # 清洗默认单位
        default_unit = clean_string(default_unit) if default_unit else default_unit
        target_unit = default_unit
    # 添加单位
    value = f'{n}{target_unit}'
    # 返回
    return value


# 添加
# 清洗和验证土质类型
def fmt_soil_type(soil_type: str) -> str:
    """
    清洗和验证土质类型，移除标点符号和空格，处理 null
    :param soil_type: 输入的土质类型（如 '普通土。' 或 '普 通 土' 或 'null'）
    :return: 清洗后的土质类型（如 '普通土'），或 None（如果输入是 null）
    :raises ValueError: 如果清洗后的类型不在有效列表中
    """
    soil_type = preprocess_input(soil_type)
    if soil_type is None:
        return None
    valid_soil_types = ['特坚土', '坚土', '次坚土', '普通土', '软土']
    cleaned_soil_type = clean_string(soil_type)
    if cleaned_soil_type is None:
        return None
    if cleaned_soil_type not in valid_soil_types:
        raise ValueError(f"无效的土质类型: {soil_type} (清洗后: {cleaned_soil_type})。可选值为: {valid_soil_types}")
    return cleaned_soil_type


# 添加
# 处理 jisuan_data 字典，清洗所有字段
def fmt_data(data: dict) -> dict:
    """
    处理整个数据字典，清洗 null、标点符号和空格，转换单位
    :param data: 输入字典（如 jisuan_data）
    :return: 清洗后的字典
    """
    result = preprocess_input(data)  # 先将 null 转换为 None
    if not isinstance(result, dict):
        return result
    cleaned_data = {}
    for key, value in result.items():
        if value is None:
            cleaned_data[key] = None
        elif isinstance(value, str):
            # 尝试作为土质类型处理
            try:
                cleaned_value = fmt_soil_type(value)
                cleaned_data[key] = cleaned_value
                continue
            except ValueError:
                pass
            # 尝试作为带单位的数值处理
            n, unit = split_value_unit(value)
            if n is not None and unit is not None:
                if unit in length_map or unit in [u for u in length_map if u.lower() == unit.lower()]:
                    cleaned_data[key] = fmt_length(value, target_unit=unit, decimal=2)
                elif unit in weight_map or unit in [u for u in weight_map if u.lower() == unit.lower()]:
                    cleaned_data[key] = fmt_weight(value, target_unit=unit, decimal=2)
                else:
                    cleaned_data[key] = clean_string(value)
            else:
                cleaned_data[key] = clean_string(value)
        else:
            cleaned_data[key] = value  # 保留非字符串值（如 7.7、4.0）
    return cleaned_data


# 解析复合单位
def parse_compound_unit(target_unit: str):
    # 替换特殊字符
    target_unit = target_unit.replace('·', '*').replace('^', '')
    target_unit = target_unit.replace('²', '2')
    target_unit = target_unit.replace('(', '').replace(')', '')
    # 转换为小写以匹配单位映射
    target_unit = target_unit.lower()
    if '/' in target_unit:
        numerator, denominator = target_unit.split('/', 1)
    else:
        numerator, denominator = target_unit, ''
    # 处理分子
    num_units = []
    for part in re.findall(r'([a-zA-Z]+)(\d*)', numerator):
        u, p = part
        power = int(p) if p else 1
        num_units.append((u, power))
    # 处理分母
    den_units = []
    for part in re.findall(r'([a-zA-Z]+)(\d*)', denominator):
        u, p = part
        power = int(p) if p else 1
        den_units.append((u, power))
    return num_units, den_units


# 获取单位因子
def get_unit_factor(units, maps):
    factor = 1
    for u, p in units:
        found = False
        for m in maps:
            # 查找匹配的单位（忽略大小写）
            for map_unit, value in m.items():
                if map_unit.lower() == u.lower():
                    factor *= value ** p
                    found = True
                    break
            if found:
                break
        if not found:
            raise ValueError(f"Unknown target_unit: {u}")
    return factor


# 复合单位转换
def fmt_compound(a, target_unit='', decimal=2, default_value=''):
    n, u = split_value_unit(a)
    if n is None:
        return None
    # 默认单位
    if not target_unit and default_value:
        defalue_n, default_unit = split_value_unit(default_value)
        target_unit = default_unit
    # 单位映射
    all_maps = [length_map, weight_map]
    # 解析原单位和目标单位
    num1, den1 = parse_compound_unit(u if u else target_unit)
    num2, den2 = parse_compound_unit(target_unit)
    try:
        factor1 = get_unit_factor(num1, all_maps) / get_unit_factor(den1, all_maps)
        factor2 = get_unit_factor(num2, all_maps) / get_unit_factor(den2, all_maps)
    except ValueError as e:
        print('[fmt_compound] error =', e)
        return None
    result = n * factor1 / factor2
    result = my_round(result, decimal)
    return str(result) + target_unit


def fmt_angle(a, target_unit='', decimal=2, default_value=''):
    """
    最终修正版角度转换函数
    :param a: 输入角度值或字符串
    :param target_unit: 目标单位(空字符串时返回度分秒格式)
    :param decimal: 小数位数
    :return: 转换后的字符串
    """
    d, du, m, mu, s, su = split_angle(a)
    if d is None and m is None and s is None:
        return None

    if not isinstance(d, (int, float)):
        d = 0
    if not isinstance(m, (int, float)):
        m = 0
    if not isinstance(s, (int, float)):
        s = 0

    # 如果目标单位为空，则输出格式化字符串（度分秒）
    if not target_unit:
        d_int = int(d)
        m_int = int(m)
        s_float = round(s, decimal)

        if m == 0 and s_float == 0:
            return f"{d_int}°"
        elif s_float == 0:
            return f"{d_int}°{m_int}′"
        else:
            return f"{d_int}°{m_int}′{s_float:.{decimal}f}″"

    # 使用 default_value 提取目标单位
    if not target_unit and default_value:
        d1, du1, m1, mu1, s1, su1 = split_angle(default_value)
        target_unit = du1
    if target_unit is None:
        print('[fmt_angle] error: target_unit = ', target_unit)
        return None

    # 转换为统一单位（度）
    value = (
            d * get_unit_ratio(du if du else '度', angle_map, 0) +
            m * get_unit_ratio(mu if mu else '分', angle_map, 0) +
            s * get_unit_ratio(su if su else '秒', angle_map, 0)
    )
    value = my_round(value, decimal)
    return str(value) + target_unit


def fmt_density(a, target_unit='', default_value=''):
    """
    密度单位转换函数

    参数:
    a: 输入值（如 "1 g/cm³"）
    unit: 目标单位（如 "kg/m³"）

    返回:
    转换后的值（如 "1000 kg/m³"）
    """

    # 标准化单位表示（统一使用数字3而不是³）
    a = a.replace('³', '3')
    default_value = default_value.replace('³', '3')
    n, u = split_value_unit(a)
    # 默认单位
    if not target_unit and default_value:
        default_n, default_unit = split_value_unit(default_value)
        target_unit = default_unit

    return fmt_fn(n, u, target_unit=target_unit, mp=density_map)


def fmt_fai(value: str, left_unit='', right_unit='', index=""):
    """
    处理ΦxX*×的格式
    :param value:  入参
    :param left_unit:  左单位  默认放位置数字后
    :param right_unit: 右单位  默认放位置数字后
    :param index:
    :return:
    """

    if not index:
        index = "×"

    # if not target_unit:
    #     target_unit = 'm'

    if not isinstance(value, str):
        print("转换是失败")
        return None
    s = value.replace(" ", "")

    # 正则表达式匹配数字
    parts = re.split(r'[xX*×+]', s)
    print(parts)
    if len(parts) != 2:
        print("转换是失败")
        return None
    left_data, right_data = fmt_fai_list(parts[0], parts[1])

    if not left_data or not right_data:
        print("转换是失败")
        return None

    tail_str = f'{left_unit}{left_data}{index}{right_data}{right_unit}'

    return tail_str


def fmt_fai_list(left_key: str, right_key: str):
    """
    处理ΦxX*×的格式
    :param left_key:
    :param right_key:
    :return:
    """
    # if not index:
    #     index = "×"

    pattern = r'-?\d*\.?\d+'
    fai_matches = re.findall(pattern, left_key)
    if not fai_matches:
        print("转换是失败")
        return None
    matches = re.findall(pattern, right_key)
    if not matches:
        print("转换是失败")
        return None
    # print(matches)
    n0 = float(fai_matches[0]) if '.' in fai_matches[0] else int(fai_matches[0])
    n1 = float(matches[0]) if '.' in matches[0] else int(matches[0])
    return n0, n1


def fmt_time(value: str):
    """
    处理时间格式
    :param value: 入参
    :return:
    """
    # 定义正则表达式模式

    s = value.replace(" ", "")

    # 正则表达式匹配数字
    parts = re.split(r'[-/－——_]', s)
    print(parts)
    if len(parts) == 3:
        return parts[0] + '年' + parts[1] + '月' + parts[2] + '日'
    if len(parts) == 2:
        return parts[0] + '年' + parts[1] + '月'
    if len(parts) == 1:
        if parts[0].isdigit():
            return parts[0] + '年'
        else:
            if '年' in str(parts[0]):

                if '月' in str(parts[0]):
                    if str(parts[0])[-1].isdigit():
                        return str(parts[0]) + "日"
                    else:

                        return parts[0]

                else:
                    if str(parts[0])[-1].isdigit():

                        return str(parts[0]) + "月"
                    else:

                        return parts[0]

            else:
                print("转换是失败")
                return None
    else:
        print("转换是失败")
        return None

    # date_pattern = re.compile(
    #     r'^(\d{4}年\d{1,2}月\d{1,2}日|\d{4}年\d{1,2}月|\d{4}年|\d{1,2}月\d{1,2}日|\d{1,2}日|星期[一二三四五六日])$')

    # 测试字符串
    # test_strings = [
    #     "2001年3月7日",
    #     "2001年3月",
    #     "二〇〇一年三月七日",
    #     "二〇〇一年三月",
    #     "三月七日",
    #     "3月7日",
    #     "星期三"
    # ]
    #
    # # 验证每个字符串是否符合模式
    # for s in test_strings:
    #     if date_pattern.m(s):
    #         print(f"'{s}' 符合格式")
    #     else:
    #         print(f"'{s}' 不符合格式")

    # return  date_pattern


def fmt_general(value, target_unit='（kg/km）', unit_pos=''):
    """
    "通用（kg/km）,℃, ℉, K, °R, °C"
    :param value: 入参
    :param target_unit:  单位
    :param unit_pos:  存放位置 l 左边 r 右边
    :return:
    """

    if not value:
        print("转换是失败")
        return None
    value = value.replace(" ", "")
    pattern = r'-?\d*\.?\d+'
    fai_matches = re.findall(pattern, value)
    if not fai_matches:
        print("转换是失败")
        return None
    if unit_pos == 'l':
        return f"{target_unit}{fai_matches[0]}"
    return f"{fai_matches[0]}{target_unit}"


def fmt_altitude(value, target_unit='', index=''):
    """
    格式化组合单位字符串，默认单位放在数字后。
    :param value:
    :param target_unit:
    :param index:
    :return:
    """
    if not isinstance(value, str) or not value.strip():
        print("转换失败: 输入必须是字符串")

        return None
    index = index or "~"
    target_unit = target_unit or 'm'
    try:

        s = value.replace(" ", "")
        parts = re.split(r'[-－～~]', s)
        if len(parts) != 2:
            print("转换失败: 格式不正确，需要两个数值")
            return None
        left_data, right_data = fmt_fai_list(parts[0], parts[1])

        return f"{left_data}{target_unit}{index}{right_data}{target_unit}"

    except Exception as e:
        print(f"转换失败: {str(e)}")
        return None


def fmt_combined_units(value, left_unit='', right_unit='', index='', left_unit_pos='', right_unit_pos='', decimal=None,
                       decimal1=None):
    """
    格式化组合单位字符串，允许单位放在数字的前后。
    :param value: 输入字符串，包含两个数值，用分隔符（如 -, ～, ~, x, X, *, ×, +）分隔
    :param left_unit: 左侧单位，默认为 'm'
    :param right_unit: 右侧单位，默认为 'm'
    :param index: 分隔符，默认为 '~'
    :param left_unit_pos: 左侧单位位置，'l'（前）或 'post'（后），默认为 'post'
    :param right_unit_pos: 右侧单位位置，'l'（前）或 'post'（后），默认为 'post'
    :return: 格式化后的组合单位字符串，或 None（如果失败）
    """
    if not isinstance(value, str) or not value.strip():
        print("转换失败: 输入必须是字符串")
        return None
    index = index or "~"
    left_unit = left_unit or 'm'
    right_unit = right_unit or 'm'
    left_unit_pos = left_unit_pos or 'l'
    right_unit_pos = right_unit_pos or 'l'
    try:
        s = value.replace(" ", "")
        parts = re.split(r'[-－～~xX*×+]', s)

        if len(parts) != 2:
            print("转换失败: 格式不正确，需要两个数值")
            return None
        left_data, right_data = fmt_fai_list(parts[0], parts[1])
        left_data = my_round(left_data, decimal)
        right_data = my_round(right_data, decimal1)

        # 格式化左侧单位和数据
        if left_unit_pos == 'l':
            left_part = f"{left_unit}{left_data}"
        else:
            left_part = f"{left_data}{left_unit}"
        # 格式化右侧单位和数据
        if right_unit_pos == 'l':
            right_part = f"{right_data}{right_unit}"
        else:
            right_part = f"{right_unit}{right_data}"
        return f"{left_part}{index}{right_part}"

    except Exception as e:
        print(f"转换失败: {str(e)}")
        return None


import re


def fmt_combined_units_tail(value, left_unit='', right_unit='', index='~', decimal=None, decimal1=None):
    """
        格式化组合单位字符串，支持数值带单位，如 '25mm²×5m'
        :param value: 输入字符串，两个部分间用 -, ～, ~, x, X, *, ×, + 分隔
        :param left_unit: 左侧单位（可覆盖原始单位）
        :param right_unit: 右侧单位（可覆盖原始单位）
        :param index: 分隔符，默认 '~'
        :param decimal: 左值小数位
        :param decimal1: 右值小数位
        :return: 格式化后的字符串，如 '25.0mm²×5.0m'
        """

    def parse_value_with_unit(part):
        # 支持单位在前或后，如 mm²25、25mm²
        match = re.match(r'^([a-zA-Zμ²³%℃°]*)([\d.]+)([a-zA-Zμ²³%℃°]*)$', part)
        if not match:
            raise ValueError(f"无法解析数值和单位: {part}")
        return float(match.group(2)), match.group(1) + match.group(3)

    if not isinstance(value, str) or not value.strip():
        print("转换失败: 输入必须是非空字符串")
        return None

    # 默认参数设置
    index = index or "~"
    left_unit = left_unit or ''
    right_unit = right_unit or ''

    try:
        s = value.replace(" ", "")
        parts = re.split(r'[×xX\*\-~～＋+－]', s)
        if len(parts) != 2:
            print("转换失败: 输入应包含两个部分")
            return None

        left_val, parsed_left_unit = parse_value_with_unit(parts[0])
        right_val, parsed_right_unit = parse_value_with_unit(parts[1])

        left_val = my_round(left_val, decimal)
        right_val = my_round(right_val, decimal1)

        # 若未手动指定单位，则使用原始单位
        l_unit = left_unit if left_unit else parsed_left_unit
        r_unit = right_unit if right_unit else parsed_right_unit

        left_part = f"{left_val}{l_unit}"
        right_part = f"{right_val}{r_unit}"
        return f"{left_part}{index}{right_part}"
    except Exception as e:
        print(f"转换失败: {str(e)}")
        return None


def fmt_included_angle(value, left_unit='', right_unit='', index_=None):
    """
    格式化包含角度，例如：81°30'
    :param value:
    :param left_unit: 左单位
    :param right_unit: 右单位
    :param index_:  分割确认符号 默认"°"
    :return:
    """

    if not index_:
        index_ = "°"
    if index_ in value:

        # 找到 "*" 的位置
        value = value.replace(" ", "")
        value = value.split(index_)
        print(value)
        if "'" in value[1]:
            right_data = str(value[1])
        else:
            right_data = str(value[1]) + right_unit

        return str(value[0]) + left_unit + right_data

    pattern = r'-?\d*\.?\d+'
    matches = re.findall(pattern, value)
    if len(matches) != 2:
        # print(matches1)
        print("转换是失败")
        return None

    if isinstance(matches, int) and isinstance(matches, int):
        print("转换是失败")
        return None

    return str(matches[0]) + left_unit + str(matches[1]) + right_unit


# ========= 规格解析工具 =========
# 目的：支持 "Φ14×600米" 这类规格的按需抽取（左/右、直径、长度数值或单位）
_X_SEPS = ("×", "x", "X", "*")


def split_by_x(spec: str, seps=_X_SEPS):
    """按 ×/x/X/* 分隔，返回 (left, right)（去空格）；分不到返回 (spec, '')"""
    if not isinstance(spec, str):
        spec = str(spec or "")
    for s in seps:
        if s in spec:
            a, b = spec.split(s, 1)
            return a.strip(), b.strip()
    return spec.strip(), ""


def fmt_pick(spec: str, mode="right"):
    """
    统一入口：
      pick('Φ14×600米', 'left')     -> 'Φ14'
      pick('Φ14×600米', 'right')    -> '600米'
      pick('Φ14×600米', 'phi')      -> '14'
      pick('Φ14×600米', 'len_num')  -> '600'
      pick('Φ14×600米', 'len_unit') -> '米'
    """
    L, R = split_by_x(spec)
    if mode == "left":
        return L
    if mode == "right":
        return R
    if mode == "phi":
        m = re.search(r"[Φφ□]\s*(\d+(?:\.\d+)?)", L)
        return m.group(1) if m else ""
    if mode == "len":
        return R
    if mode == "len_num":
        m = re.search(r"(\d+(?:\.\d+)?)", R)
        return m.group(1) if m else ""
    if mode == "len_unit":
        # 右侧去掉数字后的非空部分即单位
        m = re.search(r"\d+(?:\.\d+)?\s*(.*)", R)
        return (m.group(1) or "").strip() if m else ""
    return ""


def fmt_float(s, default=None):
    """提取第一个数字（含小数）"""
    if s is None:
        return default
    m = re.search(r"-?\d+(?:\.\d+)?", str(s))
    return float(m.group(0)) if m else default


def fmt_num(s, default=None):
    """提取第一个数字（含小数）"""
    if s is None:
        return default
    m = re.search(r"-?\d+(?:\.\d+)?", str(s))
    return int(m.group(0)) if m else default


def extract_re(text: str, pattern: str, group: int = 1, default: str = ""):
    """自定义正则提取（兜底）"""
    m = re.search(pattern, str(text) or "")
    return m.group(group) if m else default


def remove_units_except_special_shapes(data: dict) -> dict:
    """
    去除字典中所有字符串值的单位（如 米、m/s、kV、° 等），但保留含 Φ/□ 等规格描述的完整字符串。
    结果仍为字符串，不转数值类型。
    """
    # 直径/方形等标记
    SHAPE_PATTERN = r'[ΦφØø∅⌀□]'

    # 修改后的单位列表 - 更精确的匹配
    UNITS = [
        r'\s*米\s*',  # 中文单位前后可能有空格
        r'\s*m(?:\s*/\s*s)?\s*',  # m, m/s 前后加空格限制
        r'\s*kV\s*',  # 千伏
        r'\s*°\s*',  # 度
        r'\s*度\s*',  # "角度"
        r'\s*秒\s*',
        r'\s*千伏\s*',  # 全称
        r'\s*高程\s*',  # 有时出现
        r'\s*海拔\s*',
    ]

    # 编译单位正则：匹配这些单位（独立出现或连写），但不破坏数字
    unit_regex = re.compile(r'|'.join(UNITS), re.I)

    def clean_value(s: str) -> str:
        s_trim = s.strip()

        # 规格描述：含 Φ/□ 等标记 → 不处理，原样返回
        if re.search(SHAPE_PATTERN, s_trim):
            return s_trim

        # 检查是否是里程标识（如 M192、K123+456 等）
        if re.search(r'^[A-Za-z]+\d', s_trim):
            return s_trim

        # 去除单位
        cleaned = unit_regex.sub('', s_trim)
        return cleaned.strip()

    # 遍历字典
    result = {}
    for key, value in data.items():
        if key == "工程名称":  # 跳过工程名称
            result[key] = value
        elif value is None:
            result[key] = None
        elif isinstance(value, str):
            result[key] = clean_value(value)
        else:
            result[key] = str(value)

    return result


if __name__ == "__main__":
    # 基本单位转换测试
    print("基本单位转换测试:")
    # 现有测试用例...
    # print(re_finditer('你好12.0米你好', FLOAT_PATTERN, UNITS_PATTERN))
    # print(re_split('你好Φ17.5×6.0m你好', FLOAT_PATTERN, INT_PATTERN, UNITS_PATTERN, ALL_SYMBOL_PATTERN))
    # print(re_split('你好10.0m~200.0m你好', FLOAT_PATTERN, INT_PATTERN, UNITS_PATTERN, ALL_SYMBOL_PATTERN))
    # print(re.search(FLOAT_PATTERN, 'a 1.5 a'))
    # print(fmt_angle("0°", '°'))
    # print(fmt_combined_units("Φ17.5×6m", "Φ", "", "×", "l", decimal1=0))
    # print(fmt_fai('2×80kN', right_unit="kN"))
    # print(fmt_time('2024年3月7日','-'))
    # print(fmt_count1("ssssss48888.94988（kg/km）","（kg/km）"))
    # print(fmt_included_angle("3 8 1°30",'°',"'"))、
    # print(fmt_fai("K455+200m", "T", "M", "+"))
    # print(fmt_combined_units("∮5  0*6  m","∮","","*","l"))
    # print(fmt_general(" 最高气温 40℃ ", '℃'))
    # print(fmt_fai("K455  +    2  0 0 m",'K','m','+'))
    # print(match('16.0mm²铜线', ('number',0), 'length_unit2', 'all'))
    # print(fmt_length('16.0mm', target_unit='mm'))
    # print(fmt_combined_units('Φ17.5×6.1m',"Φ","","×","l", decimal1=0))
    # print(fmt_angle("83°23′"))  # 输出: 83°23′
    # print(fmt_angle("83°23′0″"))  # 输出: 83°23′
    # print(fmt_angle("83°23′15.5″"))  # 输出: 83°23′15.50″
    # print(fmt_angle("83°23′15.5″", "度"))  # 输出: 83.3876度
    # print(fmt_angle("83.3875", '', 1))  # 输出: 83°23′15.0″
    # print(fmt_count('2', '双'))
    # print(fmt_angle(" 45°"))
    # print(fmt_angle("83度23分15秒"))
    # print()
    # print(fmt_general('1t', 'T'))
    # print(fmt_voltagelevel("±800", 'kV'))
    # print(fmt_general("27m/s", '/s'))
    # print(fmt_general("2.49°", '°'))
    # print(fmt_general("8", 'φ', 'l'))

    # print(fmt_combined_units_tail("25mm²×5m","mm²","m","×",))

    # print(fmt_general("27Φ", 'Φ'))

    # print(fmt_combined_units("Φ17.5×6m", "Φ",
    #                          "", "×", "l",
    #                          decimal1=0))
    # print(fmt_combined_units("∮5  0*6  m", "∮", "", "*", "l"))

    print(f"fmt_pick(_value_t1, 'left'):{fmt_pick('Φ16×300m', 'phi')}")