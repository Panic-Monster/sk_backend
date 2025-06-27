import requests
import json
import logging

from app.utils.baseUtil import get_by_index, gfloat, bfloats, bint, bints, bstr, bstrs, gfloats, gint
from configs import app_config

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)

# 被跨越物类型,被跨越起始桩号,跨越线路起始杆塔全高,跨越线路起始杆塔呼高,起始杆塔所处海拔高度,
# 被跨越线路名称,被跨越电力线高度,被跨越电力线所处海拔高度,跨越点与跨越起始桩距离,被跨越电力线与导线最大弧垂时垂直距离,
# 被跨越终止桩号,跨越线路终止杆塔全高,跨越线路终止杆塔呼高,跨越档距
def draw_out1(start, crossed, end):
    print()
    print('draw_out1 = %s' % json.dumps((start, crossed, end), ensure_ascii=False))
    print()
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    def get_crossed(a):
        return {
            "type": str(gint(get_by_index(a, 0))),  # 铁路
            "code": str(get_by_index(a, 1)),
            "height": str(gfloat(get_by_index(a, 2))),
            "hugao": "0",
            "altitude": str(gfloat(get_by_index(a, 3))),
            "distance": str(gfloat(get_by_index(a, 4))),
            "distance1": str(gfloat(get_by_index(a, 5)))  # 默认值
        }

    # 兼容 crossed是一维和二维的情况
    crossed1 = [get_crossed(a) for a in crossed] if isinstance(get_by_index(crossed, 0), (list, tuple)) else [
        get_crossed(crossed)]
    # 初始化 base_data 结构
    base_data = {
        "start": [
            {
                "type": "0",  # 起始杆塔
                "code": str(get_by_index(start, 0)),
                "height": str(gfloat(get_by_index(start, 1))),
                "hugao": str(gfloat(get_by_index(start, 2))),
                "altitude": str(gfloat(get_by_index(start, 3))),
                "distance": "0",
                "distance1": "0"
            }
        ],
        "crossed": crossed1,
        "end": [
            {
                "type": "0",  # 终止杆塔
                "code": str(get_by_index(end, 0)),
                "height": str(gfloat(get_by_index(end, 1))),
                "hugao": str(gfloat(get_by_index(end, 2))),
                "altitude": str(gfloat(get_by_index(end, 3))),
                "distance": str(gfloat(get_by_index(end, 4))),
                "distance1": "0"  # 默认值
            }
        ]
    }

    url = f"{app_config.DRAW_SERVICE}/v1/draw1"
    headers = {
        'Content-Type': 'application/json'
    }
    payload = json.dumps(base_data)
    print()
    print('draw_out1 = %s' % json.dumps(base_data, ensure_ascii=False, indent=4))
    print()

    try:
        response = requests.request("POST", url, headers=headers, data=payload)

        if response.status_code == 200:
            return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
        else:
            print(f"请求失败，状态码：{response.status_code}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"请求异常：{e}")
        return None
    except Exception as e:
        print(f"未预料的异常：{e}")
        return None


def draw_out2(width_sg, dyneema1, dyneema2, wirerope):
    print('\n\ndraw_out2 = %s' % json.dumps((width_sg, dyneema1, dyneema2, wirerope), ensure_ascii=False))

    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    payload = {
        "width_sg": str(gfloat(width_sg)),
        # "fibre": fibre,
        "dyneema1": str(gfloat(dyneema1)),
        # "polypropylene": polypropylene,
        "dyneema2": str(gfloat(dyneema2)),
        "wirerope": str(gfloat(wirerope))
    }
    print(payload)
    payload = json.dumps(payload)
    url = f"{app_config.DRAW_SERVICE}/v1/draw2"
    headers = {
        'Content-Type': 'application/json'
    }
    print(url)
    response = requests.request("POST", url, headers=headers, data=payload)

    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


# 跨越起始桩号,跨越终止桩号,被跨越线路名称,被跨越物类型, 交叉跨越角,
# 被跨越电力线宽度,每极导线封网宽度,保护网长度,输电线路起始桩转角角度,输电线路终止桩转角角度,
# 绝缘网1与起始桩距离,绝缘网1与终止桩距离,绝缘网2与起始桩距离,绝缘网2与终止桩距离,跨越距离
def draw_out3(mark1, mark2, mark3, type, angle, distance1, distance2, distance3, angle1, angle2, baogan_left_up,
              baogan_right_up, baogan_left_down, baogan_right_down, zhongjian_ruler):
    print('\n\ndraw_out3 = %s' % json.dumps(
        (mark1, mark2, mark3, angle, distance1, distance2, distance3, angle1, angle2, baogan_left_up, baogan_right_up,
         baogan_left_down, baogan_right_down, zhongjian_ruler), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    payload = json.dumps({
        "mark1": str(mark1),
        "mark2": str(mark2),
        "mark3": str(mark3),
        "type": str(type),
        "angle": str(angle),
        "distance1": str(gfloat(distance1)),
        "distance2": str(gfloat(distance2)),
        "distance3": str(gfloat(distance3)),

        "angle1": str(angle1),
        "angle2": str(angle2),
        "baogan_left_up": str(gfloat(baogan_left_up)),
        "baogan_right_up": str(gfloat(baogan_left_up)),
        "baogan_left_down": str(gfloat(baogan_left_up)),
        "baogan_right_down": str(gfloat(baogan_left_up)),
        "zhongjian_ruler": str(gfloat(zhongjian_ruler))

    })
    url = f"{app_config.DRAW_SERVICE}/v1/draw3"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)

    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None

# 起始桩杆塔型号,起始桩塔转角角度,贯通线电压,贯通线角度, 被跨越铁路名称,
# 被跨越铁路角度,承载索迪尼玛绳规格,钢丝绳规格,封网长度, 封网宽度,钢板地锚规格

def draw_out3_2(code,rotate1,voltage,rotate2,railway_name,rotate3,dyneema,wirerope,length,width,specification):
    print('\n\ndraw_out3_2 = %s' % json.dumps(
        (code, rotate1, voltage, rotate2, railway_name, rotate3, dyneema, wirerope, length, width, specification), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    payload = json.dumps({
        "code": str(code),
        "rotate1": str(gfloat(rotate1)),
        "voltage": str(gfloat(voltage)),
        "rotate2": str(gfloat(rotate2)),
        "railway_name": str(railway_name),
        "rotate3": str(gfloat(rotate3)),
        "dyneema": str(gfloat(dyneema)),
        "wirerope": str(gfloat(wirerope)),
        "length": str(gfloat(length)),
        "width": str(gfloat(width)),
        "specification": str(gfloat(specification)),
    })
    url = f"{app_config.DRAW_SERVICE}/v1/draw3_2"
    headers = {
        'Content-Type': 'application/json'
    }
    print(payload)
    response = requests.request("POST", url, headers=headers, data=payload)

    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None



def draw_out4(dinima, huanshiqi, kengshen, dimao):
    print('\n\ndraw_out4 = %s' % json.dumps((dinima, huanshiqi, kengshen, dimao), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    payload = json.dumps({
        "dinima": str(dinima),
        "huanshiqi": str(huanshiqi),
        "kengshen": str(kengshen),
        "dimao": str(dimao)
    })
    url = f"{app_config.DRAW_SERVICE}/v1/draw4"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def draw_out5(mark1, mark2, mark3, mark4):
    print('\n\ndraw_out5 = %s' % json.dumps((mark1, mark2, mark3, mark4), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None
    payload = json.dumps({
        "mark1": str(gfloat(mark1)),
        "mark2": str(gfloat(mark2)),
        "mark3": str(gfloat(mark3)),
        "mark4": str(mark4),

    })
    url = f"{app_config.DRAW_SERVICE}/v1/draw5"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def draw_out6(mark1, mark2):
    print('\n\ndraw_out6 = %s' % json.dumps((mark1, mark2), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None
    mark1, mark2 = bstrs(mark1, mark2)
    payload = {
        "mark1": mark1,
        "mark2": mark2
    }
    payload = json.dumps(payload)
    url = f"{app_config.DRAW_SERVICE}/v1/draw6"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)

    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


# 杆塔设计图纸型号,跨越线路终止杆塔型号,终止桩整体临时横梁规格,封网系统_眼镜滑车_规格,临时横梁拉线钢丝绳套_规格_直径_长度_15_100,
# 双眼滑车用钢丝绳套_规格_直径,临时横梁偏移距离,横梁与横担之间距离,手扳葫芦规格
def draw_out7(tower_model, tower_name, crossbeam_length_diameter, trolley_weight, wirerope1_diameter,
              wirerope2_diameter, crossbeam_deviation, crossbeam_height, shoubanhulu):
    print('\n\ndraw_out7 = %s' % json.dumps(
        (tower_model, tower_name, crossbeam_length_diameter, trolley_weight, wirerope1_diameter,
         wirerope2_diameter, crossbeam_deviation, crossbeam_height, shoubanhulu), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None
    payload = json.dumps({
        "tower_model": str(tower_model),
        "tower_name": str(tower_name),
        "crossbeam_length_diameter": str(crossbeam_length_diameter),
        "trolley_weight": str(gfloat(trolley_weight)),
        "wirerope1_diameter": str(wirerope1_diameter),
        "wirerope2_diameter": str(wirerope2_diameter),
        "crossbeam_deviation": str(gfloat(crossbeam_deviation)),
        "shoubanhulu": str(gfloat(shoubanhulu)),
        "crossbeam_height": str(gfloat(crossbeam_height))
    })
    url = f"{app_config.DRAW_SERVICE}/v1/draw7"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)

    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


# 并排跨越架数量,封网主绳地锚规格,拉网绳地锚,钢管架拉线地锚规格,拉网绳拖拽网片迪尼玛绳规格,
# 承载索迪尼玛绳规格,钢丝绳规格,左侧拉网绳地锚与跨越架水平距离,钢管跨越架长度,绝缘网规格,
# 跨越架宽度,右侧跨越架宽度,右侧拉网绳地锚与跨越架水平距离,封网长度,左右两侧跨越架之间距离,
# 上下两个跨越架之间距离,施工线路与被跨铁路的夹角,被跨铁路与左侧跨越架最小距离,被跨铁路与右侧跨越架最小距离,被跨越铁路名称
def draw_out8(
        type_num, fwzs_dimao, lx_dimao, ggj_lxdm, dnm_sheng,
        dnm_cls, gss_lx, parm1_1, parm1_2, parm1_3,
        centre_1, parm1_4, parm1_5, center_1_short, center_1_long,
        distance1_2, rotate_angle, kuayue_distance_left, kuayue_distance_right, kuayue_name
):
    print('\n\ndraw_out8 = %s' % json.dumps(
        (type_num, fwzs_dimao, lx_dimao, ggj_lxdm, dnm_sheng, dnm_cls, gss_lx, parm1_1, parm1_2, parm1_3, centre_1,
         parm1_4, parm1_5, center_1_short, center_1_long, distance1_2, rotate_angle, kuayue_distance_left,
         kuayue_distance_right, kuayue_name), ensure_ascii=False))

    if app_config.DRAW_DEFAULT_ENABLED:
        return None
    # 构建请求负载
    payload = json.dumps({
        "type_num": str(type_num),
        "fwzs_dimao": str(gfloat(fwzs_dimao)),
        "lx_dimao": str(gfloat(lx_dimao)),
        "ggj_lxdm": str(gfloat(ggj_lxdm)),
        "dnm_sheng": str(gfloat(dnm_sheng, 14)),
        "dnm_cls": str(gfloat(dnm_cls, 16)),
        "gss_lx": str(gfloat(gss_lx, 15)),
        "parm1_1": str(gfloat(parm1_1)),
        "parm1_2": str(gfloat(parm1_2)),
        "parm1_3": str(gfloat(parm1_3)),
        "centre_1": str(gfloat(centre_1)),
        "parm1_4": str(gfloat(parm1_4)),
        "parm1_5": str(gfloat(parm1_5)),
        "center_1_short": str(gfloat(center_1_short)),
        "center_1_long": str(gfloat(center_1_long)),
        "distance1_2": str(gfloat(distance1_2)),
        "rotate_angle": str(gfloat(rotate_angle)),
        "kuayue_distance_left": str(gfloat(kuayue_distance_left)),
        "kuayue_distance_right": str(gfloat(kuayue_distance_right)),
        "kuayue_name": str(kuayue_name)
    })
    print(payload)
    # 发送请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw8"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    print("draw8绘图失败")
    return None


# 跨越起始桩号,跨越终止桩号,被跨铁路宽度,钢丝绳规格,被跨越铁路名称,
# 拉网绳拖拽网片迪尼玛绳规格,承载索迪尼玛绳规格,输电线路起始桩侧钢管跨越架高度,输电线路起始桩侧钢管跨越架宽度,输电线路终止桩侧钢管跨越架高度,
# 输电线路终止桩侧钢管跨越架宽度,铁路电线高度,封网主绳地锚规格,钢管跨越架拉线地锚规格,拉网绳地锚规格,
# 输电线路起始桩侧钢管跨越架距离铁路水平距离,输电线路终止桩侧钢管跨越架距离铁路水平距离,拉网绳与铁路电杆垂直距离
# startCode, endCode, RoadWidth, wirerope, RoadName,
# NetPullingRope, MainRopeForSealingNet, CrossHeight1, CrossWidth1, CrossHeight2,
# CrossWidth2, poleHeight, GroundAnchor1, CrossingFrameStayAnchor1, StayAnchor1
# interval1, interval2, safetyHeight


def draw_out9(startCode, endCode, RoadWidth, wirerope, RoadName,
              NetPullingRope, MainRopeForSealingNet, CrossHeight1, CrossWidth1, CrossHeight2,
              CrossWidth2, poleHeight, GroundAnchor1, CrossingFrameStayAnchor1, StayAnchor1,
              interval1, interval2, safetyHeight, type=3):
    print('\n\ndraw_out9 = %s' % json.dumps((startCode, endCode, RoadWidth, wirerope, RoadName,
                                             NetPullingRope, MainRopeForSealingNet, CrossHeight1, CrossWidth1,
                                             CrossHeight2,
                                             CrossWidth2, poleHeight, GroundAnchor1, CrossingFrameStayAnchor1,
                                             StayAnchor1,
                                             interval1, interval2, safetyHeight, type), ensure_ascii=False)
          )
    if app_config.DRAW_DEFAULT_ENABLED:
        return None
    # 类型转换

    # 构建请求负载
    payload = json.dumps({
        "type": str(type),
        "CrossWidth1": str(gfloat(CrossWidth1)),
        "CrossWidth2": str(gfloat(CrossWidth2)),
        "CrossHeight1": str(gfloat(CrossHeight1)),
        "CrossHeight2": str(gfloat(CrossHeight2)),
        "RoadWidth": str(gfloat(RoadWidth)),
        "GroundAnchor1": str(gfloat(GroundAnchor1)),
        "StayAnchor1": str(gfloat(StayAnchor1)),
        "CrossingFrameStayAnchor1": str(gfloat(CrossingFrameStayAnchor1)),
        "RoadName": str(RoadName),
        "interval1": str(gfloat(interval1)),
        "interval2": str(gfloat(interval2)),
        "poleHeight": str(gfloat(poleHeight)),
        "startCode": str(startCode),
        "endCode": str(endCode),
        "wirerope": str(wirerope),
        "NetPullingRope": str(NetPullingRope),
        "MainRopeForSealingNet": str(MainRopeForSealingNet),
        "safetyHeight": str(gfloat(safetyHeight))
    })

    # 发送请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw9"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def draw_out10(wire1, wire2, width, width_per_cell, height, height_per_cell,
               ground_anchor_height, dimao1, dimao2, dimao3):
    print('\n\ndraw_out10 = %s' % json.dumps((wire1, wire2, width, width_per_cell, height, height_per_cell,
                                              ground_anchor_height, dimao1, dimao2, dimao3), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None
    # 类型转换

    # 构建请求负载
    payload = json.dumps({
        "wire1": str(wire1),
        "wire2": str(gfloat(wire2)),
        "width": str(gfloat(width)),
        "width_per_cell": str(gfloat(width_per_cell)),
        "height": str(gfloat(height)),
        "height_per_cell": str(gfloat(height_per_cell)),
        "ground_anchor_height": str(gfloat(ground_anchor_height)),
        "dimao1": str(gfloat(dimao1)),
        "dimao2": str(gfloat(dimao2)),
        "dimao3": str(gfloat(dimao3))
    })

    # 发送请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw10"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def draw_out11(str2, str3, str4, str5, str6, str8):
    print('\n\ndraw_out11 = %s' % json.dumps((str2, str3, str4, str5, str6, str8), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    # 构建请求负载
    payload = json.dumps({
        "str2": str(gfloat(str2)),
        "str3": str(gfloat(str3)),
        "str4": str(gfloat(str4)),
        "str5": str(gfloat(str5)),
        "str6": str(gfloat(str6)),
        "str8": str(gfloat(str8))
    })
    # 发送请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw11"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)

    # 处理响应

    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def get_draw12():
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    # 发送GET请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw12"
    response = requests.get(url)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def draw_out13(marks):
    print('\n\ndraw_out13 = %s' % marks)
    if app_config.DRAW_DEFAULT_ENABLED:
        return None
    # 类型转换
    marks = bstrs(marks)

    # 构建请求负载
    payload = json.dumps({
        "marks": [marks],

    })

    # 发送请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw13"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def get_draw14():
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    # 发送GET请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw14"
    response = requests.get(url)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def draw_out15(length, thickness, diameter):
    print('\n\ndraw_out15 = %s' % json.dumps((length, thickness, diameter), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None
    # 类型转换
    length = bstr(length)  # 保持为字符串，因为格式特殊
    thickness = str(gfloat(thickness))
    diameter = str(gfloat(diameter))

    # 构建请求负载
    payload = json.dumps({
        "length": length,
        "thickness": thickness,
        "diameter": diameter
    })

    # 发送POST请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw15"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.post(url, headers=headers, data=payload)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def get_draw16():
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    # 发送GET请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw16"
    response = requests.get(url)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


def draw_out18(RoadName, startCode, endCode):
    print('\n\ndraw_out18 = %s' % json.dumps((RoadName, startCode, endCode), ensure_ascii=False))
    if app_config.DRAW_DEFAULT_ENABLED:
        return None

    # 构建请求负载
    payload = json.dumps({
        "RoadName": str(RoadName),
        "startCode": str(startCode),
        "endCode": str(endCode)
    })

    # 发送POST请求到绘图服务
    url = f"{app_config.DRAW_SERVICE}/v1/draw18"
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.post(url, headers=headers, data=payload)

    # 处理响应
    if response.status_code == 200:
        return '<img src="%s/%s" />' % (app_config.DRAW_IMAGE_PREFIX, response.text.strip('"'))
    return None


if __name__ == '__main__':
    pass

    # 调用 draw_out1 函数并打印结果

    # print(draw_out2(**drw2))
