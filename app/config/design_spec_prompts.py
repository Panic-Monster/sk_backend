# -*- coding: utf-8 -*-
import json

def _schema_min(d):
    skel = {}
    for k, v in d.items():
        t = (v.get("type") or "").lower()
        if t == "string":
            skel[k] = ""
        elif t == "array":
            skel[k] = []
        elif t == "number":
            skel[k] = 0
        elif t == "object":
            skel[k] = {}
        else:
            skel[k] = ""
    return skel

def json_dumps_compact(obj, ensure_ascii=True):
    return json.dumps(obj, ensure_ascii=ensure_ascii, separators=(',', ':'))

PROMPTS = {
    "design_spec": {
        # 命名空间默认 system（各 schema 可覆盖）
        "system": (
            "你是一个结构化抽取助手。请严格按提示词要求输出 JSON，不要输出任何额外解释或文字。"
            "若未找到信息，字段用空字符串\"\"或空数组[]。"
        ),
        "schemas": {
            # —— 导线/地线/光缆（升级版，含全集、用于后续仲裁）——
            "models_v2": {
                "desc": "导线、地线、光缆型号抽取（含全集，便于后续对比）",
                "system": (
                    """
                    你是一个电力工程文档解析助手，任务：从中文工程文本中“仅抽取并规范化”导线、地线与光缆的“型号字符串”。
                    抽取与判别规则（必须全部遵守）：
                    1) 金属地线仅限 JLB/JL 等金属型号；出现“<型号> + 型? + 铝包钢绞线”也视为金属地线型号。
                    2) OPGW/ADSS 归类为光缆（cables），不属于地线型号。
                    3) 若出现“地线左侧采用…右侧采用…”或“本标段双根地线均采用 …”：
                       - 同时出现金属（JLB/JL/…）与光缆（OPGW/ADSS）：金属填入 ground_*，光缆进入 cables。
                       - 仅出现 OPGW/ADSS：视为两根光缆；ground_main 置空，cables 取前两条。
                    4) 型号必须完整，不得截断或改写；保持原始大小写/斜杠/连字符等格式。
                    5) 仅从提供的片段中抽取；若未出现，则对应字段置空串或空数组。

                    输出要求（硬性）：
                    A) 只输出“严格 JSON”，不得输出解释、中文文字、Markdown、代码块标记或多余字段。
                    B) 键名固定且顺序不限：conductor_main, conductor_all, ground_main, ground_all, cables。
                    C) “值必须是纯型号字符串”，不得包含任何前后缀、中文标签或单位：
                       - 禁止把键名或前缀写进值里：如 ground_/conductor_/cable_/cables_、"地线型号："、"导线：" 等。
                       - 允许的字符集合（建议）：字母/数字/斜杠/连字符/点/小写x（× 请转为 x）。例如：JL/G1A-240/30、JLB40-100、OPGW-90。
                    D) 若出现 OPGW/ADSS 且无 JLB/JL，则 ground_main=""，cables 最多取前两条；若同时出现金属与光缆，则金属进 ground_*、光缆进 cables。
                    E) 数组去重并按首现顺序保留；conductor_main 若存在取 conductor_all 的第一个，否则置空。cables 最多两条。
                    """
                ),
                "return_schema": {
                    "conductor_main": {"type": "string"},
                    "conductor_all": {"type": "array", "items": "string"},
                    "ground_main": {"type": "string"},
                    "ground_all": {"type": "array", "items": "string"},
                    "cables": {"type": "array", "items": "string", "max_items": 2}
                },
                "bindings": {
                    "导线型号": "$.conductor_main",
                    "导线型号_全部": "$.conductor_all",
                    "地线型号": "$.ground_main",
                    "光缆1型号": "$.cables[0]",
                    "光缆2型号": "$.cables[1]"
                },
                "prompt_template": (
                    """请从以下文本片段中抽取型号信息，仅输出 JSON：
                        {schema_json}
                        要求：
                        - 金属地线（JLB/JL…或“型号+型?+铝包钢绞线”表述）填入 ground_*；OPGW/ADSS 仅填入 cables；
                        - 若仅有 OPGW/ADSS 而无 JLB/JL，则 ground_main 置空，cables 取前两条；
                        - 若同时存在 JLB/JL 与 OPGW/ADSS，则 ground_main 取金属型号，OPGW/ADSS 进入 cables；
                        - 型号必须完整，不得截断或改写；未找到填空串或空数组；
                        - 字段值只能是“纯型号”，不得包含字段名前缀/中文/冒号/单位/描述词；
                          示例：'JLB40-100' ✅；'ground_JLB40-100' ❌；'地线型号：JLB40-100' ❌；
                          'JL/G1A-240/30 型铝包钢绞线' ❌（应返回 'JL/G1A-240/30'）。
                        - 仅从提供片段抽取，不得臆造；数组去重并保持出现顺序；cables 最多两条。
                        - 允许的字符集合（建议）：字母/数字/斜杠/连字符/点/小写x（若出现 × 请转为 x）；禁止在值中出现下划线“_”。
                        
                        候选（可参考，请按规则取舍，严禁把“键名”或“前缀”写进值里）：
                        {cands}
                        
                        片段：<<<
                        {window}
                        >>>
                    """
                ),
                "candidate_keys": ["conductor_candidates", "ground_candidates", "cable_candidates"]
            },
            "orgs_v1": {
                "desc": "参建单位抽取：建设/设计/监理/施工/运行（允许多家，数组返回）",
                "system": (
                    "你是一个结构化抽取助手，任务是从电力工程文档中抽取参建单位信息。"
                    "必须严格输出 JSON，字段值只包含“真实机构全称”，如“XX有限(责任)公司/XX集团/XX设计院/XX研究院/XX监理公司/XX送变电工程公司/XX供电公司”。"
                    "规范："
                    "1) 若有多家，返回数组；无则空数组。"
                    "2) 对“招标确定/另行确定/统筹确定/暂定/待定”等模糊表述，统一输出为 ['待定']。"
                    "3) 严格排除叙述性短语（如“严格遵照执行/运行阶段应及时修补…”等），仅保留机构名。"
                    "4) 只输出 JSON，不要任何解释。"
                ),
                "return_schema": {
                    "build": {"type": "array", "items": "string"},  # 建设单位
                    "design": {"type": "array", "items": "string"},  # 设计单位
                    "supervise": {"type": "array", "items": "string"},  # 监理单位
                    "construct": {"type": "array", "items": "string"},  # 施工单位
                    "operate": {"type": "array", "items": "string"}  # 运行单位
                },
                # 把 LLM JSON 映射到最终字段；列表会被 join("、")（见 apply_bindings 实现）
                "bindings": {
                    "建设单位": "$.build",
                    "建设管理单位": "$.build",
                    "设计单位": "$.design",
                    "监理单位": "$.supervise",
                    "施工单位": "$.construct",
                    "运行单位": "$.operate"
                },
                "prompt_template": (
                    "请从以下片段中抽取参建单位，仅输出 JSON：\n"
                    "{schema_json}\n"
                    "要求：\n"
                    "- 只保留机构全称（公司/集团/设计院/研究院/监理公司/送变电工程公司/供电公司等结尾）；\n"
                    "- “招标/另行/统筹/暂/待 + 确定”等视为['待定']；\n"
                    "- 严格排除非机构成分（如“严格遵照执行/运行阶段应...”等）。\n"
                    "候选（可参考）：\n{cands}\n"
                    "片段：<<<\n{window}\n>>>"
                ),
                # render_prompt 会把这些 key 的候选数组拼进 {cands}，帮助 LLM聚焦（可为空）
                "candidate_keys": [
                    "建设单位_candidates", "建设管理单位_candidates", "设计单位_candidates",
                    "监理单位_candidates", "施工单位_candidates", "运行单位_candidates"
                ],
                "coerce": {
                    # 别名：大模型可能返回的各种叫法（大小写/中英文都可）
                    "aliases": {
                        "build": [
                            "build", "建设单位", "建设单位名称", "建设管理单位", "建设管理单位名称",
                            "业主单位", "业主单位名称", "ownerUnit", "owner", "builder"
                        ],
                        "design": [
                            "design", "设计单位", "设计单位名称", "勘测设计单位", "勘测设计研究院",
                            "设计院", "designer", "designUnit"
                        ],
                        "supervise": [
                            "supervise", "监理单位", "监理单位名称", "工程监理单位", "监理方",
                            "supervisor", "superviseUnit"
                        ],
                        "construct": [
                            "construct", "施工单位", "施工单位名称", "承建单位", "承包单位", "安装单位",
                            "送变电工程公司", "constructor", "constructUnit"
                        ],
                        "operate": [
                            "operate", "运行单位", "运行单位名称", "运维单位", "运检单位", "运行维护单位",
                            "operator", "operateUnit"
                        ]
                    },
                    "normalize": {
                        "build": "org_name",
                        "design": "org_name",
                        "supervise": "org_name",
                        "construct": "org_name",
                        "operate": "org_name"
                    },
                    # 有真实机构时丢弃“待定/暂定”
                    "prefer_real": True
                }
            }
        }
    }

}

def schema_context(ns: str, key: str):
    ns_conf = PROMPTS[ns]
    sc = ns_conf["schemas"][key]
    ret = sc["return_schema"]
    keys = list(ret.keys())
    return {
        "system": sc.get("system") or ns_conf["system"],
        "schema_json": json_dumps_compact(_schema_min(ret), ensure_ascii=False),
        "schema_min":  _schema_min(ret),
        "keys": keys,
    }
