
import re

# 提取意图参数
def main(arg1: str) -> dict:
    result = {}
    result['方案类型'] = extract_scheme_type(arg1)
    if result['方案类型'] == '跨输电线':
        result['电压等级'] = extract_voltage_level(arg1)
    return {
        result: '方案类型' in result
    }

# 方案类型
def extract_scheme_type(text):
    config = {
        '跨铁路': ['铁路'],
        '跨公路': ['铁路'],
        '跨输电线': ['输电线','线路'],
    }
    result = next((k for k,v in config.items() for a in v if a in text), None)
    return result

# 电压等级
def extract_voltage_level(text):
    """
    从文本中提取电压等级信息
    返回格式: 字符串 (如 "220kV"、"±800kV"、"35千伏") 或 None
    """
    # 匹配带±符号的直流电压（如±800kV）
    dc_pattern = r'[±＋-]\s*\d+\s*[kK千][V伏]'
    # 匹配常规交流电压（220kV、500千伏等）
    ac_pattern = r'\d+\s*[kK千]?\s*[V伏]'
    
    # 优先匹配直流电压
    match = re.search(dc_pattern, text)
    if not match:
        match = re.search(ac_pattern, text)
    
    if match:
        # 标准化输出格式
        voltage = match.group()
        # 去除空格
        voltage = re.sub(r'\s+', '', voltage)
        # 统一"千"和"k"
        voltage = voltage.replace('千', 'k').replace('K', 'k')
        # 确保V是大写
        voltage = voltage.replace('v', 'V').replace('伏', 'V')
        return voltage
    return None
    
