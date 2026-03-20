# 这里定义所有的特殊情况下插件与字段的提取配置
# 配置说明：
# plugins：定义了插件与字段的映射关系，指定哪些插件负责提取哪些字段数据，plugins中的各plugin按配置顺序依次执行
# priorities：定义了多个插件都能提供同一字段时的取值优先级问题；可为数组或字符串，字符串指定优先级最高，若为数组，数组中越靠前的插件取值优先级越高。


# 抽取公共配置keys
# 单位
unit_keys = ["建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称"]

# 光缆
cable_all_keys = ["光缆1型号", "光缆1总截面", "光缆1外径", "光缆1弹性模量", "光缆1膨胀系数",
                  "光缆1计算重量", "光缆1额定拉断力", "光缆1安全系数", "光缆1最大使用应力",
                  "光缆1平均使用应力",
                  "光缆2型号", "光缆2总截面", "光缆2外径", "光缆2弹性模量", "光缆2膨胀系数",
                  "光缆2计算重量", "光缆2额定拉断力", "光缆2安全系数", "光缆2最大使用应力",
                  "光缆2平均使用应力"]
cable_keys = ["光缆型号", "光缆总截面", "光缆外径", "光缆弹性模量", "光缆膨胀系数",
              "光缆计算重量", "光缆额定拉断力", "光缆安全系数", "光缆最大使用应力",
              "光缆平均使用应力"]

# 放线段
laying_line_keys = ["放线段起始桩号", "放线段终止桩号"]

EXTRACT_CONFIG = {
    "跨输电线": {
        "plugins": {
            "site_survey_v6": ["跨越线路起始桩号", "跨越线路终止桩号", "跨越档档距", "跨越地点设计风速", *laying_line_keys, "放线段总长度", "跨越地点覆冰厚度"],
            "line_sections_v1": [*laying_line_keys, "放线段总长度",
                                 *unit_keys,
                                 *cable_all_keys],
            "tower_detail_v6": ["跨越档档距"],
            "design_spec_v2": [*unit_keys, *cable_all_keys, "跨越地点覆冰厚度"]
        },
        "priorities": {
            "跨越档档距": ["tower_detail_v6", "site_survey_v6"],
            **{key: ["design_spec_v2", "line_sections_v1"] for key in cable_all_keys},
            **{key: ["line_sections_v1", "site_survey_v6"] for key in [*laying_line_keys, "放线段总长度"]},
            "跨越地点覆冰厚度": ["design_spec_v2", "site_survey_v6"]
        }
    },
    "跨高速": {
        "plugins": {
            "gao_su_site_survey_v6": ["跨越起始桩号", "跨越终止桩号", "跨越档档距"],
            "gao_su_line_sections_v1": [*laying_line_keys,
                                        *unit_keys,
                                        *cable_all_keys],
            "gao_su_tower_detail_v6": ["跨越档档距"],
            "gao_su_design_spec_v2": [*unit_keys, *cable_all_keys]
        },
        "priorities": {
            "跨越档档距": ["gao_su_tower_detail_v6", "gao_su_site_survey_v6"],
            **{key: ["gao_su_design_spec_v2", "gao_su_line_sections_v1"] for key in cable_all_keys}
        }
    },
    "跨铁路": {
        "plugins": {
            "tie_lu_site_survey_v6": ["跨越线路起始桩号", "跨越线路终止桩号", "跨越档档距"],
            "tie_lu_line_sections_v1": [*laying_line_keys,
                                        *unit_keys,
                                        *cable_keys],
            "tie_lu_tower_detail_v6": ["跨越档档距"],
            "tie_lu_design_spec_v2": [*unit_keys, *cable_keys]
        },
        "priorities": {
            "跨越档档距": ["tie_lu_tower_detail_v6", "tie_lu_site_survey_v6"],
            **{key: ["tie_lu_design_spec_v2", "tie_lu_line_sections_v1"] for key in cable_keys}
        }
    }
}


ORIGINAL_DATA = [
    {"label": "跨越封网侧面示意图", "value": 1},
    {"label": "绝缘网组装示意图", "value": 2},
    {"label": "交叉跨越俯视示意图", "value": 3},
    {"label": "承力索地锚埋设示意图", "value": 4},
    {"label": "导线展放示意图", "value": 5},
    {"label": "临锚示意图", "value": 6},
    {"label": "杆塔临时横梁悬挂示意图", "value": 7},
    {"label": "跨越铁路和高速公路封网俯视示意图", "value": 8},
    {"label": "跨越高速公路、铁路侧面示意图", "value": 9},
    {"label": "跨越架拉线及地锚设置示意图", "value": 11},
    {"label": "扣件示意图", "value": 13},
    {"label": "跨越架钢管示意图", "value": 15},
    {"label": "防护网展放示意图", "value": 18},
    {"label": "索桥跨越架封网拆除示意图", "value": 19},
    {"label": "单线图", "value": 'v2et1'},
    {"label": "平面示意图", "value": 'v2et2'},
    {"label": "跨越装置布置正视图", "value": 'v2ethw32'},
    {"label": "跨越装置布置正视图（俯视图）", "value": 'v2ethw43'},
    {"label": "临时横梁悬挂示意图", "value": 'v2et5'},
    {"label": "封网示意图", "value": 'v2ethw7'},
    {"label": "敷设示意图", "value": 'v2ethw8'},
    {"label": "承载索锚固示意图", "value": 'v2ethw9'},
    {"label": "临时横梁吊装示意图", "value": 'v2et10'},
    {"label": "施工组织机构图", "value": 'v2et12'},
    {"label": "跨越高速公路：跨越架搭设示意图", "value": 'v2hw4'},
    {"label": "跨越架正面示意图", "value": 'v2rw13'},
    {"label": "跨越架侧视示意图", "value": 'v2rw14'},
    {"label": "跨越架拉线设置示意图", "value": 'v2rw15'},
    {"label": "跨越高速公路：封道施工期间交通布控区示意图", "value": 12},
    {"label": "承插型盘扣式钢管脚手架示意图", "value": 14},
    {"label": "拉线绑扎示意图", "value": 16},
    {"label": "搭接示意图", "value": 17},
    {"label": "跨越高速公路：施工区域标牌及设施布设图", "value": 59}
]