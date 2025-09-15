# -*- coding: utf-8 -*-
"""
项目部成立文件 提取器 v1（增强版：带 _工程名称）
- 表格优先、正文兜底
- 输出：六个字段 + "项目部成立文件"(空，为插件阶段塞 HTML) + "_工程名称"（用于变更匹配）
"""
from __future__ import annotations

import json
import re
from typing import List

from docx import Document

PARAMS = [
    "施工项目经理姓名",
    "施工项目总工姓名",
    "施工项目安全员姓名",
    "施工项目技术员姓名",
    "施工项目协调员姓名",
    "施工项目材料员姓名",
    "施工项目造价员姓名",
    "施工项目质检员姓名"
]

# ---------- 基础工具 ----------
def norm(s: str) -> str:
    if not isinstance(s, str): return ""
    s = s.replace("：", "：").replace(":", "：")
    s = s.replace("—", "-").replace("－", "-").replace("–", "-").replace("～", "~")
    s = re.sub(r"[\u00A0\t ]+", " ", s)
    return s.strip()

def simp(s: str) -> str:
    return re.sub(r"\s+", "", norm(s)).replace("：", "").replace(":", "")

def read_docx_to_lines_and_tables(doc_path: str) -> tuple[list[str], list[list[list[str]]]]:
    doc = Document(doc_path)
    lines: List[str] = []
    tables: List[List[List[str]]] = []
    for p in doc.paragraphs:
        t = p.text.strip()
        if t: lines.append(norm(t))
    for tb in doc.tables:
        grid = []
        for row in tb.rows:
            row_vals = []
            for cell in row.cells:
                txt = "\n".join(norm(p.text) for p in cell.paragraphs if p.text.strip())
                row_vals.append(txt)
                if txt: lines.append(txt)
            grid.append(row_vals)
        tables.append(grid)
    return lines, tables

def cell_right_value_merge_aware(tables: List[List[List[str]]], label_patterns: list[str]) -> str | None:
    labels = [re.compile(p) for p in label_patterns]
    for grid in tables:
        R = len(grid)
        for r_idx, row in enumerate(grid):
            for c_idx, val in enumerate(row):
                if not val: continue
                sv = simp(val)
                if any(pat.search(sv) for pat in labels):
                    # 向右
                    for k in range(c_idx + 1, len(row)):
                        v = row[k]
                        if v and simp(v) != sv:
                            return v
                    # 竖合并向下
                    for rr in range(r_idx + 1, R):
                        v = grid[rr][c_idx] if c_idx < len(grid[rr]) else ""
                        if v and simp(v) != sv:
                            return v
    return None

# ---------- 姓名归一 ----------
NAME_SEP = re.compile(r"[、，,；;／/和与及\|\s]+")
ONLY_CJK = re.compile(r"[\u4e00-\u9fff]{2,}")
TRAIL = re.compile(r"[。\s;；,，]+$")
PAREN = re.compile(r"[（(][^）)]+[）)]")
def normalize_names(raw: str) -> str:
    if not raw: return ""
    t = TRAIL.sub("", raw.strip())
    t = PAREN.sub("", t)
    parts = [p.strip() for p in NAME_SEP.split(t) if p.strip()]
    names = [p for p in parts if ONLY_CJK.fullmatch(p)]
    seen, uniq = set(), []
    for n in names:
        if n not in seen:
            seen.add(n); uniq.append(n)
    return "、".join(uniq)

def preclean_text(text: str) -> str:
    if not text: return ""
    t = text.replace(":", "：").replace("\r\n", "\n").replace("\r", "\n")
    return t

# ---------- 正则规则 ----------
EXPR_TEXT = {
    "施工项目经理姓名": re.compile(r"(?:施工经理|项目经理)\s*[：]\s*([^\n\r]+)"),
    "施工项目总工姓名": re.compile(r"(?:施工项目总工|项目总工|总工)\s*[：]\s*([^\n\r]+)"),
    "施工项目安全员姓名": re.compile(r"(?:项目部安全员|项目安全员|安全员)\s*[：]\s*([^\n\r]+)"),
    "施工项目技术员姓名": re.compile(r"(?:项目部技术员|项目技术员(?:兼[^\n\r：]+)?|技术员)\s*[：]\s*([^\n\r]+)"),
    "施工项目协调员姓名": re.compile(r"(?:施工协调员|协调员|项目政策协调)\s*[：]\s*([^\n\r]+)"),
    "施工项目材料员姓名": re.compile(r"(?:项目部材料员|材料员|材料工器具)\s*[：]\s*([^\n\r]+)"),
    "施工项目造价员姓名": re.compile(r"(?:项目部造价员|造价员)\s*[：]\s*([^\n\r]+)"),
    "施工项目质检员姓名": re.compile(r"(?:项目部质检员|质检员)\s*[：]\s*([^\n\r]+)"),
}

TABLE_LABELS = {
    "施工项目经理姓名": [r"^(?:施工经理|项目经理)$"],
    "施工项目总工姓名": [r"^(?:施工项目总工|项目总工|总工)$"],
    "施工项目安全员姓名": [r"^(?:项目部安全员|项目安全员|安全员)$"],
    "施工项目技术员姓名": [r"^(?:项目部技术员|项目技术员|技术员)$"],
    "施工项目协调员姓名": [r"^(?:施工协调员|协调员|项目政策协调)$"],
    "施工项目材料员姓名": [r"^(?:项目部材料员|材料员|材料工器具)$"],
    "施工项目造价员姓名": [r"^(?:项目部造价员|造价员)$"],
    "施工项目质检员姓名": [r"^(?:项目部质检员|质检员)$"],
}

# 成立/变更常见标题内抽“工程名称”
CJK = r"[\u4e00-\u9fff]"
def _tidy_project_name(raw: str) -> str:
    """
    把“被空格/换行拆开的中文单字”连回去，保留应当存在的空格（如地名间、数字与单位之间）。
    例：'输 电 线 路 工 程' -> '输电线路工程'；'330 千 伏' -> '330 千伏'
    """
    s = re.sub(r"\s+", " ", (raw or "").strip())
    toks = s.split(" ")

    def is_single_cjk(tok: str) -> bool:
        return len(tok) == 1 and re.fullmatch(CJK, tok) is not None

    merged, i = [], 0
    while i < len(toks):
        if is_single_cjk(toks[i]):
            j, buf = i, []
            while j < len(toks) and is_single_cjk(toks[j]):
                buf.append(toks[j]); j += 1
            merged.append("".join(buf))  # 连成“线路工程”“输变电”等
            i = j
        else:
            merged.append(toks[i]); i += 1
    return " ".join(t for t in merged if t)

def _extract_project_name(text: str) -> str:
    """
    成立/变更通用：允许跨行、任意空白/符号，兼容“(甘X标)”“±800kV”等。
    命中样例：
      - …关于成立 白银-天都山第三回750千伏线路工程 (甘肃段)输电线路工程 施工项目部的通知
      - …关于 成立 甘肃平凉大秦 330 千伏输变电工程输电 线路工程 施工项目部 的 通知
      - …关于成立 甘肃~浙江±800千伏特高压直流 输电工程线路工程(甘2标) 施工项目部 的通知
    """
    if not text:
        return ""

    # 1) 主口径：关于 成立 <工程名> (施工)?项目部 的 通知
    m = re.search(
        r"关于\s*成立\s*(?P<name>.+?)\s*(?:施工)?项目部\s*的\s*通知",
        text,
        flags=re.S
    )
    if not m:
        # 2) 兜底：关于 启用 <工程名> 项目部公章 的 通知
        m = re.search(
            r"关于\s*启用\s*(?P<name>.+?)\s*项目部公章\s*的\s*通知",
            text,
            flags=re.S
        )
    if not m:
        return ""

    name = m.group("name")
    # 清理非常见分隔符，统一空白
    name = name.replace("~", " ").replace("～", " ").replace("—", "-").replace("－", "-")
    name = _tidy_project_name(name)

    # 适度规范：把重复空格压成一个，去首尾空格
    name = re.sub(r"\s{2,}", " ", name).strip()
    return name

def extract(doc_path: str) -> dict:
    lines, tables = read_docx_to_lines_and_tables(doc_path)
    text = preclean_text("\n".join(lines))
    out = {k: "" for k in PARAMS}
    # 表格优先
    for key, pats in TABLE_LABELS.items():
        v = cell_right_value_merge_aware(tables, pats)
        if v: out[key] = normalize_names(v)
    # 正文兜底
    for key, pat in EXPR_TEXT.items():
        if not out.get(key):
            m = pat.search(text)
            if m: out[key] = normalize_names(m.group(1))
    # # HTML 占位（插件阶段写入）
    # out["项目部成立文件"] = ""
    # # 工程名（仅用于内部合并，不放 PARAMS）
    out["_工程名称"] = _extract_project_name(text)
    return out


if __name__ == '__main__':
    path = r"E:\company\code\sk_backend\app\static\新版跨输电线路\项目部成立文件\甘送人资〔2024〕186号(盖章)成立文件.docx"
    print(json.dumps(extract(path),ensure_ascii=False, indent=2))
    # 测试文件读取
    samples = [
        "甘肃送变电工程有限公司关于成立 白银-天都山第三回750千伏线路工程 (甘肃段)输电线路工程施工项目部的通知",
        "甘肃送变电工程有限公司关于\n成立甘肃平凉大秦 330 千伏输变电工程输电\n线路工程施工项目部的通知",
        "国网黑龙江省送变电工程有限公司\n关于成立甘肃~浙江±800千伏特高压直流\n输电工程线路工程(甘2标)施工项目部\n的通知",
    ]
    for s in samples:
        print(_extract_project_name(s))

    pass