# -*- coding: utf-8 -*-
import re, json
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Iterable

# ============ 基础：HTML -> grid ============
def html_table_to_grid(html: str) -> List[List[str]]:
    tables = re.findall(r"<table\b[^>]*>.*?</table>", html, re.S | re.I)
    if not tables:
        return []
    table_html = tables[0]
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, re.S | re.I)
    grid = []
    for row in rows:
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S | re.I)
        cleaned = [re.sub(r"<[^>]+>", "", c).replace("&nbsp;", "").strip() for c in cells]
        grid.append(cleaned)
    return grid

# ============ 表头别名（可传自定义覆盖/扩展） ============
DEFAULT_HEADER_ALIASES = {
    "名称": {"名称", "名 称", "项目", "品名", "内容", "部件", "物资名称", "设备名称", "职务/工种", "工种", "岗位", "职位", "名称/型号"},
    "规格": {"规格", "型号", "规格型号", "型号/规格"},
    "单位": {"单位"},
    "数量": {"数量", "数 量", "人数", "数量（人）", "人数(人)", "数量(个)"},
    "备注": {"备注", "说明", "用途", "职责", "工作内容", "备注/说明"},
}

def _norm(s: str) -> str:
    return re.sub(r"\s+|[：:，,；;、|/]", "", s or "")

def detect_header(
    grid: List[List[str]],
    header_aliases: Dict[str, Iterable[str]],
    header_row_index: Optional[int] = None,
    search_rows: int = 5,
) -> Tuple[int, Dict[str, int]]:
    """
    返回 (header_row_idx, col_index_map)
    - 自动在前 N 行里打分选“最像表头”的一行
    - 命中规则：cell 与别名集合“等值”或“包含关系”均算命中
    """
    if not grid:
        return -1, {}

    def score_row(row: List[str]) -> Tuple[int, Dict[str, int]]:
        hits, cmap = 0, {}
        for j, cell in enumerate(row):
            ncell = _norm(cell)
            for key, aliases in header_aliases.items():
                for a in aliases:
                    na = _norm(a)
                    if ncell == na or (na and na in ncell) or (ncell and ncell in na):
                        if key not in cmap:
                            cmap[key] = j
                            hits += 1
                        break
        return hits, cmap

    if header_row_index is not None:
        hits, cmap = score_row(grid[header_row_index])
        return header_row_index, cmap

    best = (-1, {}, -1)   # hits, cmap, row_idx
    for i in range(min(search_rows, len(grid))):
        hits, cmap = score_row(grid[i])
        if hits > best[0]:
            best = (hits, cmap, i)
    return best[2], best[1]

_PLACEHOLDER_RE = re.compile(r"\$\{.*?}")

def normalize_remark(remark: str, take_first_token: bool = True) -> str:
    r = (remark or "").strip()
    if not r:
        return ""
    if take_first_token:
        parts = re.split(r"[，,、;；。|\s]+", r)
        for p in parts:
            if p:
                return p.strip()
    return r

def build_key(name: str, disamb: str, col: str) -> str:
    dis = disamb if disamb else "NA"
    return f"{name}__{dis}__{col}"

def build_sidecar_map(
    grid: List[List[str]],
    col_map: Dict[str, int],
    include_cols: Tuple[str, ...] = ("规格", "数量"),
    disamb_cols: Tuple[str, ...] = ("备注", "规格"),  # 依次尝试用这些列做“行区分”
    remark_take_first_token: bool = True,
    skip_placeholder: bool = True,
) -> Dict[str, Dict[str, str]]:
    """
    将 grid 转为映射字典：
    {
      "<名称>__<备注|规格>__规格": {"row_label": "...", "col": "规格", "where_col": "备注", "where_value": "..."},
      ...
    }
    - include_cols：要输出哪些列（比如有的表只有 '数量'）
    - disamb_cols：优先用谁来区分同名多行（默认先备注、再规格）
    """
    res: Dict[str, Dict[str, str]] = {}
    if not grid or not col_map:
        return res

    header = grid[0]
    data_rows = grid[1:] if len(grid) > 1 else []

    def get(row: List[str], key: str) -> str:
        j = col_map.get(key, -1)
        return row[j] if (0 <= j < len(row)) else ""

    for row in data_rows:
        name = get(row, "名称")
        if not name:
            # 如果没识别到“名称”，尝试用第一列非纯数字/非空值作为 name（兜底）
            cand = next((c for c in row if c and not re.fullmatch(r"\d+(\.\d+)?", c)), "")
            if not cand:
                continue
            name = cand

        # 计算 disambiguator
        disamb = ""
        where_col, where_value = "", ""
        for dc in disamb_cols:
            if dc in col_map:
                val = get(row, dc)
                if val:
                    disamb = normalize_remark(val, remark_take_first_token) if dc == "备注" else val
                    where_col, where_value = dc, disamb
                    break

        for col in include_cols:
            val = get(row, col)
            if not val:
                continue
            if skip_placeholder and _PLACEHOLDER_RE.search(val):
                continue

            key = build_key(name, disamb, col)
            m = {"row_label": name, "col": col}
            if where_col and where_value:
                m["where_col"] = where_col
                m["where_value"] = where_value
            res[key] = m

    return res

def generate_map_for_html(
    html_path: Path,
    out_path: Optional[Path] = None,
    include_cols: Tuple[str, ...] = ("规格", "数量"),
    disamb_cols: Tuple[str, ...] = ("备注", "规格"),
    header_aliases: Optional[Dict[str, Iterable[str]]] = None,
    header_row_index: Optional[int] = None,
    remark_take_first_token: bool = True,
    search_rows: int = 5,
    force: bool = True,
) -> Path:
    """
    根据 HTML 生成 sidecar .map.json

    参数说明（重要）：
    - include_cols：要为哪些列生成映射（默认 '规格' 和 '数量'；像“职务/工种”这类表就传 ('数量',)）
    - disamb_cols：用于区分同名多行的“优先列”。默认先看“备注”，没有再看“规格”。也可传自定义元组，如 ('备注','用途','说明')。
    - header_aliases：表头别名集合，字典结构；会与内置别名合并。例如：
        {
          "名称": {"职务/工种", "岗位"},
          "数量": {"人数", "人数(人)"}
        }
    - header_row_index：表头确切行号（从 0 开始）；不传则会在前 search_rows 行自动探测命中最多的一行。
    - remark_take_first_token：备注很长时，只取第一个关键词做“行区分”，更稳定。
    - search_rows：自动探测表头时，最多往下看多少行。
    - force：若目标 .map.json 已存在，是否覆盖。
    """
    html = Path(html_path).read_text(encoding="utf-8")
    grid = html_table_to_grid(html)
    if not grid:
        raise ValueError(f"HTML 内未找到 <table>: {html_path}")

    # 合并别名
    aliases = {k: set(v) for k, v in DEFAULT_HEADER_ALIASES.items()}
    if header_aliases:
        for k, vs in header_aliases.items():
            aliases.setdefault(k, set()).update(vs)

    # 探测表头
    hdr_idx, col_map = detect_header(grid, aliases, header_row_index, search_rows)
    if hdr_idx > 0:
        grid = grid[hdr_idx:]  # 切掉表头行上面的内容

    mapping = build_sidecar_map(
        grid,
        col_map,
        include_cols=include_cols,
        disamb_cols=disamb_cols,
        remark_take_first_token=remark_take_first_token,
    )

    if not mapping:
        raise ValueError(f"未生成任何映射：{html_path}\ncol_map={col_map}")

    if out_path is None:
        out_path = Path(html_path).with_suffix(".map.json")

    if (not force) and out_path.exists():
        return out_path

    out_path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path

# 根据html生成侧边映射文件
if __name__ == '__main__':
    # 示例：跨输电线
    # out = generate_map_for_html(
    #     Path(r"施工人员配置计划表_直流线路.html"),
    #     include_cols=("数量",),  # 只有“数量”要映射
    #     disamb_cols=("职务/工种",),  # 同名多行时优先按备注区分
    #     header_aliases={  # 扩展/覆盖别名
    #         "职务/工种": {"职务/工种", "岗位", "工种"},
    #         "数量": {"人数", "人数(人)"},
    #         "备注": {"备注", "说明", "职责"}
    #     },
    #     search_rows=5,  # 自动探测表头，前5行内
    #     force=True
    # )
    # print("写入：", out)

    # out = generate_map_for_html(
    #     Path(r"施工工器具配置计划表_档距在300米～400米.html"),
    #     include_cols=("规格", "数量"),
    #     disamb_cols=("备注", "规格"),  # 先备注再规格
    #     # header_aliases 可以不传（默认别名已覆盖：名称/规格/单位/数量/备注）
    #     force=True
    # )
    # print(f"写入: {out}")

    out = generate_map_for_html(
        Path(r"../../static/tables/跨输电线/施工工器具配置计划表_档距在300米～400米.html"),
        include_cols=("规格", "数量"),
        disamb_cols=("备注", "规格"),  # 先备注再规格
        # header_aliases 可以不传（默认别名已覆盖：名称/规格/单位/数量/备注）
        force=True
    )
    print(f"写入: {out}")

    pass

















