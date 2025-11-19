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
