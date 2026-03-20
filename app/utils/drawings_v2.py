import json
import logging
from typing import Optional, Any, Mapping, Union, Sequence
import math
import requests
from app.utils.baseUtil import gfloat_v2
from configs import app_config

from app.utils.minio_api import MinioClient

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)
# 这里改成绝对路径
#draw_prefix = app_config.DRAW_IMAGE_SERVICE #服务地址
draw_minio_server = app_config.DRAW_MINIO_SERVICE
draw_prefix = app_config.DRAW_IMAGE_ADDR # 本地地址
# ===================== 通用工具 =====================

_ALLOWED_IMG_EXT = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg')

def _s(v: Optional[Any]) -> str:
    """None -> ''，其余转字符串；用于字符串字段。"""
    return "" if v is None else str(v)

def _pick_ctx(ctx: Mapping[str, Any], keys: "str | Sequence[str]") -> Optional[Any]:
    """从 ctx 中按顺序取第一个存在的键值。"""
    if isinstance(keys, (list, tuple)):
        for k in keys:
            if k in ctx:
                return ctx.get(k)
        return None
    return ctx.get(keys)

def _num_str(v: Any, default: str = "") -> str:
    """
    数值规范化为字符串：
    - None/空串 -> default
    - int/float -> 转成 float 再字符串化（与接口习惯一致）
    - str       -> strip 后走 gfloat_v2，无法解析则给 default
    - 其他对象   -> 转成 str 再按上面逻辑处理
    """
    if v is None:
        return default

    if isinstance(v, (int, float)):
        return str(int(float(v)))

    if isinstance(v, str):
        s = v.strip()
        if not s:
            return default
        nv = gfloat_v2(s, default_value=None)
        return str(nv) if nv is not None else default

    # 其他类型：转成字符串再处理
    s = str(v).strip()
    if not s:
        return default
    nv = gfloat_v2(s, default_value=None)
    return str(nv) if nv is not None else default

def _coerce_value(raw, vtype: str):
    """按类型转换：num -> gfloat_v2，其余 -> 原样转字符串"""
    if vtype == "num":
        return _s(gfloat_v2(raw))
    return _s(raw)

def _build_payload(ctx: dict, field_specs: list[dict]) -> dict:
    """
    field_specs: [{"payload": "angle_road", "keys": ["跨越交叉角","angle_road"], "type": "num"}, ...]
    """
    payload = {}
    for spec in field_specs:
        payload_key = spec["payload"]
        keys = spec.get("keys", payload_key)
        vtype = spec.get("type", "str")
        raw = _pick_ctx(ctx, keys)

        value = _coerce_value(raw, vtype)

        # 特殊处理：对标记为需要向上取整的字段进行处理
        if spec.get("ceil") and value and value.strip():
            try:
                # 尝试转换为浮点数并向上取整
                num_value = float(value)
                value = str(math.ceil(num_value))
            except (ValueError, TypeError):
                # 如果转换失败，保持原值
                pass
        payload[payload_key] = value
    return payload

def _post_draw(url: str, tag: str, payload_obj: dict):
    """
    通用 POST 逻辑：返回 <img .../> 或 None；HTTP 非 200 时返回 body(None/文本片段)（保持你原逻辑）
    """
    if app_config.DRAW_DEFAULT_ENABLED:
        logger.info(f"当前环境未开启绘图 app_config.DRAW_DEFAULT_ENABLED:{app_config.DRAW_DEFAULT_ENABLED}")
        return None

    headers = {"Content-Type": "application/json"}
    pretty = json.dumps(payload_obj, ensure_ascii=False, indent=4)
    logger.info(f"{tag}logger请求体：{pretty}")
    try:
        resp = requests.post(url, headers=headers, json=payload_obj, timeout=60)
        status = resp.status_code
        body = None

        if status == 200:
            try:
                body = resp.json()
            except ValueError:
                body = None

            if isinstance(body, dict):
                code = str(body.get("code", "")).strip()
                fname = str(body.get("data", "")).strip()
                if code == "200" and fname:
                    # image_url = f'<img src="{draw_minio_server}{fname}" />'
                    # logger.info(f"{tag}图片地址：{image_url}")
                    try:
                        minio_object = MinioClient(endpoint=app_config.MINIO_ENDPOINT, access_key=app_config.MINIO_ACCESS_KEY,
		                           secret_key=app_config.MINIO_SECRET_KEY, secure=False)
                        minio_object.upload_file(app_config.MINIO_BUCKET_NAME, draw_prefix+fname, fname)
                        print(draw_prefix+fname, fname)
                        minio_url = minio_object.get_modle_url(app_config.MINIO_BUCKET_NAME, fname)
                        logger.info(f"{tag}图片地址：{minio_url}")
                        image_url = f'<img src="{draw_minio_server}{fname}" />'
                        return image_url
                    except Exception as e:
                        print(e)


                logger.info(f"{tag}绘图失败：业务码={code}，data={body!r}")
                return None
            else:
                # 兜底：有些实现可能直接返回文件名字符串
                text = (resp.text or "").strip().strip('"')
                if text.lower().endswith(_ALLOWED_IMG_EXT):
                    # image_url = f'<img src="{draw_prefix}{text}" />'
                    try:
                        minio_object = MinioClient(endpoint=app_config.MINIO_ENDPOINT, access_key=app_config.MINIO_ACCESS_KEY,
                                       secret_key=app_config.MINIO_SECRET_KEY, secure=False)
                        minio_object.upload_file(app_config.MINIO_BUCKET_NAME, draw_prefix+text, text)
                        minio_url = minio_object.get_modle_url(app_config.MINIO_BUCKET_NAME, text)
                        logger.info(f"{tag}图片地址：{minio_url}")
                        image_url = f'<img src="{minio_url}" />'
                        return image_url
                    except Exception as e:
                        print(e)
                logger.error(f"{tag}返回非JSON或无效内容：{status}，body={resp.text[:200]}")
                return None
        else:
            logger.error(f"{tag}请求失败，HTTP状态码：{status}，body={resp.text[:200]}")
            return body

    except requests.exceptions.RequestException as e:
        logger.error(f"{tag}请求异常：{e}")
        return None
    except Exception as e:
        logger.error(f"{tag}未预料的异常：{e}")
        return None

# draw2 平面示意图
_DRAW2_FIELDS = [
    {"payload": "angle_road", "keys": ["跨越交叉角", "angle_road"], "type": "str"},
    {"payload": "distance1",  "keys": ["被跨越线路距跨越线路起始桩塔位中心点距离", "distance1"], "type": "str"},
    {"payload": "distance2",  "keys": ["被跨越线路距跨越线路终止桩塔位中心点距离", "distance2"], "type": "str"},
    {"payload": "title1",     "keys": ["跨越线路起始桩号", "title1"], "type": "str"},
    {"payload": "title2",     "keys": ["跨越线路终止桩号", "title2"], "type": "str"},
    {"payload": "roadName",   "keys": ["被跨越线路名称", "roadName"], "type": "str"},
]

# draw4 跨越装置布置示例图（俯视图）
_DRAW4_FIELDS = [
    {"payload": "name",       "keys": ["被跨越线路名称", "name"], "type": "str"},
    {"payload": "dimao",      "keys": ["地锚规格", "dimao"], "type": "str"},
    {"payload": "width",      "keys": ["被跨越线路导线线宽", "width"], "type": "str"},
    {"payload": "width1",     "keys": ["每相封网长度", "width1"], "type": "str"},
    {"payload": "chenglisuo", "keys": ["承载索规格", "chenglisuo"], "type": "str"},
    {"payload": "width2",     "keys": ["封网绳长度", "width2"], "type": "str"},
    {"payload": "angle",      "keys": ["跨越交叉角", "angle"], "type": "str"},
    {"payload": "name1",      "keys": ["跨越线路起始桩号", "name1"], "type": "str"},
    {"payload": "name2",      "keys": ["跨越线路终止桩号", "name2"], "type": "str"},
    {"payload": "length",     "keys": ["临时横梁钢抱杆总长度", "length"], "type": "str"}
]

# draw5 起始塔临时横梁悬挂示意图
_DRAW5_FIELDS = [
    {"payload": "name", "keys": ["杆塔图纸号", "name"], "type": "str"},
    {"payload": "beamLength", "keys": ["临时横梁钢抱杆总长度", "beamLength"], "type": "str"},
    {"payload": "beamSpecifications", "keys": ["临时横梁钢抱杆直径", "beamSpecifications"], "type": "str"},
    {"payload": "pulley", "keys": ["眼镜滑车规格", "pulley"], "type": "str"},
    {"payload": "wirerope", "keys": ["悬吊钢丝绳规格", "wirerope"], "type": "str"},
    {"payload": "HeightOfBeam", "keys": ["跨越线路起始桩号临时横梁与横担距离", "HeightOfBeam"], "type": "str"}
]

# draw7 封网示例图
_DRAW7_FIELDS = [
    {"payload": "length", "keys": ["每相封网长度", "length"], "type": "str", "ceil": True},
    {"payload": "text1", "keys": ["封网绳直径", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["封网绳长度", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["绝缘杆直径", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["绝缘杆长度", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["限位绳规格", "text5"], "type": "str"},
    {"payload": "length2", "keys": ["相邻绝缘杆的间距", "length2"], "type": "str"},
]

# draw8 敷设示意图
_DRAW8_FIELDS = [
    {"payload": "dyneema", "keys": ["承载索规格", "dyneema"], "type": "str"},
    {"payload": "stayCord", "keys": ["封网拉绳规格", "stayCord"], "type": "str"},
    {"payload": "width", "keys": ["相邻绝缘杆的间距", "width"], "type": "str"}
]

# draw9_1 承载索锚固示意图
_DRAW9_1_FIELDS = [
    {"payload": "text1", "keys": ["承载索规格", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["地锚埋深", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["手扳葫芦规格", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["8字环", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["地锚套规格", "text5"], "type": "str"},
    {"payload": "text6", "keys": ["地锚规格", "text6"], "type": "str"}
]

# draw9_2 承载索锚固示意图
_DRAW9_2_FIELDS = [
    {"payload": "text1", "keys": ["承载索规格", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["地锚埋深", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["非绝缘段钢丝绳规格", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["卸扣规格", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["地锚套规格", "text5"], "type": "str"},
    {"payload": "text6", "keys": ["地锚规格", "text6"], "type": "str"}
]

# draw10 draw11 起始临时横梁吊装示意图/终止临时横梁吊装示意图
_DRAW10_FIELDS = [
    {"payload": "towerName", "keys": ["跨越线路起始桩号", "towerName"], "type": "str"},
    {"payload": "beamLength", "keys": ["临时横梁钢抱杆总长度", "beamLength"], "type": "str"},
    {"payload": "beamDiameter", "keys": ["临时横梁钢抱杆直径", "beamDiameter"], "type": "str"},
    {"payload": "pulley", "keys": ["吊装钢丝绳规格", "pulley"], "type": "str"},
    {"payload": "wirerope", "keys": ["吊装滑车规格", "wirerope"], "type": "str"},
    {"payload": "jiaomo", "keys": ["绞磨规格", "jiaomo"], "type": "str"},
    {"payload": "steelwire", "keys": ["钢丝绳套规格", "steelwire"], "type": "str"}
]

_DRAW11_FIELDS = [
    {"payload": "towerName", "keys": ["跨越线路终止桩号", "towerName"], "type": "str"},
    {"payload": "beamLength", "keys": ["临时横梁钢抱杆总长度", "beamLength"], "type": "str"},
    {"payload": "beamDiameter", "keys": ["临时横梁钢抱杆直径", "beamDiameter"], "type": "str"},
    {"payload": "pulley", "keys": ["吊装钢丝绳规格", "pulley"], "type": "str"},
    {"payload": "wirerope", "keys": ["吊装滑车规格", "wirerope"], "type": "str"},
    {"payload": "jiaomo", "keys": ["绞磨规格", "jiaomo"], "type": "str"},
    {"payload": "steelwire", "keys": ["钢丝绳套规格", "steelwire"], "type": "str"}
]
# ===================== 主方法 =====================
# 单线图
def v2_etl_draw1(ctx: dict):
    # 获取电压等级和杆塔图纸号
    voltage_with_kv,type_with_png = type_full(ctx)
    payload_obj = {
        "voltage": voltage_with_kv,
        "type": type_with_png
    }
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw1"
    return _post_draw(url, "v2_etl_draw1", payload_obj)

# 平面示意图
def v2_etl_draw2(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW2_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw2"
    return _post_draw(url, "v2_etl_draw2", payload_obj)

def _normalize_draw3_item(item: dict, defaults: dict | None = None) -> dict:
    """
    规范化单个 item（适用于 start/crossed/end 的元素）：
    保留 code，数值字段走 gfloat_v2，缺省 distance/distance1 默认 "0"。
    """
    defaults = defaults or {}
    return {
        "code": _s(item.get("code", defaults.get("code", ""))),
        "height": _num_str(item.get("height", defaults.get("height"))),
        "hugao": _num_str(item.get("hugao", defaults.get("hugao", ""))),
        "altitude": _num_str(item.get("altitude", defaults.get("altitude"))),
        "distance": _num_str(item.get("distance", defaults.get("distance", ""))),
        "distance1": _num_str(item.get("distance1", defaults.get("distance1", ""))),
    }

def _build_payload_draw3(ctx: dict) -> dict:
    """
    将 ctx 构造成 draw3 需要的 payload 结构：
    {
      "start": [ {code,height,hugao,altitude,distance,distance1} ],
      "crossed": [ {...}, ... ],
      "end": [ {code,height,hugao,altitude,distance,distance1} ]
    }
    - 若 ctx 已含 start/crossed/end，则做规范化；
    - 否则从“中文平铺键”构建。
    """
    payload = {"start": [], "crossed": [], "end": []}

    has_struct = all(k in ctx for k in ("start", "crossed", "end"))

    if has_struct:
        # 1) 规范化已有结构
        # start
        s = ctx.get("start") or []
        if isinstance(s, dict):
            s = [s]
        payload["start"] = [_normalize_draw3_item(it) for it in s]

        # crossed（可多条）
        c = ctx.get("crossed") or []
        if isinstance(c, dict):
            c = [c]
        payload["crossed"] = [
            _normalize_draw3_item(it)
            for it in c
        ]

        # end
        e = ctx.get("end") or []
        if isinstance(e, dict):
            e = [e]
        payload["end"] = [_normalize_draw3_item(it) for it in e]  # 只取一条

        return payload

    # 2) 从“中文平铺键”构建
    start_item = {
        "code": _s(_pick_ctx(ctx, ["跨越线路起始桩号"])),
        "height": _num_str(_pick_ctx(ctx, ["跨越线路起始桩全高"])),
        "hugao": _num_str(_pick_ctx(ctx, ["跨越线路起始桩呼高"])),
        "altitude": _num_str(_pick_ctx(ctx, ["起始桩海拔高度"])),
        "distance":"0",
        "distance1":"0"
    }
    payload["start"] = [_normalize_draw3_item(start_item)]

    crossed_item = {
        "code": _s(_pick_ctx(ctx, ["被跨越线路名称"])),
        "height": _num_str(_pick_ctx(ctx, ["被跨越杆塔高度"])),
        "hugao": "300kV", # 接口文档固定
        "altitude": _num_str(_pick_ctx(ctx, ["被跨越线路海拔高度"])),
        "distance": _num_str(_pick_ctx(ctx, ["被跨越线路距跨越线路起始桩塔位中心点距离"])),
        "distance1": _num_str(_pick_ctx(ctx, ["跨越线路与被跨越线路交叉点垂直距离"]))
    }
    payload["crossed"] = [_normalize_draw3_item(crossed_item)]

    end_item = {
        "code": _s(_pick_ctx(ctx, ["跨越线路终止桩号"])),
        "height": _num_str(_pick_ctx(ctx, ["跨越线路终止桩全高"])),
        "hugao": _num_str(_pick_ctx(ctx, ["跨越线路终止桩呼高"])),
        "altitude": _num_str(_pick_ctx(ctx, ["终止桩海拔高度"])),
        "distance": _num_str(_pick_ctx(ctx, ["跨越档档距"])),
        "distance1": "0",
    }
    payload["end"] = [_normalize_draw3_item(end_item)]
    return payload

# 跨越装置布置正视图
def v2_etl_draw3(ctx: dict):
    """
    构造 draw3 的嵌套结构并请求 /v2/etl/draw3。
    返回：<img src="{draw_prefix}/xxx.png" /> 或 None
    """
    if app_config.DRAW_DEFAULT_ENABLED:
        logger.info(f"当前环境未开启绘图 app_config.DRAW_DEFAULT_ENABLED:{app_config.DRAW_DEFAULT_ENABLED}")
        return None
    payload_obj = _build_payload_draw3(ctx)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw3"
    return _post_draw(url, "v2_etl_draw3", payload_obj)


# 跨越装置布置示意图(俯视图)
def v2_etl_draw4(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW4_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw4"
    return _post_draw(url, "v2_etl_draw4", payload_obj)


# 起始塔临时横梁悬挂示意图
def v2_etl_draw5(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW5_FIELDS)
    _, type_with_png = type_full(ctx)
    # 更新杆塔图纸号
    payload_obj.update({"name": type_with_png})
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw5"
    return _post_draw(url, "v2_etl_draw5", payload_obj)

# 终止杆塔临时横梁悬挂示意图
def v2_etl_draw6(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW5_FIELDS)
    _, type_with_png = type_full(ctx)
    # 更新杆塔图纸号
    payload_obj.update({"name": type_with_png})
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw6"
    return _post_draw(url, "v2_etl_draw6", payload_obj)

# 封网示意图
def v2_etl_draw7(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW7_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw7"
    return _post_draw(url, "v2_etl_draw7", payload_obj)

# 敷设示意图
def v2_etl_draw8(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW8_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw8"
    return _post_draw(url, "v2_etl_draw8", payload_obj)

# 承载索锚固示意图1
def v2_etl_draw9_1(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW9_1_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw9/1"
    return _post_draw(url, "v2_etl_draw9/1", payload_obj)

# 承载索锚固示意图2
def v2_etl_draw9_2(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW9_2_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw9/2"
    return _post_draw(url, "v2_etl_draw9/2", payload_obj)


# 起始临时横梁吊装示意图
def v2_etl_draw10(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW10_FIELDS)
    _, type_with_png = type_full(ctx)
    # 更新杆塔图纸号
    payload_obj.update({"towerName":type_with_png})
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw10"
    return _post_draw(url, "v2_etl_draw10", payload_obj)

# 终止临时横梁吊装示意图
def v2_etl_draw11(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW11_FIELDS)
    _, type_with_png = type_full(ctx)
    # 更新杆塔图纸号
    payload_obj.update({"towerName":type_with_png})
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw11"
    return _post_draw(url, "v2_etl_draw11", payload_obj)


# 流程图
def v2_etl_draw12(ctx: dict):
    payload_obj = {
        "text1": ctx.get("建设管理单位名称",""),
        "text2": ctx.get("监理单位名称",""),
        "text3": ctx.get("施工单位名称",""),
        "text4": ctx.get("施工项目经理姓名",""),
        "text5": ctx.get("施工项目总工姓名",""),
        "text6": ctx.get("施工项目技术员姓名",""),
        "text7": ctx.get("施工项目造价员姓名",""),
        "text8": ctx.get("施工项目材料员姓名",""),
        "text9": ctx.get("施工项目安全员姓名",""),
        "text10": ctx.get("施工项目质检员姓名",""),
        "text11": ctx.get("施工项目协调员姓名",""),
        "text12": ctx.get("班组负责人姓名",""),
        "text13": ctx.get("班组安全员姓名",""),
        "text14": ctx.get("班组技术员姓名","")
    }
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw12"
    return _post_draw(url, "v2_etl_draw12", payload_obj)


def type_full(ctx):
    type_str = ctx.get("杆塔图纸型号")
    full_type = type_str if isinstance(type_str, str) else ""
    voltage = ""
    if full_type:
        voltage = full_type.strip().split("-", 1)[0].strip()
    voltage_with_kv = voltage + "kV" if voltage else ""
    type_with_png = full_type + ".png" if full_type else ""
    return voltage_with_kv,type_with_png


# ===================== 跨高速参数及方法 =====================

# draw2 跨越装置布置示例图（正视图）
_HW_DRAW2_FIELDS = [
    {"payload": "road_width",       "keys": ["高速公路路面宽度", "road_width"], "type": "str"},
    {"payload": "crossing_width",      "keys": ["钢管跨越架宽度", "crossing_width"], "type": "str"},
    {"payload": "crossing_height",      "keys": ["钢管跨越架高度", "crossing_height"], "type": "str"},
    {"payload": "crossing_interval",      "keys": ["跨越架与高速路边距离", "crossing_interval"], "type": "str"},
    {"payload": "line_angle",      "keys": ["拉线最大角度", "line_angle"], "type": "str"},
    {"payload": "name",      "keys": ["被跨高速名称", "name"], "type": "str"},
    {"payload": "dimao",      "keys": ["拉线地锚规格", "dimao"], "type": "str"},
    {"payload": "line",      "keys": ["跨越架拉线规格", "line"], "type": "str"}
]

# draw3 跨越装置布置示例图（俯视图）
_HW_DRAW3_FIELDS = [
    {"payload": "angle_road", "keys": ["跨越交叉角", "angle_road"], "type": "str"},
    {"payload": "distance1", "keys": ["跨越档起始桩号距离高速边缘距离", "distance1"], "type": "str"},
    {"payload": "distance2", "keys": ["跨越档终止桩号距离高速边缘距离", "distance2"], "type": "str"},
    {"payload": "title1", "keys": ["跨越起始桩号", "title1"], "type": "str"},
    {"payload": "title2", "keys": ["跨越终止桩号", "title2"], "type": "str"},
    {"payload": "roadName", "keys": ["被跨高速名称", "roadName"], "type": "str"},
    {"payload": "length", "keys": ["钢管跨越架长度", "length"], "type": "str"},
    {"payload": "width", "keys": ["钢管跨越架宽度", "width"], "type": "str"},
    {"payload": "distance", "keys": ["跨越架与高速路边距离", "distance"], "type": "str"},
    {"payload": "road_width", "keys": ["高速公路路面宽度", "road_width"], "type": "str"}
]

# draw4 跨越架搭设示意图
_HW_DRAW4_FIELDS = [
    {"payload": "angle_line", "keys": ["拉线最大角度", "angle_line"], "type": "str"},
    {"payload": "dimao", "keys": ["拉线地锚规格", "dimao"], "type": "str"},
    {"payload": "line", "keys": ["跨越架拉线规格", "line"], "type": "str"},
    {"payload": "length", "keys": ["钢管跨越架长度", "length"], "type": "str"},
    {"payload": "width", "keys": ["钢管跨越架宽度", "width"], "type": "str"},
    {"payload": "height", "keys": ["钢管跨越架高度", "height"], "type": "str"},
    {"payload": "distance", "keys": ["跨越架与高速路边距离", "distance"], "type": "str"},
    {"payload": "road_width", "keys": ["高速公路路面宽度", "road_width"], "type": "str"},
    {"payload": "road_name", "keys": ["被跨高速名称", "road_name"], "type": "str"}
]

# draw5 封网示意图
_HW_DRAW5_FIELDS = [
    {"payload": "length", "keys": ["每相封网长度", "length"], "type": "str", "ceil": True},
    {"payload": "text1", "keys": ["封网绳直径", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["封网绳长度", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["绝缘杆直径", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["绝缘杆长度", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["限位绳规格", "text5"], "type": "str"},
    {"payload": "length2", "keys": ["相邻绝缘杆的间距", "length2"], "type": "str"},
]

# draw6 敷设示意图
_HW_DRAW6_FIELDS = [
    {"payload": "dyneema", "keys": ["承载索规格", "dyneema"], "type": "str"},
    {"payload": "stayCord", "keys": ["牵网绳规格", "stayCord"], "type": "str"},
    {"payload": "width", "keys": ["相邻绝缘杆的间距", "width"], "type": "str"}
]

# draw7_1 承载索锚固示意图
_HW_DRAW7_1_FIELDS = [
    {"payload": "text1", "keys": ["承载索规格", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["地锚埋深", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["承载索调节用手扳葫芦规格", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["8字环", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["地锚套规格", "text5"], "type": "str"},
    {"payload": "text6", "keys": ["承载索地锚规格", "text6"], "type": "str"}
]

# draw7_2 承载索锚固示意图
_HW_DRAW7_2_FIELDS = [
    {"payload": "text1", "keys": ["承载索规格", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["地锚埋深", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["非绝缘段钢丝绳规格", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["卸扣规格", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["地锚套规格", "text5"], "type": "str"},
    {"payload": "text6", "keys": ["承载索地锚规格", "text6"], "type": "str"}
]

# draw10 高速公路施工区域绕行图
_HW_DRAW10_FIELDS = [
    {"payload": "road1", "keys": ["施工绕行出口名称1", "road1"], "type": "str"},
    {"payload": "road2", "keys": ["施工绕行出口名称2", "road2"], "type": "str"}
]

def _build_hw_draw1_payload(ctx, type_key):
    payload_obj = {}
    payload_obj["type"] = _pick_ctx(ctx, [type_key]) + ".png"
    voltage_value = _pick_ctx(ctx, ["施工线路电压等级"])
    if voltage_value:
        voltage_value = voltage_value.strip()
        # 如果已经包含KV，则不再重复添加
        if voltage_value.upper().endswith("kV"):
            payload_obj["voltage"] = voltage_value.replace("±", "")
        else:
            payload_obj["voltage"] = voltage_value.replace("±", "") + "kV"
    else:
        payload_obj["voltage"] = voltage_value

    # 800kV特殊处理：图片型号需要带800-前缀
    if "800" in voltage_value:
        type_prefix = voltage_value.replace("±", "").replace("kV", "")
        payload_obj["type"] = type_prefix + "-" + _pick_ctx(ctx, [type_key]) + ".png"
    return payload_obj

# 跨越档起始桩号跨越塔单线图
def v2_hw_draw1_1(ctx: dict):
    payload_obj = _build_hw_draw1_payload(ctx, "起始杆塔图纸型号")
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw1"
    return _post_draw(url, "v2_hw_draw1", payload_obj)

# 跨越档起始桩号/终止桩号跨越塔单线图
def v2_hw_draw1_2(ctx: dict):
    payload_obj = _build_hw_draw1_payload(ctx, "终止杆塔图纸型号")
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw1"
    return _post_draw(url, "v2_hw_draw1", payload_obj)

# 跨越装置布置示例图（正视图）
def v2_hw_draw2(ctx: dict):
    payload_obj = _build_payload(ctx, _HW_DRAW2_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw2"
    return _post_draw(url, "v2_hw_draw2", payload_obj)

# 跨越装置布置示例图（俯视图）
def v2_hw_draw3(ctx: dict):
    payload_obj = _build_payload(ctx, _HW_DRAW3_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw3"
    return _post_draw(url, "v2_hw_draw3", payload_obj)

# 跨越架搭设示意图
def v2_hw_draw4(ctx: dict):
    payload_obj = _build_payload(ctx, _HW_DRAW4_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw4"
    return _post_draw(url, "v2_hw_draw4", payload_obj)

# 封网示意图
def v2_hw_draw5(ctx: dict):
    payload_obj = _build_payload(ctx, _HW_DRAW5_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw5"
    return _post_draw(url, "v2_hw_draw5", payload_obj)

# 封网敷设示意图
def v2_hw_draw6(ctx: dict):
    payload_obj = _build_payload(ctx, _HW_DRAW6_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw6"
    return _post_draw(url, "v2_hw_draw6", payload_obj)

# 承载索锚固示意图1
def v2_hw_draw7_1(ctx: dict):
    payload_obj = _build_payload(ctx, _HW_DRAW7_1_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw7/1"
    return _post_draw(url, "v2_hw_draw7/1", payload_obj)

# 承载索锚固示意图2
def v2_hw_draw7_2(ctx: dict):
    payload_obj = _build_payload(ctx, _HW_DRAW7_2_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw7/2"
    return _post_draw(url, "v2_hw_draw7/2", payload_obj)

# 施工组织机构图
def v2_hw_draw8(ctx: dict):
    payload_obj = {
        "text1": ctx.get("建设管理单位名称",""),
        "text2": ctx.get("监理单位名称",""),
        "text3": ctx.get("施工单位名称",""),
        "text4": ctx.get("施工项目经理姓名",""),
        "text5": ctx.get("施工项目总工姓名",""),
        "text6": ctx.get("施工项目技术员姓名",""),
        "text7": ctx.get("施工项目造价员姓名",""),
        "text8": ctx.get("施工项目材料员姓名",""),
        "text9": ctx.get("施工项目安全员姓名",""),
        "text10": ctx.get("施工项目质检员姓名",""),
        "text11": ctx.get("施工项目协调员姓名",""),
        "text12": ctx.get("班组负责人姓名",""),
        "text13": ctx.get("班组安全员姓名",""),
        "text14": ctx.get("班组技术员姓名","")
    }
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw8"
    return _post_draw(url, "v2_hw_draw8", payload_obj)


def v2_hw_draw10(ctx: dict):
    payload_obj = _build_payload(ctx, _HW_DRAW10_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/hw/draw10"
    return _post_draw(url, "v2_hw_draw10", payload_obj)

# ===================== 跨铁路参数及方法 =====================
# draw2 跨越点平面示意图
_RW_DRAW2_FIELDS = [
    {"payload": "angle_road", "keys": ["跨越交叉角", "angle_road"], "type": "str"},
    {"payload": "distance1",  "keys": ["被跨越高速铁路距跨越线路起始桩塔位中心点距离", "distance1"], "type": "str"},
    {"payload": "distance2",  "keys": ["被跨越高速铁路距跨越线路终止桩塔位中心点距离", "distance2"], "type": "str"},
    {"payload": "title1",     "keys": ["跨越线路起始桩号", "title1"], "type": "str"},
    {"payload": "title2",     "keys": ["跨越线路终止桩号", "title2"], "type": "str"},
    {"payload": "roadName",   "keys": ["被跨越高速铁路名称", "roadName"], "type": "str"},
]

# draw4 跨越装置布置俯视图
_RW_DRAW4_FIELDS = [
    {"payload": "name", "keys": ["被跨越高速铁路名称", "name"], "type": "str"},
    {"payload": "dimao_start", "keys": ["跨越线路起始杆塔地锚", "dimao_start"], "type": "str"},
    {"payload": "dimao_end", "keys": ["跨越线路终止杆塔地锚", "dimao_end"], "type": "str"},
    {"payload": "width", "keys": ["被跨越高速铁路宽度", "width"], "type": "str"},
    {"payload": "width1", "keys": ["每相封网长度", "width1"], "type": "str"},
    {"payload": "chenglisuo", "keys": ["承载索规格", "chenglisuo"], "type": "str"},
    {"payload": "width2", "keys": ["封网绳长度", "width2"], "type": "str"},
    {"payload": "name1", "keys": ["跨越线路起始桩号", "name1"], "type": "str"},
    {"payload": "name2", "keys": ["跨越线路终止桩号", "name2"], "type": "str"},
    {"payload": "length", "keys": ["临时横梁钢抱杆长度", "length"], "type": "str"}
]

# draw5 起始塔临时横梁吊装示意图
_RW_DRAW5_FIELDS = [
    {"payload": "name", "keys": ["跨越线路起始桩号", "name"], "type": "str"},
    {"payload": "beamLength", "keys": ["临时横梁钢抱杆长度", "beamLength"], "type": "str"},
    {"payload": "beamSpecifications", "keys": ["临时横梁钢抱杆直径", "beamSpecifications"], "type": "str"},
    {"payload": "pulley", "keys": ["眼镜滑车规格", "pulley"], "type": "str"},
    {"payload": "wirerope", "keys": ["悬吊钢丝绳规格", "wirerope"], "type": "str"},
    {"payload": "HeightOfBeam", "keys": ["跨越线路起始桩号临时横梁与横担距离", "HeightOfBeam"], "type": "str"}
]

# draw6 终止塔临时横梁吊装示意图
_RW_DRAW6_FIELDS = [
    {"payload": "name", "keys": ["跨越线路终止桩号", "name"], "type": "str"},
    {"payload": "beamLength", "keys": ["临时横梁钢抱杆长度", "beamLength"], "type": "str"},
    {"payload": "beamSpecifications", "keys": ["临时横梁钢抱杆直径", "beamSpecifications"], "type": "str"},
    {"payload": "pulley", "keys": ["眼镜滑车规格", "pulley"], "type": "str"},
    {"payload": "wirerope", "keys": ["悬吊钢丝绳规格", "wirerope"], "type": "str"},
    {"payload": "HeightOfBeam", "keys": ["跨越线路起始桩号临时横梁与横担距离", "HeightOfBeam"], "type": "str"}
]

# draw7 防护网组合示意图
_RW_DRAW7_FIELDS = [
    {"payload": "length", "keys": ["每相封网长度", "length"], "type": "str", "ceil": True},
    {"payload": "text1", "keys": ["封网绳直径", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["封网绳长度", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["绝缘杆直径", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["绝缘杆长度", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["限位绳规格", "text5"], "type": "str"},
    {"payload": "length2", "keys": ["相邻绝缘杆的间距", "length2"], "type": "str"},
]

# draw8 封网敷设示意图
_RW_DRAW8_FIELDS = [
    {"payload": "dyneema", "keys": ["承载索规格", "dyneema"], "type": "str"},
    {"payload": "stayCord", "keys": ["封网拉绳规格", "stayCord"], "type": "str"},
    {"payload": "width", "keys": ["相邻绝缘杆的间距", "width"], "type": "str"}
]

# draw9_1 承载索锚固示意图1
_RW_DRAW9_1_FIELDS = [
    {"payload": "text1", "keys": ["承载索规格", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["地锚埋深", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["拉线调节用手扳葫芦规格", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["8字环", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["地锚套规格", "text5"], "type": "str"},
    {"payload": "text6", "keys": ["跨越线路起始杆塔地锚", "text6"], "type": "str"}
]

# draw9_2 承载索锚固示意图2
_RW_DRAW9_2_FIELDS = [
    {"payload": "text1", "keys": ["承载索规格", "text1"], "type": "str"},
    {"payload": "text2", "keys": ["地锚埋深", "text2"], "type": "str"},
    {"payload": "text3", "keys": ["非绝缘段钢丝绳规格", "text3"], "type": "str"},
    {"payload": "text4", "keys": ["卸扣规格", "text4"], "type": "str"},
    {"payload": "text5", "keys": ["地锚套规格", "text5"], "type": "str"},
    {"payload": "text6", "keys": ["跨越线路起始杆塔地锚", "text6"], "type": "str"}
]

# draw10 起始临时横梁吊装示意图
_RW_DRAW10_FIELDS = [
    {"payload": "towerName", "keys": ["起始杆塔图纸型号", "towerName"], "type": "str"},
    {"payload": "beamLength", "keys": ["临时横梁钢抱杆长度", "beamLength"], "type": "str"},
    {"payload": "beamDiameter", "keys": ["临时横梁钢抱杆直径", "beamDiameter"], "type": "str"},
    {"payload": "pulley", "keys": ["吊装钢丝绳规格", "pulley"], "type": "str"},
    {"payload": "wirerope", "keys": ["吊装滑车规格", "wirerope"], "type": "str"},
    {"payload": "jiaomo", "keys": ["绞磨规格", "jiaomo"], "type": "str"},
    {"payload": "steelwire", "keys": ["钢丝绳套规格", "steelwire"], "type": "str"}
]

# draw11 终止临时横梁吊装示意图
_RW_DRAW11_FIELDS = [
    {"payload": "towerName", "keys": ["终止杆塔图纸型号", "towerName"], "type": "str"},
    {"payload": "beamLength", "keys": ["临时横梁钢抱杆长度", "beamLength"], "type": "str"},
    {"payload": "beamDiameter", "keys": ["临时横梁钢抱杆直径", "beamDiameter"], "type": "str"},
    {"payload": "pulley", "keys": ["吊装钢丝绳规格", "pulley"], "type": "str"},
    {"payload": "wirerope", "keys": ["吊装滑车规格", "wirerope"], "type": "str"},
    {"payload": "jiaomo", "keys": ["绞磨规格", "jiaomo"], "type": "str"},
    {"payload": "steelwire", "keys": ["钢丝绳套规格", "steelwire"], "type": "str"}
]

# draw13 跨越架正面示意图
_RW_DRAW13_FIELDS = [
    {"payload": "length", "keys": ["跨越架长度", "length"], "type": "str"},
    {"payload": "height", "keys": ["跨越架高度", "height"], "type": "str"}
]

# draw14 跨越架侧视示意图
_RW_DRAW14_FIELDS = [
    {"payload": "width", "keys": ["跨越架宽度", "width"], "type": "str"},
    {"payload": "height", "keys": ["跨越架高度", "height"], "type": "str"},
    {"payload": "dimao", "keys": ["跨越线路终止杆塔地锚", "dimao"], "type": "str"}
]

# draw15 跨越架拉线设置示意图
_RW_DRAW15_FIELDS = [
    {"payload": "angle_dimao", "keys": ["地锚夹角", "angle_dimao"], "type": "str"},
    {"payload": "dimao", "keys": ["跨越线路终止杆塔地锚", "dimao"], "type": "str"}
]

# 跨越档起始桩号跨越塔单线图
def v2_rw_draw1_1(ctx: dict):
    payload_obj = _build_rw_draw1_payload(ctx, "起始杆塔图纸型号")
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw1"
    return _post_draw(url, "v2_rw_draw1_1", payload_obj)

# 跨越档起始桩号/终止桩号跨越塔单线图
def v2_rw_draw1_2(ctx: dict):
    payload_obj = _build_rw_draw1_payload(ctx, "终止杆塔图纸型号")
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw1"
    return _post_draw(url, "v2_rw_draw1_2", payload_obj)

# 跨越点平面示意图
def v2_rw_draw2(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW2_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw2"
    return _post_draw(url, "v2_rw_draw2", payload_obj)

# 跨越装置布置正视图
def v2_rw_draw3(ctx: dict):
    if app_config.DRAW_DEFAULT_ENABLED:
        logger.info(f"当前环境未开启绘图 app_config.DRAW_DEFAULT_ENABLED:{app_config.DRAW_DEFAULT_ENABLED}")
        return None
    payload_obj = _build_payload_rw_draw3(ctx)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw3"
    return _post_draw(url, "v2_rw_draw3", payload_obj)

# 跨越装置布置俯视图
def v2_rw_draw4(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW4_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw4"
    return _post_draw(url, "v2_rw_draw4", payload_obj)

def type_rw_full(ctx, type_key):
    type_str = ctx.get(type_key)
    voltage = ""
    full_type = type_str if isinstance(type_str, str) else ""
    voltage_value = _pick_ctx(ctx, ["施工线路电压等级"])
    type_prefix = (
        voltage_value
        .replace("±", "")  # 移除正负号
        .replace("kV", "")  # 移除电压单位
        .replace("-", "")  # 英文短横线
        .replace("——", "")  # 中文长破折号（全角）
        .replace("–", "")  # 英文半长破折号（En Dash）
        .replace("—", "")  # 英文长破折号（Em Dash）
        .replace("～", "")  # 中文波浪线（可能作为分隔符）
        .strip()  # 移除首尾空白（如空格、制表符）
    )
    type_with_png = f"{type_prefix}-{full_type}.png" if type_prefix else f"{full_type}.png"
    # type_prefix = voltage_value.replace("±", "").replace("kV", "").replace("-","")
    # type_with_png = type_prefix + "-" + _pick_ctx(ctx, [type_key]) + ".png"
    # if full_type:
    #     voltage = full_type.strip().split("-", 1)[0].strip()
    # voltage_with_kv = voltage + "kV" if voltage else ""
    # type_with_png = full_type + ".png" if full_type else ""
    return voltage,type_with_png

# 起始塔临时横梁布置示意图
def v2_rw_draw5(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW5_FIELDS)
    voltage, type_with_png = type_rw_full(ctx, "起始杆塔图纸型号")
    # 更新跨越线路起始桩号
    payload_obj.update({"name": type_with_png})
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw5"
    return _post_draw(url, "v2_rw_draw5", payload_obj)

# 终止塔临时横梁布置示意图
def v2_rw_draw6(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW6_FIELDS)
    _, type_with_png = type_rw_full(ctx, "终止杆塔图纸型号")
    # 更新跨越线路终止桩号
    payload_obj.update({"name": type_with_png})
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw6"
    return _post_draw(url, "v2_rw_draw6", payload_obj)

# 防护网组合示意图
def v2_rw_draw7(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW7_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw7"
    return _post_draw(url, "v2_rw_draw7", payload_obj)

# 封网敷设示意图
def v2_rw_draw8(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW8_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw8"
    return _post_draw(url, "v2_rw_draw8", payload_obj)

# 承载索锚固示意图1
def v2_rw_draw9_1(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW9_1_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw9/1"
    return _post_draw(url, "v2_rw_draw9_1", payload_obj)

# 承载索锚固示意图2
def v2_rw_draw9_2(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW9_2_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw9/2"
    return _post_draw(url, "v2_rw_draw9_2", payload_obj)


# 起始临时横梁吊装示意图
def v2_rw_draw10(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW10_FIELDS)
    _, type_with_png = type_rw_full(ctx, "起始杆塔图纸型号")
    # 更新跨越线路起始桩号
    payload_obj.update({"towerName": type_with_png})
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw10"
    return _post_draw(url, "v2_rw_draw10", payload_obj)

# 终止临时横梁吊装示意图
def v2_rw_draw11(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW11_FIELDS)
    _, type_with_png = type_rw_full(ctx, "终止杆塔图纸型号")
    # 更新跨越线路起始桩号
    payload_obj.update({"towerName": type_with_png})

    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw11"
    return _post_draw(url, "v2_rw_draw11", payload_obj)

# 跨越施工组织机构图
def v2_rw_draw12(ctx: dict):
    payload_obj = {
        "text1": ctx.get("建设管理单位名称", ""),
        "text2": ctx.get("监理单位名称", ""),
        "text3": ctx.get("施工单位名称", ""),
        "text4": ctx.get("施工项目经理姓名", ""),
        "text5": ctx.get("施工项目总工姓名", ""),
        "text6": ctx.get("施工项目技术员姓名", ""),
        "text7": ctx.get("施工项目造价员姓名", ""),
        "text8": ctx.get("施工项目材料员姓名", ""),
        "text9": ctx.get("施工项目安全员姓名", ""),
        "text10": ctx.get("施工项目质检员姓名", ""),
        "text11": ctx.get("施工项目协调员姓名", ""),
        "text12": ctx.get("班组负责人姓名", ""),
        "text13": ctx.get("班组安全员姓名", ""),
        "text14": ctx.get("班组技术员姓名", "")
    }
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw12"
    return _post_draw(url, "v2_rw_draw12", payload_obj)

# 跨越架正面示意图
def v2_rw_draw13(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW13_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw13"
    return _post_draw(url, "v2_rw_draw13", payload_obj)

# 跨越架侧视示意图
def v2_rw_draw14(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW14_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw14"
    return _post_draw(url, "v2_rw_draw14", payload_obj)

# 跨越架拉线设置示意图
def v2_rw_draw15(ctx: dict):
    payload_obj = _build_payload(ctx, _RW_DRAW15_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/rw/draw15"
    return _post_draw(url, "v2_rw_draw15", payload_obj)

def _build_rw_draw1_payload(ctx, type_key):
    payload_obj = {}
    payload_obj["type"] = _pick_ctx(ctx, [type_key]) + ".png"
    voltage_value = _pick_ctx(ctx, ["施工线路电压等级"])
    if voltage_value:
        voltage_value = voltage_value.strip()
        # 如果已经包含KV，则不再重复添加
        if voltage_value.upper().endswith("kV"):
            payload_obj["voltage"] = voltage_value.replace("±", "")
        else:
            payload_obj["voltage"] = voltage_value.replace("±", "") + "kV"
    else:
        payload_obj["voltage"] = voltage_value

    # 800kV特殊处理：图片型号需要带800-前缀
    if "800" in voltage_value:
        type_prefix = voltage_value.replace("±", "").replace("kV", "")
        payload_obj["type"] = type_prefix + "-" + _pick_ctx(ctx, [type_key]) + ".png"
    return payload_obj

def _normalize_rw_draw3_item(item: dict, defaults: dict | None = None) -> dict:
    """
    规范化单个 item（适用于 start/crossed/end 的元素）：
    保留 code，数值字段走 gfloat_v2，缺省 distance/distance1 默认 "0"。
    """
    defaults = defaults or {}
    return {
        "code": _s(item.get("code", defaults.get("code", ""))),
        "height": _num_str(item.get("height", defaults.get("height"))),
        "hugao": _num_str(item.get("hugao", defaults.get("hugao", ""))),
        "altitude": _num_str(item.get("altitude", defaults.get("altitude"))),
        "distance": _num_str(item.get("distance", defaults.get("distance", ""))),
        "distance1": _num_str(item.get("distance1", defaults.get("distance1", ""))),
    }

def _build_payload_rw_draw3(ctx: dict) -> dict:
    """
    将 ctx 构造成 rw_draw3 需要的 payload 结构：
    {
      "start": [ {code,height,hugao,altitude,distance,distance1} ],
      "crossed": [ {...}, ... ],
      "end": [ {code,height,hugao,altitude,distance,distance1} ],
      "CrossingFrame": [ {code,width,distance,distance1} ],
    }
    - 若 ctx 已含 start/crossed/end，则做规范化；
    - 否则从“中文平铺键”构建。
    """
    payload = {"start": [], "crossed": [], "end": [], "CrossingFrame": []}

    has_struct = all(k in ctx for k in ("start", "crossed", "end", "CrossingFrame"))

    if has_struct:
        # 1) 规范化已有结构
        # start
        s = ctx.get("start") or []
        if isinstance(s, dict):
            s = [s]
        payload["start"] = [_normalize_rw_draw3_item(it) for it in s]

        # crossed（可多条）
        c = ctx.get("crossed") or []
        if isinstance(c, dict):
            c = [c]
        payload["crossed"] = [
            _normalize_rw_draw3_item(it)
            for it in c
        ]

        # end
        e = ctx.get("end") or []
        if isinstance(e, dict):
            e = [e]
        payload["end"] = [_normalize_rw_draw3_item(it) for it in e]  # 只取一条

        cf = ctx.get("CrossingFrame") or []
        if isinstance(cf, dict):
            cf = [cf]
        payload["CrossingFrame"] = [it for it in cf]

        return payload

    # 2) 从“中文平铺键”构建
    start_item = {
        "code": _s(_pick_ctx(ctx, ["跨越线路起始桩号"])),
        "height": _num_str(_pick_ctx(ctx, ["跨越线路起始桩全高"])),
        "hugao": _num_str(_pick_ctx(ctx, ["跨越线路起始桩呼高"])),
        "altitude": _num_str(_pick_ctx(ctx, ["跨越地点海拔高度"])),
        "distance":"0",
        "distance1":"0"
    }
    payload["start"] = [_normalize_rw_draw3_item(start_item)]

    crossed_item = {
        "code": _s(_pick_ctx(ctx, ["被跨越高速铁路名称"])),
        "height": _num_str(_pick_ctx(ctx, ["被跨越电力线高度"])),
        "hugao": _s(_pick_ctx(ctx, ["施工线路电压等级"]) + "kV"),
        "altitude": _num_str(_pick_ctx(ctx, ["跨越地点海拔高度"])),
        "distance": _num_str(_pick_ctx(ctx, ["跨越档起始桩号距离高铁边缘距离"])),
        "distance1": _num_str(_pick_ctx(ctx, ["交叉点封网与被跨越线路垂直距离"]))
    }
    payload["crossed"] = [crossed_item]
    end_item = {
        "code": _s(_pick_ctx(ctx, ["跨越线路终止桩号"])),
        "height": _num_str(_pick_ctx(ctx, ["跨越线路终止桩全高"])),
        "hugao": _num_str(_pick_ctx(ctx, ["跨越线路终止桩呼高"])),
        "altitude": _num_str(_pick_ctx(ctx, ["跨越地点海拔高度"])),
        "distance": _num_str(_pick_ctx(ctx, ["跨越档档距"])),
        "distance1": "0",
    }
    payload["end"] = [_normalize_rw_draw3_item(end_item)]

    crossing_frame_item = {
        "height": _num_str(_pick_ctx(ctx, ["跨越架高度"])),
        "width": _num_str(_pick_ctx(ctx, ["跨越架宽度"])),
        "distance": _num_str(_pick_ctx(ctx, ["跨越档档距"])),
        "distance1": "0",
        "dimao_start": _num_str(_pick_ctx(ctx, ["跨越线路起始杆塔地锚"])),
        "dimao_end":_num_str(_pick_ctx(ctx, [" "])),
    }
    payload["CrossingFrame"] = [crossing_frame_item]

    return payload
