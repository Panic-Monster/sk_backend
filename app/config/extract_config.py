# 这里定义所有的特殊情况下插件与字段的提取配置
# 配置说明：
# plugins：定义了插件与字段的映射关系，指定哪些插件负责提取哪些字段数据，plugins中的各plugin按配置顺序依次执行
# priorities：定义了多个插件都能提供同一字段时的取值优先级问题；可为数组或字符串，字符串指定优先级最高，若为数组，数组中越靠前的插件取值优先级越高。
EXTRACT_CONFIG = {
    "跨输电线": {
        "plugins": {
            "site_survey_v6": ["跨越线路起始桩号", "跨越线路终止桩号", "跨越档档距", "跨越地点设计风速"],
            "line_sections_v1": ["放线段起始桩号", "放线段终止桩号", "建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称"],
            "tower_detail_v6": ["跨越档档距"],
            "design_spec_v2": ["建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称"]
        },
        "priorities": {
            "跨越档档距": ["tower_detail_v6", "site_survey_v6"],
        }
    },
    "跨高速": {
        "plugins": {
            "gao_su_site_survey_v6": ["跨越起始桩号", "跨越终止桩号", "跨越档档距"],
            "gao_su_line_sections_v1": ['牵张段起始桩号', '牵张段终止桩号', "建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称"],
            "gao_su_tower_detail_v6": ["跨越档档距"],
            "gao_su_design_spec_v2": ["建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称"]
        },
        "priorities": {
            "跨越档档距": ["gao_su_tower_detail_v6", "gao_su_site_survey_v6"]
        }
    },
    "跨铁路": {
        "plugins": {
            "tie_lu_site_survey_v6": ["跨越线路起始桩号", "跨越线路终止桩号", "跨越档档距"],
            "tie_lu_line_sections_v1": ['放线段起始桩号', '放线段终止桩号', "建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称"],
            "tie_lu_tower_detail_v6": ["跨越档档距"],
            "tie_lu_design_spec_v2": ["建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称"]
        },
        "priorities": {
            "跨越档档距": ["tie_lu_tower_detail_v6", "tie_lu_site_survey_v6"]
        }
    }
}
