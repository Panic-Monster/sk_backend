# -*- coding: utf-8 -*-
"""
content_matcher.py
通用内容匹配与评分工具（无外部配置）：
- get_text_preview: 从 file_info 抽“内容预览”（优先 content，兜底解 docx 的 word/document.xml）
- score_text: 正向/负向规则打分（覆盖率 - 负向扣分）
- match_score: 旧版综合评分（文件名 + 内容），保留向后兼容
- match_score_v2: 新版综合评分（支持黑名单 + 结构信号分 + 权重可调）

用法（插件侧）：
    from app.utils.content_matcher import match_score_v2

    score, reason = match_score_v2(
        file_info,
        include=[...默认...]+[...插件专属...],
        exclude=[...默认负向...]+[...插件负向...],
        name_patterns=[...文件名命中规则...],
        blacklist_names=[...文件名黑名单...],
        blacklist_content=[...内容黑名单...],
        struct_patterns={  },
        struct_cap_total=8,   # 结构信号满分阈值（命中数达到该值即视为1.0）
        max_chars=8000,
        name_weight=0.4,
        content_weight=0.6,
        struct_weight=0.0,    # 不需要结构分时设 0
        neg_penalty=0.2,
    )
"""
import io
import re
import zipfile
from typing import Iterable, List, Tuple, Optional, Union, Dict


# ------------ 基础：抽取预览文本（最多 max_chars 个字符） ------------
def get_text_preview(file_info: dict, max_chars: int = 8000) -> str:
    """优先用 file_info['content']；否则从 .docx 的 word/document.xml 解压出纯文本。"""
    text = (file_info.get("content") or "")
    if text:
        return text[:max_chars]

    local_path = file_info.get("local_path") or file_info.get("path") or ""
    raw = file_info.get("rawBytes")

    xml_bytes: Optional[bytes] = None
    try:
        if local_path and str(local_path).lower().endswith(".docx"):
            with zipfile.ZipFile(local_path) as zf:
                xml_bytes = zf.read("word/document.xml")
        elif raw:
            buf = raw.get("bytes") if isinstance(raw, dict) else raw
            if isinstance(buf, (bytes, bytearray)):
                with zipfile.ZipFile(io.BytesIO(buf)) as zf:
                    xml_bytes = zf.read("word/document.xml")
    except Exception:
        return ""

    if not xml_bytes:
        return ""

    s = xml_bytes.decode("utf-8", errors="ignore")
    # 尽量保留段落/换行语义
    s = re.sub(r"</w:p>", "\n", s, flags=re.I)
    s = re.sub(r"<w:tab/>", "    ", s, flags=re.I)
    s = re.sub(r"<br[^>]*?>", "\n", s, flags=re.I)
    # 去标签与多余空白
    s = re.sub(r"<[^>]+?>", "", s)
    s = re.sub(r"[ \t\u00A0]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s[:max_chars].strip()


# ------------ 工具：编译正则 ------------
def _compile(
    patterns: Optional[Iterable[Union[str, re.Pattern]]],
    flags: int = re.I | re.S
) -> List[re.Pattern]:
    out: List[re.Pattern] = []
    if not patterns:
        return out
    for p in patterns:
        out.append(p if isinstance(p, re.Pattern) else re.compile(str(p), flags))
    return out


def _compile_struct_patterns(
    struct_patterns: Optional[Dict[str, Union[str, re.Pattern, Iterable[Union[str, re.Pattern]]]]],
    flags: int = re.I | re.S
) -> Dict[str, List[re.Pattern]]:
    """
    将 {"key": regex or [regex,...]} 统一编译成 {"key": [Pattern,...]}
    """
    compiled: Dict[str, List[re.Pattern]] = {}
    if not struct_patterns:
        return compiled
    for key, val in struct_patterns.items():
        if isinstance(val, (str, re.Pattern)):
            compiled[key] = _compile([val], flags)
        else:
            compiled[key] = _compile(val, flags)
    return compiled


# ------------ 主逻辑：根据文本命中率打分 ------------
def score_text(
    text: str,
    include: Optional[Iterable[Union[str, re.Pattern]]] = None,
    exclude: Optional[Iterable[Union[str, re.Pattern]]] = None,
    *,
    neg_penalty: float = 0.2,
    flags: int = re.I | re.S
) -> Tuple[float, str]:
    """
    返回 (score, detail)：
      - score ∈ [0,1]：命中覆盖率 - 负向扣分
      - detail：命中明细（pos/neg），便于日志/调试
    """
    pos = _compile(include, flags)
    neg = _compile(exclude, flags)

    if not text:
        return 0.0, "empty_text"

    pos_hits = sum(1 for r in pos if r.search(text))
    neg_hits = sum(1 for r in neg if r.search(text))

    base = pos_hits / max(len(pos), 1) if pos else 0.0
    score = max(0.0, min(1.0, base - neg_penalty * neg_hits))
    detail = f"pos={pos_hits}/{len(pos)}, neg={neg_hits}"
    return score, detail


def _struct_score(
    text: str,
    struct_patterns: Optional[Dict[str, Union[str, re.Pattern, Iterable[Union[str, re.Pattern]]]]] = None,
    *,
    struct_cap_total: int = 8,
    flags: int = re.I | re.S
) -> Tuple[float, str]:
    """
    简单的“结构信号”评分：
      - 为每个 key 的模式统计命中次数（对每个 key 取并集计数，不做去重），
      - 总命中数 / struct_cap_total → [0,1]（达到阈值即 1.0）
    """
    if not text or not struct_patterns or struct_cap_total <= 0:
        return 0.0, "disabled"

    comp = _compile_struct_patterns(struct_patterns, flags)
    total_hits = 0
    parts: List[str] = []
    for key, regs in comp.items():
        n = 0
        for r in regs:
            n += len(r.findall(text))
        total_hits += n
        parts.append(f"{key}={n}")

    score = min(1.0, total_hits / float(struct_cap_total))
    return score, " | ".join(parts)


def _blacklisted(
    file_info: dict,
    text_preview: str,
    blacklist_names: Optional[Iterable[Union[str, re.Pattern]]] = None,
    blacklist_content: Optional[Iterable[Union[str, re.Pattern]]] = None,
    *,
    flags: int = re.I | re.S
) -> Tuple[bool, str]:
    name = (file_info.get("displayName") or file_info.get("name") or "")
    for p in _compile(blacklist_names, flags):
        if p.search(name):
            return True, f"blacklist_name:{p.pattern}"
    for p in _compile(blacklist_content, flags):
        if p.search(text_preview):
            return True, f"blacklist_content:{p.pattern}"
    return False, ""


# ------------ 便捷：文件名 + 内容综合评分（旧版，保留兼容） ------------
def match_score(
    file_info: dict,
    *,
    include: Optional[Iterable[Union[str, re.Pattern]]] = None,
    exclude: Optional[Iterable[Union[str, re.Pattern]]] = None,
    name_patterns: Optional[Iterable[Union[str, re.Pattern]]] = None,
    max_chars: int = 8000,
    name_weight: float = 0.4,
    content_weight: float = 0.6,
    flags: int = re.I | re.S
) -> Tuple[float, str]:
    """
    旧版：不含黑名单/结构分。推荐使用 match_score_v2。
    """
    name = (file_info.get("displayName") or file_info.get("name") or "")
    name_hit = 0.0
    if name_patterns:
        name_re = _compile(name_patterns, flags)
        name_hit = 1.0 if any(r.search(name) for r in name_re) else 0.0

    text = get_text_preview(file_info, max_chars=max_chars)
    cont_hit, detail = score_text(text, include, exclude, flags=flags)

    score = name_weight * name_hit + content_weight * cont_hit
    return score, f"name={name_hit:.2f}, content={cont_hit:.2f}, {detail}"


# ------------ 新版：黑名单 + 结构分 + 权重可调 ------------
def match_score_v2(
    file_info: dict,
    *,
    include: Optional[Iterable[Union[str, re.Pattern]]] = None,
    exclude: Optional[Iterable[Union[str, re.Pattern]]] = None,
    name_patterns: Optional[Iterable[Union[str, re.Pattern]]] = None,
    blacklist_names: Optional[Iterable[Union[str, re.Pattern]]] = None,
    blacklist_content: Optional[Iterable[Union[str, re.Pattern]]] = None,
    struct_patterns: Optional[Dict[str, Union[str, re.Pattern, Iterable[Union[str, re.Pattern]]]]] = None,
    struct_cap_total: int = 8,
    max_chars: int = 8000,
    name_weight: float = 0.35,
    content_weight: float = 0.55,
    struct_weight: float = 0.10,
    neg_penalty: float = 0.2,
    flags: int = re.I | re.S,
    short_circuit_blacklist: bool = True
) -> Tuple[float, str]:
    """
    综合评分（优化版）：
      * 当 include/exclude/blacklist_content/struct_patterns 均为空时，不读取正文内容，只按文件名打分。
      * 先判文件名黑名单，再在需要内容时判正文黑名单。
    """
    name = (file_info.get("displayName") or file_info.get("name") or "")

    # 1) 文件名匹配 / 文件名黑名单
    name_hit = 0.0
    if name_patterns:
        name_re = _compile(name_patterns, flags)
        name_hit = 1.0 if any(r.search(name) for r in name_re) else 0.0

    # 文件名黑名单优先短路
    if blacklist_names:
        for p in _compile(blacklist_names, flags):
            if p.search(name):
                return 0.0, f"blacklist_name:{p.pattern}"

    # 2) 是否需要内容
    needs_content = any([
        include and len(list(include)) > 0,
        exclude and len(list(exclude)) > 0,
        blacklist_content and len(list(blacklist_content)) > 0,
        struct_patterns and len(dict(struct_patterns)) > 0,
    ])

    if not needs_content:
        # 纯文件名评分
        score = max(0.0, min(1.0, name_weight * name_hit))
        reason = f"name={name_hit:.2f}, content=skipped, struct=skipped"
        return score, reason

    # 3) 读取内容预览
    text = get_text_preview(file_info, max_chars=max_chars)

    # 正文黑名单（仅当需要内容时才检查）
    if blacklist_content:
        banned, why = _blacklisted(file_info, text, blacklist_names=None, blacklist_content=blacklist_content, flags=flags)
        if banned and short_circuit_blacklist:
            return 0.0, why

    # 4) 内容正/负向分
    text_score, text_detail = score_text(text, include, exclude, neg_penalty=neg_penalty, flags=flags)

    # 5) 结构信号分
    struct_score, struct_detail = _struct_score(text, struct_patterns, struct_cap_total=struct_cap_total, flags=flags)

    # 6) 综合
    score = (name_weight * name_hit) + (content_weight * text_score) + (struct_weight * struct_score)
    score = max(0.0, min(1.0, score))
    reason = (
        f"name={name_hit:.2f}, text={text_score:.2f}({text_detail}), "
        f"struct={struct_score:.2f}({struct_detail})"
    )
    return score, reason
