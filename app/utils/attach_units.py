import re
from typing import Any, Dict


_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")

def _to_compact_str(val: Any) -> str:
    """把数值/字符串转成紧凑数字字符串（去掉多余的尾随0），非数值保持原样去空白。"""
    if isinstance(val, (int, float)):
        s = f"{float(val):.6f}".rstrip("0").rstrip(".")
        return s if s else "0"
    s = str(val).strip().replace("，", ",")
    # 若字符串里有数字，尽量规范一下（可选）
    m = _NUM_RE.search(s)
    if m and s == m.group(0):
        num = float(m.group(0))
        s = f"{num:.6f}".rstrip("0").rstrip(".")
        s = s if s else "0"
    return s

# 计算书单位处理
def attach_units_for_calc(count_param: Dict[str, Any]) -> Dict[str, Any]:
    """
    将计算书参数统一附上单位（只追加，不做换算；'导线计算重量' 请先调用 normalize_conductor_weight）。
    已带相同单位的不重复追加；空值跳过；其它键保持不变。
    """
    units_map = {
        "跨越档档距": "m",
        "被跨越物至邻近杆塔距离": "m",
        "导线绝缘子串长度": "m",
        "导线计算重量": "kg/km",
        "导线水平张力": "N",
        "导线外径": "mm",
        "地线与导线的水平距离": "m",
        "被跨越线路导线线宽": "m",
        "被跨越线路距跨越线路起始桩塔位中心点距离": "m",
        "被跨越线路距跨越线路终止桩塔位中心点距离": "m",
        "承载索公称直径": "mm",
        "跨越档小号侧塔位中心桩至跨越点的水平距离": "m",
        "跨越档小号侧塔位导线悬挂位置相对于高程基准面": "m",
        "跨越点被跨电力线最高点高度相对于高程基准面": "m",
        "外侧子导线间水平距离": "m",
        "横梁自重的一半": "N",
        "横担宽度": "m",
        "悬吊点B到横梁平面垂直距离": "m",
        "地锚埋深": "m",
    }

    for key, unit in units_map.items():
        if key not in count_param:
            continue
        val = count_param.get(key)
        if val is None or (isinstance(val, str) and not val.strip()):
            continue

        s = _to_compact_str(val)
        # 已带相同单位则跳过；统一小写比较
        if str(s).lower().endswith(unit.lower()):
            count_param[key] = s  # 保持原样
        else:
            # 简单去掉尾部空格再追加单位（不做单位换算）
            count_param[key] = f"{s}{unit}"

    return count_param


if __name__ == '__main__':
    out = {
        "跨越档档距":"123",
        "被跨越物至邻近杆塔距离":"",
        "外侧子导线间水平距离": None,
        "悬吊点B到横梁平面垂直距离":""
    }
    attach_units_for_calc(out)
    print(out)

    pass