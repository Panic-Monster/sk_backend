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
                    "你是一个电力工程文档解析助手，任务是从文本中抽取导线、地线与光缆的型号信息。"
                    "抽取与判别规则："
                    "1) 金属地线仅限 JLB/JL 等金属型号，通常配合“铝包钢绞线”描述；若出现“型号 + 型? + 铝包钢绞线”，亦归为地线。"
                    "2) OPGW/ADSS 属于光缆，不属于地线型号。"
                    "3) 若出现“地线左侧采用…右侧采用…”或“本标段双根地线均采用 …”："
                    "   - 同时出现金属与光缆：金属型号填 ground_*，光缆型号填到 cables。"
                    "   - 仅出现 OPGW/ADSS：判定为两根光缆；ground_main 置空，cables 取前两条。"
                    "4) 型号必须完整，不得截断或改写。只输出 JSON，不要任何额外文字。"
                ),
                "return_schema": {
                    "conductor_main": {"type": "string"},
                    "conductor_all":  {"type": "array", "items": "string"},
                    "ground_main":    {"type": "string"},
                    "ground_all":     {"type": "array", "items": "string"},
                    "cables":         {"type": "array", "items": "string", "max_items": 2}
                },
                "bindings": {
                    "导线型号":       "$.conductor_main",
                    "导线型号_全部":   "$.conductor_all",
                    "地线型号":       "$.ground_main",
                    "光缆1型号":      "$.cables[0]",
                    "光缆2型号":      "$.cables[1]"
                },
                "prompt_template": (
                    "请从以下文本片段中抽取型号信息，仅输出 JSON：\n"
                    "{schema_json}\n"
                    "要求：\n"
                    "- 金属地线（JLB/JL…或“型号+型?+铝包钢绞线”表述）填入 ground_*；OPGW/ADSS 仅填入 cables；\n"
                    "- 若仅有 OPGW/ADSS 而无 JLB/JL，则 ground_main 置空，cables 取前两条；\n"
                    "- 若同时存在 JLB/JL 与 OPGW/ADSS，则 ground_main 取金属型号，OPGW/ADSS 进入 cables；\n"
                    "- 型号必须完整，不得截断或改写；未找到填空串或空数组。\n"
                    "候选（可参考）：\n{cands}\n"
                    "片段：<<<\n{window}\n>>>"
                ),
                "candidate_keys": ["conductor_candidates", "ground_candidates", "cable_candidates"]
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
