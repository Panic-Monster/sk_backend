# 这里配置A、B表还有A/B表的规则
FIELD_RULES = {
    ('跨输电线_施工工器具配置计划表', '档距在200米及以下'): [
        {
            "raw_key": "眼镜滑车规格",
            "display_key": "眼镜滑车__眼镜滑车__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索规格",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "承载索长度",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "牵网绳规格",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "牵网绳长度",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "绝缘杆直径",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绝缘杆长度",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "封网绳直径",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "封网绳长度",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "非绝缘段钢丝绳规格",
            "display_key": "钢丝绳套__承载索非绝缘段__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "地锚规格",
            "display_key": "地锚__承载索锚固及机动绞磨锚固__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索公称直径",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value, 'phi')"
        },
        {
            "raw_key": "8字环",
            "display_key": "8字环__承载索锚固__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "钢丝绳套规格",
            "display_key": "钢丝绳套1__临时横梁悬吊__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绞磨规格",
            "display_key": "机动绞磨__机动绞磨__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "吊装滑车规格",
            "display_key": "起重滑车__起吊用__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "悬吊眼镜滑车钢丝绳规格",
            "const": "Φ18"
        },
    ],
    ('跨输电线_施工工器具配置计划表', '档距在200米～300米'): [
        {
            "raw_key": "眼镜滑车规格",
            "display_key": "眼镜滑车__眼镜滑车__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索规格",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "承载索长度",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "牵网绳规格",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "牵网绳长度",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "绝缘杆直径",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绝缘杆长度",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "封网绳直径",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "封网绳长度",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "非绝缘段钢丝绳规格",
            "display_key": "钢丝绳套__承载索非绝缘段__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "地锚规格",
            "display_key": "地锚__承载索锚固及机动绞磨锚固__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索公称直径",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value, 'phi')"
        },
        {
            "raw_key": "8字环",
            "display_key": "8字环__承载索锚固__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "钢丝绳套规格",
            "display_key": "钢丝绳套1__临时横梁悬吊__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绞磨规格",
            "display_key": "机动绞磨__机动绞磨__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "吊装滑车规格",
            "display_key": "起重滑车__起吊用__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "悬吊眼镜滑车钢丝绳规格",
            "const": "Φ20"
        },
    ],
    ('跨输电线_施工工器具配置计划表', '档距在300米～400米'): [
        {
            "raw_key": "眼镜滑车规格",
            "display_key": "眼镜滑车__眼镜滑车__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索规格",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "承载索长度",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "牵网绳规格",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "牵网绳长度",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "绝缘杆直径",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绝缘杆长度",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "封网绳直径",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "封网绳长度",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "非绝缘段钢丝绳规格",
            "display_key": "钢丝绳套__承载索非绝缘段__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "地锚规格",
            "display_key": "地锚__承载索锚固及机动绞磨锚固__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索公称直径",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value, 'phi')"
        },
        {
            "raw_key": "8字环",
            "display_key": "8字环__承载索锚固__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "钢丝绳套规格",
            "display_key": "钢丝绳套1__临时横梁悬吊__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绞磨规格",
            "display_key": "机动绞磨__机动绞磨__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "吊装滑车规格",
            "display_key": "起重滑车__起吊用__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "悬吊眼镜滑车钢丝绳规格",
            "const": "Φ22"
        }
    ],
    ('跨输电线_施工人员配置计划表', '单回路交流线路'): [
        {
            "raw_key": "投入施工班组总人数数量",
            "display_key": "合计__合计__数量",
            "formula": ""
        }
    ],
    ('跨输电线_施工人员配置计划表', '同塔双回交流线路'): [
        {
            "raw_key": "投入施工班组总人数数量",
            "display_key": "合计__合计__数量",
            "formula": ""
        }
    ],
    ('跨输电线_施工人员配置计划表', '直流线路'): [
        {
            "raw_key": "投入施工班组总人数数量",
            "display_key": "合计__合计__数量",
            "formula": ""
        }
    ],
    ('跨高速_施工工器具配置表', '适用于承力索受力大于30kN，小于48kN的施工工况'): [
        {
            "raw_key": "承载索规格",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "承载索长度",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "牵网绳规格",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "牵网绳长度",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "绝缘杆直径",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绝缘杆长度",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "封网绳直径",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "封网绳长度",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "非绝缘段钢丝绳规格",
            "display_key": "钢丝绳套__承载索非绝缘段__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "卸扣规格",
            "display_key": "卸扣__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索地锚规格",
            "display_key": "地锚__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索调节用手扳葫芦规格",
            "display_key": "手扳葫芦__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "8字环",
            "display_key": "8字环__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "跨越架拉线规格",
            "display_key": "钢绞线__跨越架拉线__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "拉线地锚规格",
            "display_key": "地锚__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "拉线调节用手扳葫芦规格",
            "display_key": "手扳葫芦__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "眼镜滑车规格",
            "display_key": "眼镜滑车__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索公称直径",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'left')"
        }
    ],
    ('跨高速_施工工器具配置表', '适用于承力索受力小于30kN的施工工况'): [
        {
            "raw_key": "承载索规格",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "承载索长度",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "牵网绳规格",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "牵网绳长度",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "绝缘杆直径",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绝缘杆长度",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "封网绳直径",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "封网绳长度",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "非绝缘段钢丝绳规格",
            "display_key": "钢丝绳套__承载索非绝缘段__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "卸扣规格",
            "display_key": "卸扣__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索地锚规格",
            "display_key": "地锚__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索调节用手扳葫芦规格",
            "display_key": "手扳葫芦__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "8字环",
            "display_key": "8字环__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "跨越架拉线规格",
            "display_key": "钢绞线__跨越架拉线__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "拉线地锚规格",
            "display_key": "地锚__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "拉线调节用手扳葫芦规格",
            "display_key": "手扳葫芦__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "眼镜滑车规格",
            "display_key": "眼镜滑车__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索公称直径",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'left')"
        }
    ],

    ('跨铁路_施工工器具配置表', '适用于所有施工工况'): [
        {
            "raw_key": "跨越架拉线钢绞线规格",
            "display_key": "钢绞线__跨越架拉线__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "跨越架拉线钢丝绳规格",
            "display_key": "钢绞线__跨越架拉线__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "拉线地锚规格",
            "display_key": "地锚__跨越架拉线地锚__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "拉线调节用手扳葫芦规格",
            "display_key": "手扳葫芦__补强用__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "承载索规格",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "承载索长度",
            "display_key": "迪尼玛绳__承载索__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "承载索数量",
            "display_key": "迪尼玛绳__承载索__数量",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "牵网绳规格",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "牵网绳长度",
            "display_key": "迪尼玛绳__牵网绳__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "牵网绳数量",
            "display_key": "迪尼玛绳__牵网绳__数量",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "绝缘杆直径",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "绝缘杆长度",
            "display_key": "绝缘撑杆__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "封网绳直径",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "封网绳长度",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "非绝缘段钢丝绳规格",
            "display_key": "钢丝绳套__承载索非绝缘段__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "卸扣规格",
            "display_key": "卸扣__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "地锚规格",
            "display_key": "地锚__承载索锚固__规格",
            "formula": "fmt_num(value)"
        },
        # 绘图参数
        {
            "raw_key": "临时横梁钢抱杆直径",
            "display_key": "临时横梁__根据临时横梁长度确定数量__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "临时横梁钢抱杆长度",
            "display_key": "临时横梁__根据临时横梁长度确定数量__规格",
            "formula": "fmt_pick(value,'len_num')"
        },
        {
            "raw_key": "悬吊钢丝绳规格",
            "display_key": "钢丝绳套__临时横梁悬吊__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "眼镜滑车规格",
            "display_key": "眼镜滑车__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "限位绳规格",
            "display_key": "限位绳__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "封网拉绳规格",
            "display_key": "封网绳__组合网装置__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "吊装钢丝绳规格",
            "display_key": "钢丝绳套__临时横梁悬吊__规格",
            "formula": "fmt_pick(value,'left')"
        },
        {
            "raw_key": "吊装滑车规格",
            "display_key": "起重滑车__起吊用__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "绞磨规格",
            "display_key": "机动绞磨__NA__规格",
            "formula": "fmt_num(value)"
        },
        {
            "raw_key": "钢丝绳套规格",
            "display_key": "钢丝绳套__临时横梁悬吊__规格",
            "formula": "fmt_pick(value,'left')"
        },
    ],
}
