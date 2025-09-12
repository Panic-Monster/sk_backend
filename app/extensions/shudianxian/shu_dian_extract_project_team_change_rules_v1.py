# -*- coding: utf-8 -*-
"""
变更文件（项目管理人员变更）规则提取 v1
- 输入：.docx 本地路径
- 输出：dict（只填有变更的字段，未变更项为空字符串），并带上工程名称/文号/发文日期便于合并
"""

from __future__ import annotations

import json
import re, io
from typing import List, Dict, Union
from docx import Document

# 目标字段（与你现有六个字段一致）
TARGET_FIELDS = [
    "施工项目经理姓名",
    "施工项目总工姓名",
    "施工项目安全员姓名",
    "施工项目技术员姓名",
    "施工项目协调员姓名",
    "施工项目材料员姓名",
]

# 角色同义 → 目标字段
ROLE_MAP = {
    # 常见
    "项目经理": "施工项目经理姓名",
    "施工经理": "施工项目经理姓名",
    "项目总工": "施工项目总工姓名",
    "总工":     "施工项目总工姓名",
    "项目安全员": "施工项目安全员姓名",
    "安全员":     "施工项目安全员姓名",
    "项目技术员": "施工项目技术员姓名",
    "技术员":     "施工项目技术员姓名",
    "项目政策协调": "施工项目协调员姓名",
    "施工协调员":   "施工项目协调员姓名",
    "协调员":       "施工项目协调员姓名",
    "材料员":       "施工项目材料员姓名",
    "项目部材料员": "施工项目材料员姓名",
    "材料工器具":   "施工项目材料员姓名",  # 变更文件常见写法

    # 额外岗位（非六个目标，若你以后要用可外扩）
    "项目质检员": None,
    "信息资料员": None,
}

NAME_SEP = re.compile(r"[、，,；;／/和与及\|\s]+")
ONLY_CJK = re.compile(r"[\u4e00-\u9fff]{2,}")
TRAILING = re.compile(r"[。\s;；,，]+$")
PAREN = re.compile(r"[（(][^）)]+[）)]")

def _normalize_names(raw: str) -> str:
    if not raw: return ""
    t = raw.strip()
    t = TRAILING.sub("", t)
    t = PAREN.sub("", t)
    parts = [p.strip() for p in NAME_SEP.split(t) if p.strip()]
    names = [p for p in parts if ONLY_CJK.fullmatch(p)]
    # 去重保序
    seen, uniq = set(), []
    for n in names:
        if n not in seen:
            seen.add(n); uniq.append(n)
    return "、".join(uniq)

def _preclean_text(s: str) -> str:
    if not s: return ""
    s = s.replace(":", "：")
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    # 压缩多空白
    s = re.sub(r"[ \t\u00A0]+", " ", s)
    return s

def _read_docx_text(path: str) -> List[str]:
    doc = Document(path)
    lines: List[str] = []
    for p in doc.paragraphs:
        t = p.text.strip()
        if t: lines.append(t)
    for tb in doc.tables:
        for row in tb.rows:
            row_txt = []
            for cell in row.cells:
                ct = " ".join([x.text.strip() for x in cell.paragraphs if x.text.strip()])
                if ct: row_txt.append(ct)
            if row_txt: lines.append("  ".join(row_txt))
    return lines

CJK = r"[\u4e00-\u9fff]"

def _tidy_project_name(raw: str) -> str:
    """
    把“被空格/换行拆开的中文单字”连回去，但保留应当存在的空格（如：地名之间、数字与单位之间）。
    规则：把连续的“单个中文字符 token”合并为一个词；其余 token 之间保留 1 个空格。
    例：
      '甘肃平凉 大秦 330 千伏 输 变 电 工 程 输 电 线 路 工 程'
      -> '甘肃平凉 大秦 330 千伏 输变电工程 输电线路工程'
    """
    s = re.sub(r"\s+", " ", raw.strip())  # 先把所有空白压成 1 个空格
    tokens = s.split(" ")

    def is_single_cjk(tok: str) -> bool:
        return len(tok) == 1 and re.fullmatch(CJK, tok) is not None

    merged = []
    i = 0
    while i < len(tokens):
        if is_single_cjk(tokens[i]):
            j = i
            buf = []
            while j < len(tokens) and is_single_cjk(tokens[j]):
                buf.append(tokens[j])
                j += 1
            merged.append("".join(buf))  # 连成一个词
            i = j
        else:
            merged.append(tokens[i])
            i += 1

    return " ".join([t for t in merged if t])

def _extract_project_name(full_text: str) -> str:
    """
    允许跨行 + 宽松空白的工程名抓取：
      关于变更  <工程名>  项目管理人员的通知
    """
    # 用 DOTALL 跨行抓取
    m = re.search(r"关于变更\s*(.*?)\s*项目管理人员的通知", full_text, flags=re.S)
    if not m:
        return ""

    name = m.group(1)
    # 先做一次“非中文之间保留空格、中文单字序列合并”的整理
    name = _tidy_project_name(name)

    # （可选）做一些常见词的小修正
    # name = name.replace("输 变 电", "输变电")  # 如果你希望强制合并这类词，可保留

    return name

def _extract_doc_no(full_text: str) -> str:
    # 例：甘送人资〔2024〕188号
    m = re.search(r"[^\n\r]{0,12}〔\s*\d{4}\s*〕\s*\d{1,4}\s*号", full_text)
    return m.group(0).strip() if m else ""

def _extract_issue_date(full_text: str) -> str:
    # 例：2024 年 6 月 21 日
    cand = re.findall(r"\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日", full_text)
    return cand[-1].replace(" ", "") if cand else ""

def extract_changes(path: str) -> Dict[str, str]:
    """
    仅返回“变更到的新人员”：
      - 命中的字段填新值（多人用“、”）
      - 未出现的目标字段返回空字符串
      - 并附带 工程名称/文号/发文日期 字段，便于匹配与排序
    """
    lines = _read_docx_text(path)
    text = _preclean_text("\n".join(lines))

    result = {k: "" for k in TARGET_FIELDS}
    # 元信息
    result["_工程名称"] = _extract_project_name(text)
    result["_文号"] = _extract_doc_no(text)
    result["_发文日期"] = _extract_issue_date(text)

    # 逐行找“岗位：姓名”
    for ln in text.split("\n"):
        m = re.search(r"^([^\s：:]{2,12})\s*[：]\s*(.+)$", ln.strip())
        if not m: continue
        role, val = m.group(1), m.group(2)
        role = role.replace("项目部", "").strip()  # 宽松匹配
        target = ROLE_MAP.get(role)
        if target:
            result[target] = _normalize_names(val)

    print(f"变更文件信息：{json.dumps(result,ensure_ascii=False, indent=4)}")
    return result

if __name__ == '__main__':
    path = r"E:\company\code\sk_backend\app\static\新版跨输电线路\项目部成立文件\甘送人资〔2024〕188号(盖章)变更文件.docx"
    print(json.dumps(extract_changes(path),ensure_ascii=False, indent=2))


    pass

























