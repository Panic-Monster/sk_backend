from html import escape
from typing import Any, List, Dict, Iterable

def _fmt_cell(v: Any) -> str:
    """统一转成字符串；把整值浮点转成整数字符串；None -> 空串。"""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)

def _get(lst: Iterable[Any], idx: int, default: Any = "") -> Any:
    """安全取值：超界或不存在 -> default。"""
    try:
        return lst[idx]
    except Exception:
        return default

def build_stagger_table_html(data: Dict, save_path: str | None = None,
                             table_class: str = "special-table-wrapper",
                             border: int = 1) -> str:
    """
    根据 {headers, rows} 生成“错位表”HTML：
    - 每条数据生成两行（A/B）
      A行：档距=上一条档距，交叉跨越=上一条交叉跨越（首条为空）
      B行：档距=当前条档距，交叉跨越=当前条交叉跨越
    - 首行与末行档距为空；总行数=原始行数*2
    - 不造额外数据，不加入“张力场/牵引场”等行
    """
    headers: List[str] = list(data.get("headers") or [])
    rows: List[List[Any]] = list(data.get("rows") or [])

    # 列索引约定（与你的 JSON 顺序一致）
    COL_TOWER, COL_TYPE, COL_ANGLE, COL_SPAN, COL_CROSS = 0, 1, 2, 3, 4

    parts: List[str] = [f'<table border="{border}" class = "{escape(table_class)}">']

    # 表头
    if headers:
        parts.append("<tr>" + "".join(f"<td>{escape(_fmt_cell(h))}</td>" for h in headers) + "</tr>")

    n = len(rows)
    for i in range(n):
        cur = rows[i]
        prev = rows[i - 1] if i > 0 else None

        # 取当前/上一条的“档距/交叉跨越”
        prev_span  = _fmt_cell(_get(prev or [], COL_SPAN, "")) if i > 0 else ""
        prev_cross = _fmt_cell(_get(prev or [], COL_CROSS, "")) if i > 0 else ""
        cur_span   = _fmt_cell(_get(cur, COL_SPAN, ""))
        cur_cross  = _fmt_cell(_get(cur, COL_CROSS, ""))

        # 行A：当前塔 + 上一条的档距/交叉跨越
        row_a = [
            _fmt_cell(_get(cur, COL_TOWER, "")),
            _fmt_cell(_get(cur, COL_TYPE, "")),
            _fmt_cell(_get(cur, COL_ANGLE, "")),
            prev_span,
            prev_cross,
        ]
        parts.append("<tr>" + "".join(f"<td>{escape(x)}</td>" for x in row_a) + "</tr>")

        # 行B：当前塔 + 当前条的档距/交叉跨越
        row_b = [
            _fmt_cell(_get(cur, COL_TOWER, "")),
            _fmt_cell(_get(cur, COL_TYPE, "")),
            _fmt_cell(_get(cur, COL_ANGLE, "")),
            cur_span,
            cur_cross,
        ]
        parts.append("<tr>" + "".join(f"<td>{escape(x)}</td>" for x in row_b) + "</tr>")

    parts.append("</table>")
    html = "".join(parts)

    if save_path:
        with open(save_path, "w", encoding="utf-8") as f:
            f.write(html)

    return html


if __name__ == '__main__':
    data = {
        "headers": ["塔号", "杆塔型式及呼高", "转角度数", "档距(m)", "交叉跨越"],
        "rows": [
            ["N005", "750-PD22D-JC3-41", "左48°17′", 561.0, ""],
            ["N006", "750-PC22D-ZBC2-74", "", 628.0, ""],
            ["N007", "750-PC22D-ZBC2-72", "", 498.0, ""],
            ["N008", "750-PD22D-JC1-42", "右15°23′", "", ""]
        ]
    }
    html = build_stagger_table_html(data, save_path="output_tableT1.html")
    # 现在的 output_table.html 就是脚本的输入文件
    pass

























