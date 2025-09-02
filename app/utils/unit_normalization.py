import re


def remove_units_except_special_shapes(data: dict) -> dict:
    """
    去除字典中所有字符串值的单位（如 米、m/s、kV、° 等），但保留含 Φ/□ 等规格描述的完整字符串。
    结果仍为字符串，不转数值类型。
    """
    # 直径/方形等标记
    SHAPE_PATTERN = r'[ΦφØø∅⌀□]'

    # 常见单位列表（可扩展）
    UNITS = [
        r'米',  # 中文
        r'm(?:\s*/\s*s)?',  # m, m/s
        r'kV',  # 千伏
        r'°',  # 度
        r'度',  # “角度”
        r's',  # 秒（配合 m/s）
        r'千伏',  # 全称
        r'秒',
        r'高程',  # 有时出现
        r'海拔',
    ]

    # 编译单位正则：匹配这些单位（独立出现或连写），但不破坏数字
    unit_regex = re.compile(r'|'.join(UNITS), re.I)

    def clean_value(s: str) -> str:
        s_trim = s.strip()

        # 规格描述：含 Φ/□ 等标记 → 不处理，原样返回
        if re.search(SHAPE_PATTERN, s_trim):
            return s_trim

        # 去除单位：在去除单位时，保留数字、点、×、-、# 等有效字符
        # 先替换掉所有匹配的单位为空
        cleaned = unit_regex.sub('', s_trim)

        # 可选：去除单位后可能留下多余空格或符号，可进一步清理
        # 例如： " 30 ° " → "30"，但保留 "N1669" 这类编号
        # 我们不去动结构，只删单位，所以直接返回
        return cleaned.strip()

    # 遍历字典
    result = {}
    for key, value in data.items():
        if value is None:
            result[key] = None
        elif isinstance(value, str):
            result[key] = clean_value(value)
        else:
            # 非字符串、非 None，转成字符串再处理（可选）
            # 如果你希望跳过非字符串，可以直接赋原值
            result[key] = str(value)  # 或保留原值：value

    return result


from typing import Dict, Any, Optional
import logging

def merge_context(
    res: Dict[str, Any],
    ctx: Dict[str, Any],
    logger: Optional[logging.Logger] = None,
    prefix: str = ""
) -> Dict[str, Any]:
    """
    通用上下文合并函数：用 ctx 中非空值覆盖 res 中同名字段（仅限 res 已存在的 key）

    :param res: 主结果字典（将被修改）
    :param ctx: 上下文字典（来源）
    :param logger: 日志器，如果为 None 则使用默认 logger
    :param prefix: 日志前缀，用于标识模块/场景
    :return: 修改后的 res
    """
    if not isinstance(res, dict):
        raise ValueError("res must be a dict")
    if not isinstance(ctx, dict):
        return res  # 忽略非字典 ctx

    log = logger or logging.getLogger(__name__)
    prefix_str = f"[{prefix}] " if prefix else ""

    for key, new_value in ctx.items():
        if key not in res:
            continue  # 只覆盖 res 中已有的字段

        old_value = res[key]

        # 忽略无效 new_value
        if new_value is None:
            continue
        if isinstance(new_value, str) and not new_value.strip():
            continue

        # ① 值未变化就别写别打日志
        if new_value == old_value:
            continue

        res[key] = new_value
        # ② 仅在确实发生变化时记录覆盖
        log.info("%s字段 '%s' 被覆盖: %r → %r",
                 prefix_str, key, old_value, new_value)

    return res

