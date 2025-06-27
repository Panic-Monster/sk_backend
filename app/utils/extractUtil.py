# 单位格式化
import re
import types
import string

# 电压等级

# 标段名称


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

#清洗字符串，移除所有标点符号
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
    match = re.match(r'^\s*(\d[\d\s]*\.?[\d\s]*)([a-zA-Z0-9\s\^\/\·\(\)²³\u4e00-\u9fff°′″]*)$', s)
    if match:
        value = match.group(1)  # 数值部分
        value = re.sub(r"\s+", "", value)
        target_unit = match.group(2)   # 单位部分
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
    match = re.match(r'^([\s\D]*)(\d[\d\s]*\.?[\d\s]*)([a-zA-Z0-9\s\^\/\·\(\)²\u4e00-\u9fff]*)$', s)
    if match:
        prefix = match.group(1)  # 前缀部分
        prefix = re.sub(r"\s+", "", prefix)
        value = match.group(2)  # 数值部分
        value = re.sub(r"\s+", "", value)
        target_unit = match.group(3)   # 单位部分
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
    match = re.search(pattern, str(a), re.VERBOSE)
    if not match:
        return None, None, None, None, None, None
    groups = match.groups()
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
        unit = next((k for k,v in mp.items() if k.lower() == unit.lower()), None)
    return unit

"""
格式化单位：转换单位大小写
"""
def get_unit_ratio(unit: str, mp: dict = {}, default_ratio = None):
    if not isinstance(unit, str):
        return default_ratio
    unit_ratio = next((v for k,v in mp.items() if k.lower() == unit.lower()), default_ratio)
    return unit_ratio

"""
a: 输入
target_unit: 格式化后的单位
decimal: 小数个数
mp: 单位换算map
"""
def fmt_fn(value: int or float, source_unit: str = '', target_unit: str = '', decimal = None, mp: dict = {}, replacelamb = None):
    if isinstance(replacelamb, types.LambdaType):
        value,source_unit = replacelamb(value, source_unit)
    # print(n, u)
    if value is None: return None
    if mp:
        # 获取默认单位
        if source_unit is None:
            source_unit = next((k for k,v in mp.items() if v == 1), None)
        else:
            # 支持大小写匹配
            source_unit = next((k for k,v in mp.items() if k.lower() == source_unit.lower()), None)
        # 单位不满足
        if source_unit not in mp or target_unit not in mp:
            return None
        # 单位换算
        value = value * mp[source_unit] / mp[target_unit]
    else:
        pass
    # 保留n位小数
    if isinstance(decimal, int):
        if decimal:
            value = round(value, decimal)
        else:
            value = int(round(value, decimal))
    # 添加单位
    if target_unit:
        value = f'{value}{target_unit}'
    return value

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
    if isinstance(decimal, int):
        value = round(value, decimal) if decimal else int(round(value, decimal))
    # 添加单位
    value = f'{value}{target_unit}'
    # 返回
    return value

# 电压单位映射
voltagelevel = {
    'V': 1,
    'kV': 1000,
    'MV': 1000000,  # 添加兆伏
    '伏':1,
    '千伏':1000,
    '兆伏':1000000,
}
def fmt_voltagelevel(a, target_unit='', decimal=0, default_value=''):
    # 分离
    p,n,u = split_prefix_value_unit(a)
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
    value = n * ratio/default_ratio
    # 保留小数
    if isinstance(decimal, int):
        value = round(value, decimal) if decimal else int(round(value, decimal))
    # 添加单位
    value = f'{p}{value}{target_unit}'
    # 返回
    return value

# 重量/力单位映射
weight_map = {
    "t": 1000,            # 吨，1000千克
    "吨": 1000,           # 中文"吨"
    "kg": 1,              # 千克
    "g": 0.001,           # 克
    "mg": 1e-6,           # 毫克
    "ug": 1e-9,           # 微克
    "kN": 101.9716,       # 千牛，约等于101.9716千克
    "N": 0.1019716,       # 牛顿，约等于0.1019716千克
}
def fmt_weight(a, target_unit='', decimal=2, default_value=''):
    # 分离
    n,unit = split_value_unit(a)
    
    # 默认单位
    if not target_unit and default_value:
        default_n, default_unit = split_value_unit(default_value)
        target_unit = default_unit
    
    target_ratio = get_unit_ratio(target_unit, weight_map, 1)
    # 标准化单位
    ratio = get_unit_ratio(unit, weight_map, target_ratio)
    # 单位换算
    value = n * ratio/target_ratio
    # 保留小数
    if isinstance(decimal, int):
        value = round(value, decimal) if decimal else int(round(value, decimal))
    # 添加单位
    value = f'{value}{target_unit}'
    # 返回
    return value

#修改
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
#清洗和验证土质类型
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
def fmt_compound(a, target_unit='', default_value=''):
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
    return str(round(result, 6)) + target_unit

# 角度单位映射
angle_map = {
    "°": 1, "度": 1,
    "'": 1/60, "′": 1/60, "分": 1/60,
    '"': 1/3600, "″": 1/3600, "秒": 1/3600,
    # "rad": 57.29578
}
def fmt_angle(a, target_unit='', decimal=2, default_value=''):
    """
    最终修正版角度转换函数
    :param a: 输入角度值或字符串
    :param target_unit: 目标单位(空字符串时返回度分秒格式)
    :param decimal: 小数位数
    :return: 转换后的字符串
    """
    # 分离
    d,du,m,mu,s,su = split_angle(a)
    if d is None and m is None and s is None:
        return None
    # 默认单位
    if not target_unit and default_value:
        d1,du1,m1,mu1,s1,su1 = split_angle(default_value)
        target_unit = du1
    if target_unit is None:
        print('[fmt_angle] error: target_unit = ', target_unit)
        return None
    
    if not isinstance(d, (int, float)):
        d = 0
    if not isinstance(m, (int, float)):
        m = 0
    if not isinstance(s, (int, float)):
        s = 0
    
    # 转换成度
    value = d * get_unit_ratio(du if du else '度', angle_map, 0) + m * get_unit_ratio(mu if mu else '分', angle_map, 0) + s * get_unit_ratio(su if su else '秒', angle_map, 0)
    if isinstance(decimal, int):
        value = round(value, decimal) if decimal else int(round(value, decimal))
    value = str(value) + target_unit
    return value
    
# 密度单位映射
density_map = {
    "kg/m3": 1,           # 千克每立方米
    "kg/m³": 1,           # 千克每立方米（带立方符号）
    "g/cm3": 1000,        # 克每立方厘米
    "g/cm³": 1000,        # 克每立方厘米（带立方符号）
    "t/m3": 1000,         # 吨每立方米
    "t/m³": 1000,         # 吨每立方米（带立方符号）
    "kg/L": 1000,         # 千克每升
    "g/L": 1,             # 克每升
    "mg/cm3": 1,          # 毫克每立方厘米
    "mg/cm³": 1,          # 毫克每立方厘米（带立方符号）
}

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
    n,u = split_value_unit(a)
    # 默认单位
    if not target_unit and default_value:
        default_n,default_unit = split_value_unit(default_value)
        target_unit = default_unit
    
    return fmt_fn(n, u, target_unit = target_unit, mp = density_map)


# if __name__ == "__main__":
#     # 基本单位转换测试
#     print("基本单位转换测试:")
#     # 现有测试用例...

#     print(fmt_compound('17.0kg/m³', 'kg/m³'))