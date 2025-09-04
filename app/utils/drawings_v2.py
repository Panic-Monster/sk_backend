import json
import logging
from typing import Optional, Any, Mapping, Union, Sequence

import requests
from app.utils.baseUtil import gfloat_v2
from configs import app_config

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)
# 这里改成绝对路径
draw_prefix = app_config.DRAW_IMAGE_SERVICE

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
        payload[payload_key] = _coerce_value(raw, vtype)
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
                    image_url = f'<img src="{draw_prefix}{fname}" />'
                    logger.info(f"{tag}图片地址：{image_url}")
                    return image_url
                logger.info(f"{tag}绘图失败：业务码={code}，data={body!r}")
                return None
            else:
                # 兜底：有些实现可能直接返回文件名字符串
                text = (resp.text or "").strip().strip('"')
                if text.lower().endswith(_ALLOWED_IMG_EXT):
                    image_url = f'<img src="{draw_prefix}{text}" />'
                    return image_url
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
    {"payload": "angle_road", "keys": ["跨越交叉角", "angle_road"], "type": "num"},
    {"payload": "distance1",  "keys": ["被跨越线路距跨越线路起始桩塔位中心点距离", "distance1"], "type": "num"},
    {"payload": "distance2",  "keys": ["被跨越线路距跨越线路终止桩塔位中心点距离", "distance2"], "type": "num"},
    {"payload": "title1",     "keys": ["跨越线路起始桩号", "title1"], "type": "str"},
    {"payload": "title2",     "keys": ["跨越线路终止桩号", "title2"], "type": "str"},
    {"payload": "roadName",   "keys": ["被跨越线路名称", "roadName"], "type": "str"},
]

# draw4 跨越装置布置示例图（俯视图）
_DRAW4_FIELDS = [
    {"payload": "name",       "keys": ["被跨越线路名称", "name"], "type": "str"},
    {"payload": "dimao",      "keys": ["地锚规格", "dimao"], "type": "num"},
    {"payload": "width",      "keys": ["被跨越线路导线线宽", "width"], "type": "num"},
    {"payload": "width1",     "keys": ["每相封网长度", "width1"], "type": "num"},
    {"payload": "chenglisuo", "keys": ["承载索规格", "chenglisuo"], "type": "str"},
    {"payload": "width2",     "keys": ["封网绳长度", "width2"], "type": "num"},
    {"payload": "angle",      "keys": ["跨越交叉角", "angle"], "type": "num"},
    {"payload": "name1",      "keys": ["跨越线路起始桩号", "name1"], "type": "str"},
    {"payload": "name2",      "keys": ["跨越线路终止桩号", "name2"], "type": "str"},
    {"payload": "length",     "keys": ["临时横梁钢抱杆总长度", "length"], "type": "num"}
]

# draw5 起始塔临时横梁悬挂示意图
_DRAW5_FIELDS = [
    {"payload": "name", "keys": ["跨越线路起始桩号", "name"], "type": "str"},
    {"payload": "beamLength", "keys": ["临时横梁钢抱杆总长度", "beamLength"], "type": "num"},
    {"payload": "beamSpecifications", "keys": ["临时横梁钢抱杆直径", "beamSpecifications"], "type": "num"},
    {"payload": "pulley", "keys": ["眼镜滑车规格", "pulley"], "type": "num"},
    {"payload": "wirerope", "keys": ["悬吊钢丝绳规格", "wirerope"], "type": "str"},
    {"payload": "HeightOfBeam", "keys": ["跨越线路起始桩号临时横梁与横担距离", "HeightOfBeam"], "type": "num"}
]

# draw7 封网示例图
_DRAW7_FIELDS = [
    {"payload": "length", "keys": ["每相封网长度", "name"], "type": "str"},
    {"payload": "text1", "keys": ["封网绳直径", "dimao"], "type": "num"},
    {"payload": "text2", "keys": ["封网绳长度", "width"], "type": "num"},
    {"payload": "text3", "keys": ["绝缘杆直径", "width1"], "type": "num"},
    {"payload": "text4", "keys": ["绝缘杆长度", "chenglisuo"], "type": "str"},
    {"payload": "text5", "keys": ["限位绳规格", "width2"], "type": "num"},
    {"payload": "length2", "keys": ["相邻绝缘杆的间距", "length"], "type": "num"},
]

# draw8 敷设示意图
_DRAW8_FIELDS = [
    {"payload": "dyneema", "keys": ["承载索规格", "name"], "type": "str"},
    {"payload": "stayCord", "keys": ["封网拉绳规格", "dimao"], "type": "str"},
    {"payload": "width", "keys": ["相邻绝缘杆的间距", "width"], "type": "num"}
]

# ===================== 主方法 =====================
# 单线图
def v2_etl_draw1(ctx: dict):
    type_str = ctx.get("杆塔图纸号")
    full_type = type_str if isinstance(type_str, str) else ""
    voltage = ""
    if full_type:
        voltage = full_type.strip().split("-", 1)[0].strip()
    voltage_with_kv = voltage + "kV" if voltage else ""
    payload_obj = {
        "voltage": voltage_with_kv,
        "type": full_type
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
        "height": _num_str(_pick_ctx(ctx, ["被跨越电力线高度"])),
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
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw4/1"
    return _post_draw(url, "v2_etl_draw4", payload_obj)


# 起始塔临时横梁悬挂示意图
def v2_etl_draw5(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW5_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw5/1"
    return _post_draw(url, "v2_etl_draw5", payload_obj)

# 封网示意图
def v2_etl_draw7(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW7_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw7/1"
    return _post_draw(url, "v2_etl_draw7", payload_obj)

# 敷设示意图
def v2_etl_draw8(ctx: dict):
    payload_obj = _build_payload(ctx, _DRAW8_FIELDS)
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw8/1"
    return _post_draw(url, "v2_etl_draw8", payload_obj)


# 流程图
def v2_etl_draw11(ctx: dict):
    payload_obj = {
        "text1": "国网内蒙古东部电力有限公司建设分公司",
        "text2": "大保建设管理有限公司",
        "text3": "山东送变电工程有限公司",
        "text4": "宋锋",
        "text5": "姚桂志",
        "text6": "王海滨",
        "text7": "韩涛",
        "text8": "吴海平",
        "text9": "赵瑞",
        "text10": "张扬",
        "text11": "荣振成",
        "text12": "王毅",
        "text13": "曾贵林、胡恩亮",
        "text14": "江从何"
    }
    url = f"{app_config.DRAW_SERVICE}/v2/etl/draw11/1"
    return _post_draw(url, "v2_etl_draw11", payload_obj)

