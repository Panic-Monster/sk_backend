import logging
import os
import uuid

import requests
from docx import Document
from typing import Dict, List, Optional, Any
from configs import app_config

logger = logging.getLogger(__name__)
_ALLOWED_IMG_EXT = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg')

unit_keys = ["建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称", "运行单位名称"]

wire_keys = ["导线型号", "导线总截面", "导线外径", "导线弹性模量", "导线膨胀系数",
             "导线计算重量", "导线额定拉断力", "导线安全系数", "导线最大使用应力", "导线平均使用应力"]

ground_keys = ["地线型号", "地线总截面", "地线外径", "地线弹性模量", "地线膨胀系数",
               "地线计算重量", "地线额定拉断力", "地线安全系数", "地线最大使用应力", "地线平均使用应力"]

cable_all_keys = ["光缆1型号", "光缆1总截面", "光缆1外径", "光缆1弹性模量", "光缆1膨胀系数",
                  "光缆1计算重量", "光缆1额定拉断力", "光缆1安全系数", "光缆1最大使用应力",
                  "光缆1平均使用应力",
                  "光缆2型号", "光缆2总截面", "光缆2外径", "光缆2弹性模量", "光缆2膨胀系数",
                  "光缆2计算重量", "光缆2额定拉断力", "光缆2安全系数", "光缆2最大使用应力",
                  "光缆2平均使用应力"]

cable_keys = ["光缆型号", "光缆总截面", "光缆外径", "光缆弹性模量", "光缆膨胀系数",
              "光缆计算重量", "光缆额定拉断力", "光缆安全系数", "光缆最大使用应力",
              "光缆平均使用应力"]

# 光缆字段模糊匹配映射（key: cable_keys中的字段，value: 用于模糊匹配的关键词列表）
CABLE_FIELD_MAPPING = {
    "光缆型号": ["光缆型号", "企标型号", "opgw-"],
    "光缆总截面": ["承载截面积", "as面积", "总截面"],
    "光缆外径": ["光缆直径", "外径"],
    "光缆弹性模量": ["杨氏模量", "e-modulus", "弹性模量"],
    "光缆膨胀系数": ["热膨胀系数", "膨胀系数"],
    "光缆计算重量": ["光缆重量", "单位重量"],
    "光缆额定拉断力": ["标称抗张强度", "rts", "额定拉断力"],
    "光缆安全系数": ["安全系数"],
    "光缆最大使用应力": ["最大允许工作应力", "mat", "40%rts", "最大使用应力"],
    "光缆平均使用应力": ["每日应力", "eds", "16%~25%rts", "平均使用应力"]
}

OCR_CONFIG = {
    "跨输电线": {
        "design_spec_v2": [*unit_keys, *wire_keys, *ground_keys, *cable_all_keys]
    },
    "跨高速": {
        "gao_su_design_spec_v2": [*unit_keys, *wire_keys, *ground_keys, *cable_all_keys],
        "gao_su_tower_detail_v6": ["跨越高速起始桩桩型",
                                   "跨越高速终止桩桩型",
                                   "跨越高速起始桩呼高",
                                   "跨越高速终止桩呼高",
                                   "跨越高速起始桩全高",
                                   "跨越高速终止桩全高",
                                   "跨越高速起始桩地线横担宽度",
                                   "跨越高速终止桩地线横担宽度",
                                   "跨越高速起始桩导线横担宽度",
                                   "跨越高速终止桩导线横担宽度"]
    },
    "跨铁路": {
        "design_spec_v2": [*unit_keys, *wire_keys, *ground_keys, *cable_keys],
        "tie_lu_tower_detail_v6": ["跨越线路起始桩桩型",
                                   "跨越线路终止桩桩型",
                                   "跨越线路起始桩呼高",
                                   "跨越线路终止桩呼高",
                                   "跨越线路起始桩全高",
                                   "跨越线路终止桩全高",
                                   "跨越线路起始桩地线横担宽度",
                                   "跨越线路终止桩地线横担宽度",
                                   "跨越线路起始桩导线横担宽度",
                                   "跨越线路终止桩导线横担宽度"]
    },
}

# 字段映射关系：OCR返回的key -> 标准字段名
FIELD_MAPPING = {
    # 导线字段映射
    "导线型号": "导线型号",
    "导线总截面": "导线总截面",
    "导线外径": "导线外径",
    "弹性模量": "导线弹性模量",
    "热膨胀系数": "导线膨胀系数",
    "计算质量": "导线计算重量",
    "额定拉断力（RTS）": "导线额定拉断力",
    "导线安全系数": "导线安全系数",
    "最大使用张力kN": "导线最大使用应力",
    # 地线字段映射
    "地线型号": "地线型号",
    "面积(mm2)": "地线总截面",
    "外径(mm)": "地线外径",
    "弹性模量(MPa)": "地线弹性模量",
    "线膨胀系数(×10-6/\"C)": "地线膨胀系数",
    "单位重量(kg/km)": "地线计算重量",
    "最小拉断力(kN)": "地线额定拉断力",
    "安全系数": "地线安全系数",
    "最大使用张力kN": "地线最大使用应力",
    "平均运行张力kN": "地线平均使用应力",
    # 光缆字段映射（基础映射，实际解析用CABLE_FIELD_MAPPING）
    "光缆型号规格：": "光缆1型号",
    "企标型号：": "光缆1型号",
    "光缆直径：": "光缆1外径",
    "光缆重量：": "光缆1计算重量",
    "承载截面积": "光缆1总截面",
    "AS面积": "光缆1总截面",
    "标称抗张强度（RTS）": "光缆1额定拉断力",
    "杨氏模量（E-Modulus）": "光缆1弹性模量",
    "热膨胀系数": "光缆1膨胀系数",
    "最大允许工作应力（MAT）（40%RTS）": "光缆1最大使用应力",
    "每日应力（EDS）（16%~25%RTS）": "光缆1平均使用应力",
    # 单位字段映射
    "建设单位：": "建设管理单位名称",
    "设计单位：": "设计单位名称",
    "监理单位：": "监理单位名称",
    "施工单位：": "施工单位名称",
    "运行单位：": "运行单位名称"
}


def parse_unit_data(data: List[List[str]], result: Dict[str, Any]):
    """解析单位信息数据"""
    for row in data:
        if len(row) < 1:
            continue

        row_text = " ".join([str(item).strip() for item in row])

        if "建设单位：" in row_text:
            result["建设管理单位名称"] = row_text.split("建设单位：")[-1].strip()
        elif "设计单位：" in row_text:
            result["设计单位名称"] = row_text.split("设计单位：")[-1].strip()
        elif "监理单位：" in row_text:
            result["监理单位名称"] = row_text.split("监理单位：")[-1].strip()
        elif "施工单位：" in row_text:
            result["施工单位名称"] = row_text.split("施工单位：")[-1].strip()
        elif "运行单位：" in row_text:
            result["运行单位名称"] = row_text.split("运行单位：")[-1].strip()


def identify_data_type(data: List[List[str]]) -> str:
    """
    增强版数据类型识别：支持模糊匹配、多特征验证、表格结构分析
    返回：wire(导线)/ground(地线)/cable(光缆)/unit(单位)/unknown(未知)
    """
    # 扁平化数据，便于匹配（去除空格、换行，转为小写）
    flat_data = []
    for row in data:
        for item in row:
            if isinstance(item, str):
                # 去除空格、制表符、换行符，转为小写
                clean_item = item.strip().replace(" ", "").replace("\t", "").replace("\n", "").lower()
                flat_data.append(clean_item)
    flat_str = "|".join(flat_data)

    # 1. 单位信息识别（优先级最高，文本特征明显）
    unit_keywords = ["建设单位", "设计单位", "施工单位", "监理单位", "运行单位"]
    if any(keyword in flat_str for keyword in unit_keywords):
        return "unit"

    # 2. 导线数据识别（多特征组合验证）
    wire_keywords = [
        "导线", "jl1/g2a", "分裂数", "铝(铝合金)", "钢", "导线外径",
        "额定拉断力", "计算质量", "直流电阻", "弹性模量", "热膨胀系数"
    ]
    wire_match_count = sum(1 for kw in wire_keywords if kw in flat_str)
    # 表格标题包含"导线" 或 匹配到3个以上导线特征字段
    if "导线" in flat_str or wire_match_count >= 3:
        return "wire"

    # 3. 地线数据识别（多特征组合验证）
    ground_keywords = [
        "地线", "jlb20a", "面积(mm2)", "单位重量", "最小拉断力",
        "安全系数", "最大使用张力", "平均运行张力", "线膨胀系数"
    ]
    ground_match_count = sum(1 for kw in ground_keywords if kw in flat_str)
    # 表格标题包含"地线" 或 匹配到3个以上地线特征字段
    if "地线" in flat_str or ground_match_count >= 3:
        return "ground"

    # 4. 光缆数据识别（多特征组合验证）
    cable_keywords = [
        "光缆", "opgw", "光纤", "企标型号", "光缆直径", "光缆重量",
        "承载截面积", "标称抗张强度", "杨氏模量", "短路电流"
    ]
    cable_match_count = sum(1 for kw in cable_keywords if kw in flat_str)
    # 表格标题包含"光缆" 或 匹配到3个以上光缆特征字段
    if "光缆" in flat_str or cable_match_count >= 3:
        return "cable"

    # 5. 兜底：通过表格结构辅助判断
    # 导线/地线表格通常有"冰区"列（15mm/20mm）
    if any("15mm" in item and "20mm" in item for item in flat_data):
        # 有冰区列 + 包含导线/地线特征词
        if "导线" in flat_str:
            return "wire"
        elif "地线" in flat_str:
            return "ground"

    return "unknown"


def parse_wire_data(data: List[List[str]], text_fields: Dict[str, Any], result: Dict[str, Any]):
    """优化导线解析：支持更多字段别名、空值处理、键存在性检查"""
    # 扩展字段映射（支持更多OCR识别变体）
    wire_field_mapping = {
        "导线型号": "导线型号",
        "导线总截面": "导线总截面",
        "导线外径": "导线外径",
        "导线外径mm": "导线外径",  # 别名1
        "外径mm": "导线外径",  # 别名2
        "弹性模量": "导线弹性模量",
        "弹性模量egpa": "导线弹性模量",  # 别名
        "热膨胀系数": "导线膨胀系数",
        "热膨胀系数αx10-6": "导线膨胀系数",  # 别名
        "计算质量": "导线计算重量",
        "计算质量kg/km": "导线计算重量",  # 别名
        "额定拉断力": "导线额定拉断力",
        "额定拉断力（rts）kn": "导线额定拉断力",  # 别名
        "最大使用张力": "导线最大使用应力",
        "最大使用张力kn": "导线最大使用应力",  # 别名
        "总": "导线总截面"  # 总截面积的别名
    }

    # 优先解析text_fields
    for ocr_key, std_key in wire_field_mapping.items():
        # 检查标准字段是否在结果字典中
        if std_key not in result:
            continue

        if ocr_key in text_fields:
            value = text_fields[ocr_key]
            if value and value != [] and value is not None:
                result[std_key] = value[0] if isinstance(value, list) and len(value) == 1 else str(value)

    # 解析原始data（处理表格行数据）
    for row in data:
        if len(row) < 2:
            continue
        # 清洗行数据
        row_clean = [str(item).strip().lower() for item in row]
        row_raw = [str(item).strip() for item in row]

        # 逐行匹配字段
        for i, cell in enumerate(row_clean):
            try:
                if "导线型号" in cell:
                    result["导线型号"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "外径" in cell and "mm" in cell:
                    result["导线外径"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "总" in cell and "导线总截面" in result:  # 先检查键是否存在
                    # 只有当导线总截面还未识别时才赋值
                    if not result["导线总截面"] or result["导线总截面"] == "未识别":
                        result["导线总截面"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "计算质量" in cell:
                    result["导线计算重量"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "弹性模量" in cell:
                    result["导线弹性模量"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "热膨胀系数" in cell:
                    result["导线膨胀系数"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "额定拉断力" in cell:
                    result["导线额定拉断力"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "最大使用张力" in cell:
                    result["导线最大使用应力"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
            except KeyError as e:
                logger.warning(f"导线解析时缺少字段：{e}，跳过该字段解析")
                continue


def parse_ground_data(data: List[List[str]], text_fields: Dict[str, Any], result: Dict[str, Any]):
    """优化地线解析：支持更多字段别名、空值处理、键存在性检查"""
    ground_field_mapping = {
        "地线型号": "地线型号",
        "面积(mm2)": "地线总截面",
        "面积": "地线总截面",  # 别名
        "外径(mm)": "地线外径",
        "外径": "地线外径",  # 别名
        "弹性模量(mpa)": "地线弹性模量",
        "弹性模量": "地线弹性模量",  # 别名
        "线膨胀系数": "地线膨胀系数",
        "单位重量(kg/km)": "地线计算重量",
        "单位重量": "地线计算重量",  # 别名
        "最小拉断力(kn)": "地线额定拉断力",
        "最小拉断力": "地线额定拉断力",  # 别名
        "安全系数": "地线安全系数",
        "最大使用张力kn": "地线最大使用应力",
        "平均运行张力kn": "地线平均使用应力"
    }

    # 优先解析text_fields
    for ocr_key, std_key in ground_field_mapping.items():
        # 检查标准字段是否在结果字典中
        if std_key not in result:
            continue

        if ocr_key in text_fields:
            value = text_fields[ocr_key]
            if value and value != [] and value is not None:
                result[std_key] = value[0] if isinstance(value, list) and len(value) == 1 else str(value)

    # 解析原始data
    for row in data:
        if len(row) < 2:
            continue
        row_clean = [str(item).strip().lower() for item in row]
        row_raw = [str(item).strip() for item in row]

        for i, cell in enumerate(row_clean):
            try:
                if "地线型号" in cell:
                    result["地线型号"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "面积" in cell:
                    result["地线总截面"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "外径" in cell:
                    result["地线外径"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "单位重量" in cell:
                    result["地线计算重量"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "弹性模量" in cell:
                    result["地线弹性模量"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "线膨胀系数" in cell:
                    result["地线膨胀系数"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "最小拉断力" in cell:
                    result["地线额定拉断力"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "安全系数" in cell:
                    result["地线安全系数"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "最大使用张力" in cell:
                    result["地线最大使用应力"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
                elif "平均运行张力" in cell:
                    result["地线平均使用应力"] = row_raw[i + 1] if i + 1 < len(row_raw) else ""
            except KeyError as e:
                logger.warning(f"地线解析时缺少字段：{e}，跳过该字段解析")
                continue


def parse_cable_data(data: List[List[str]], text_fields: Dict[str, Any], result: Dict[str, Any], cable_index: int = 1):
    """
    光缆解析：支持单个文件对应单个光缆，按序号匹配cable_all_keys
    :param data: OCR返回的原始数据（单个光缆）
    :param text_fields: OCR返回的文本字段
    :param result: 结果存储字典
    :param cable_index: 光缆序号（1、2），对应"光缆1**"、"光缆2**"
    """
    cable_prefix = f"光缆{cable_index}"
    logger.info(f"开始解析第{cable_index}个光缆数据")

    # 优先解析text_fields（基于CABLE_FIELD_MAPPING的模糊匹配）
    for std_field, keywords in CABLE_FIELD_MAPPING.items():
        # 构建目标字段名（如"光缆型号" → "光缆1型号"）
        target_key = f"{cable_prefix}{std_field[2:]}"
        if target_key not in result:
            continue

        # 跳过已识别的值
        if result[target_key] and result[target_key] != "未识别":
            continue

        # 模糊匹配text_fields中的键
        for ocr_key in text_fields:
            ocr_key_clean = ocr_key.strip().lower().replace(" ", "")
            if any(kw.lower() in ocr_key_clean for kw in keywords):
                value = text_fields[ocr_key]
                if value and value != [] and value is not None:
                    result[target_key] = value[0] if isinstance(value, list) and len(value) == 1 else str(value)
                break

    # 解析原始data（逐行模糊匹配）
    for row in data:
        if len(row) < 1:
            continue

        # 清洗行数据
        row_clean = [str(item).strip().lower().replace(" ", "") for item in row]
        row_raw = [str(item).strip() for item in row]
        row_str = "|".join(row_clean)

        try:
            # 遍历所有光缆字段进行模糊匹配
            for std_field, keywords in CABLE_FIELD_MAPPING.items():
                target_key = f"{cable_prefix}{std_field[2:]}"
                if target_key not in result:
                    continue

                # 跳过已识别的值
                if result[target_key] and result[target_key] != "未识别":
                    continue

                # 检查当前行是否包含该字段的关键词
                if any(kw.lower().replace(" ", "") in row_str for kw in keywords):
                    # 提取对应的值（找到关键词所在位置，取后面的第一个非空值）
                    value = ""
                    for i, cell in enumerate(row_clean):
                        if any(kw.lower().replace(" ", "") in cell for kw in keywords):
                            # 取当前位置后面的第一个非空值
                            for j in range(i + 1, len(row_raw)):
                                if row_raw[j] and row_raw[j].strip():
                                    value = row_raw[j].strip()
                                    break
                            break

                    if value:
                        result[target_key] = value

        except Exception as e:
            logger.warning(f"光缆{cable_index}解析时出错（字段：{std_field}）：{e}，跳过该字段")
            continue

    # 特殊处理：光缆型号的备选字段（企标型号优先级低于光缆型号规格）
    model_key = f"{cable_prefix}型号"
    if model_key in result and (not result[model_key] or result[model_key] == "未识别"):
        for row in data:
            row_text = " ".join([str(item).strip() for item in row])
            if "光缆型号规格：" in row_text:
                result[model_key] = row_text.split("光缆型号规格：")[-1].strip()
                break
            elif "企标型号：" in row_text:
                result[model_key] = row_text.split("企标型号：")[-1].strip()
                break


def post_ocr_single(file: Dict[str, str], param: list, cable_index: int = None) -> Optional[Dict[str, Any]]:
    """
    单个文件的OCR识别和解析
    :param file: 单个文件信息
    :param param: 解析字段列表
    :param cable_index: 光缆序号（仅当数据类型为cable时有效）
    :return: 包含解析结果、原始数据、文本字段的字典，或None
    """
    try:
        resp = requests.post(
            app_config.OCR_SERVICE,
            files={'file': open(file['path'], 'rb')},
            timeout=360
        )
        status = resp.status_code
        body = None

        if status == 200:
            try:
                body = resp.json()
            except ValueError:
                logger.error("OCR返回数据不是合法JSON")
                return None

            if isinstance(body, dict):
                code = str(body.get("code", "")).strip()
                data = body.get("data", [])
                text_fields = body.get("text_fields", {})

                if code == "200":
                    logger.info(f"OCR返回参数：data={data}, text_fields={text_fields}")
                    print(f"OCR返回参数：data={data}, text_fields={text_fields}")
                    # 初始化结果字典
                    result = {}
                    for field in param:
                        result[field] = "未识别"

                    # 识别数据类型并解析
                    data_type = identify_data_type(data)
                    logger.info(f"识别数据类型：{data_type}")

                    if data_type == "wire":
                        parse_wire_data(data, text_fields, result)
                    elif data_type == "ground":
                        parse_ground_data(data, text_fields, result)
                    elif data_type == "cable" and cable_index:
                        # 指定光缆序号，解析为对应的"光缆1**"、"光缆2**"
                        parse_cable_data(data, text_fields, result, cable_index)
                    elif data_type == "cable" and not cable_index:
                        # 未指定序号时，默认解析为光缆1（兼容原有逻辑）
                        parse_cable_data(data, text_fields, result, cable_index=1)
                    elif data_type == "unit":
                        parse_unit_data(data, result)
                    else:
                        # 兜底方案：尝试全量解析
                        logger.warning("无法识别数据类型，尝试全量兜底解析")
                        parse_wire_data(data, text_fields, result)
                        parse_ground_data(data, text_fields, result)
                        parse_cable_data(data, text_fields, result, cable_index=1)
                        parse_unit_data(data, result)

                    # 清洗结果
                    for key in result:
                        if result[key] in ["", None, "None"]:
                            result[key] = "未识别"
                        elif isinstance(result[key], list):
                            result[key] = ",".join(map(str, result[key])) if result[key] else "未识别"

                    return {
                        "result": result,
                        "data_type": data_type
                    }
                else:
                    logger.info(f"OCR业务失败：业务码={code}，data={body!r}")
                    return None
            else:
                logger.error("OCR返回数据不是字典类型")
                return None
        else:
            logger.error(f"OCR请求失败，HTTP状态码：{status}，body={resp.text[:200]}")
            return None

    except requests.exceptions.RequestException as e:
        logger.error(f"OCR请求异常：{e}")
        return None
    except Exception as e:
        logger.error(f"OCR解析未预料的异常：{e}", exc_info=True)
        return None


def post_ocr_batch(files: List[Dict[str, str]], param: list) -> Optional[Dict[str, Any]]:
    """
    批量处理多个文件的OCR解析：按文件顺序对应光缆1、光缆2
    :param files: 文件列表（按顺序：第一个文件→光缆1，第二个文件→光缆2）
    :param param: 需要解析的字段列表
    :return: 最终合并后的解析结果
    """
    # 初始化最终结果
    final_result = {}
    for field in param:
        final_result[field] = "未识别"

    # 逐个处理文件，按顺序分配光缆序号
    for idx, file in enumerate(files):
        ocr_result = post_ocr_single(file, param)
        if not ocr_result:
            logger.warning(f"文件{file['path']}解析失败，跳过")
            continue

        # 合并非光缆字段的结果（取第一个有效值）
        for key, value in ocr_result["result"].items():
            if "光缆" not in key and value != "未识别" and final_result[key] == "未识别":
                final_result[key] = value

        # 处理光缆字段：按文件顺序分配序号（第一个文件→1，第二个→2，最多支持2个）
        if ocr_result["data_type"] == "cable":
            cable_index = idx + 1
            if cable_index > 2:  # 只支持2个光缆
                logger.warning(f"文件{file['path']}是第{cable_index}个光缆文件，超过最大支持数量（2个），跳过")
                continue

            # 将当前文件的光缆结果合并到最终结果
            for key, value in ocr_result["result"].items():
                if f"光缆{cable_index}" in key and value != "未识别":
                    final_result[key] = value

    logger.info(f"批量解析完成，最终结果：{final_result}")
    return final_result


# 兼容原有单个文件解析接口
def post_ocr(file, param: list) -> Optional[Dict[str, Any]]:
    """
    原有接口兼容函数：单个文件解析（默认解析为光缆1）
    :param file: 单个文件信息
    :param param: 解析字段列表
    :return: 解析结果
    """
    ocr_result = post_ocr_single(file, param, cable_index=1)
    return ocr_result["result"] if ocr_result else None


# 图片格式映射表
IMAGE_EXTENSIONS = {
    '.jpg': '.jpg',
    '.jpeg': '.jpg',
    '.png': '.png',
    '.gif': '.gif',
    '.bmp': '.bmp'
}


def extract_images(doc_path: str, output_dir: str = None):
    """
        从docx文件中提取图片
        :param doc_path: docx文件路径
        :param output_dir: 图片输出目录
        :return: 图片信息列表
    """
    # 确保保存目录存在
    os.makedirs(output_dir, exist_ok=True)

    doc = Document(doc_path)
    images_info = []

    for rel_id, rel in doc.part.rels.items():
        # 检查是否为图片关系且目标存在
        if "image" not in rel.target_ref or rel._target is None:
            continue

        try:
            img_data = rel._target._blob

            # 根据文件扩展名确定图片格式
            content_type = rel.target_ref.lower()
            ext = next((ext for suffix, ext in IMAGE_EXTENSIONS.items()
                        if content_type.endswith(suffix)), '.jpg')

            # 生成唯一文件名
            img_name = f"{uuid.uuid4()}{ext}"
            img_save_path = os.path.join(output_dir, img_name)

            # 使用集合或字典进行高效重复检查
            existing_paths = {img["path"] for img in images_info}
            if img_save_path in existing_paths:
                continue

            # 保存图片
            with open(img_save_path, 'wb') as f:
                f.write(img_data)

            # 记录图片信息
            img_info = {
                "path": img_save_path,
                "index": len(images_info),
                "type": "part_image",
                "rel_id": rel_id
            }

            images_info.append(img_info)
        except Exception as e:
            # 记录错误但继续处理其他图片
            logger.error(f"从parts提取图片时出错: {e}")
            continue

    return images_info