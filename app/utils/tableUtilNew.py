import ast

def get_missing_vars(expr_str, context={}):
    # 构建 AST
    try:
        node = ast.parse(expr_str, mode='eval')
    except SyntaxError as e:
        raise ValueError(f"Invalid expression syntax: {e}")

    class VariableVisitor(ast.NodeVisitor):
        def __init__(self):
            self.variables = set()

        def visit_Name(self, node):
            self.variables.add(node.id)

    visitor = VariableVisitor()
    visitor.visit(node)

    # 返回不在 context 中的变量
    res = [var for var in visitor.variables if var not in context]
    res.sort()
    return res

def safe_replace_eval(content: str, data=None, missing_vars: list | None = None):
    if data is None:
        data = {}
    def safe_eval_match(match):
        expr = match.group(1)
        if isinstance(missing_vars, list):
            vars = get_missing_vars(expr)
            if vars:
                for a in vars:
                    if a not in missing_vars:
                        missing_vars.append(a)
                return match.group(0)
        try:
            res = str(eval(expr, data, {}))
            return res
        except Exception as e:
            # err_str = f"${{{expr}}} [Error: {str(e)}]"
            print('[safe_replace_eval] =', e)
            return match.group(0)

    res = re.sub(r'\$\{(.*?)}', safe_eval_match, content)
    return res


# ========= 渲染与抽取 =========
import re, json
from pathlib import Path

_EXPR = re.compile(r"\$\{(.*?)}")

def _tables_dir(scheme_type: str | None):
    base = Path(__file__).resolve().parents[1]  # → app
    return base / "static" / "tables" / (scheme_type or "跨输电线")


def _load_sidecar_map(tpl_path: Path) -> dict:
    mp = tpl_path.with_suffix(".map.json")
    if mp.exists():
        try:
            return json.loads(mp.read_text(encoding="utf-8"))
        except Exception as e:
            print("[table-map] 解析失败:", mp, e)
    return {}

def _collect_from_placeholders(html: str, ctx: dict) -> dict:
    """收集 ${...} 的求值结果 -> {表达式: 值}，不替换，仅采集"""
    out = {}
    def _visit(m):
        expr = m.group(1).strip()
        try:
            out[expr] = eval(expr, {}, ctx)
        except Exception:
            pass
        return m.group(0)
    _ = _EXPR.sub(_visit, html)
    return out

def _html_table2grid(html: str) -> list[list[str]]:
    tables = re.findall(r"<table\b[^>]*>.*?</table>", html, re.S|re.I)
    if not tables: return []
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tables[0], re.S|re.I)
    grid = []
    for row in rows:
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S|re.I)
        cleaned = [re.sub(r"<[^>]+>", "", c).replace("&nbsp;", "").strip() for c in cells]
        grid.append(cleaned)
    return grid

def _collect_from_static(html: str, side_map: dict) -> dict:
    """
    纯静态抽取，支持 where 过滤：
    { "键名": {"row_label":"名称", "col":"规格|数量", "where_col":"备注", "where_value":"承载索"} }
    """
    if not side_map: return {}
    grid = _html_table2grid(html)
    if not grid: return {}
    header = grid[0]

    def _col_idx(col_name: str) -> int:
        try: return header.index(col_name)
        except ValueError: return -1

    out = {}
    for key, rule in side_map.items():
        rl, col = rule.get("row_label"), rule.get("col")
        wc, wv = rule.get("where_col"), rule.get("where_value")
        if not rl or not col:
            continue
        ci = _col_idx(col)
        if ci == -1:
            print(f"Warning: Column '{col}' not found in header.")
            continue

        # 按 where 过滤找到目标行
        candidates = [r for r in grid[1:] if (len(r) > 0 and r[0] == rl) or (len(r) > 1 and r[1] == rl)]
        if wc and wv and wc in header:
            wci = _col_idx(wc)
            candidates = [r for r in candidates if wci < len(r) and wv in r[wci]]

        if not candidates:
            continue
        row = candidates[0]
        out[key] = row[ci] if ci < len(row) else ""
    return out

def render_table(name: str, version, ctx: dict, scheme_type: str | None = None) -> str:
    """
    version 可以是参数名（如 '工器具选择'）或直接传中文版本名（如 '档距在200米及以下'）
    - 渲染占位符
    - 抽取静态值（按 .map.json）
    - 把抽取结果写入 ctx['_table_vals'][name]
    """
    selected = ctx[version] if (isinstance(version, str) and version in ctx) else version
    selected = ("" if selected is None else str(selected)).strip()
    if not selected:
        raise ValueError(f"[render_table] 未提供版本选择；表：{name}")

    base = _tables_dir(scheme_type)
    tpl_path = base / f"{name}_{selected}.html"
    if not tpl_path.exists():
        cands = sorted(p.name for p in base.glob(f"{name}_*.html"))
        raise FileNotFoundError(f"找不到：{tpl_path}\n可用版本：\n  " + "\n  ".join(cands or ["<无>"]))

    html = tpl_path.read_text(encoding="utf-8")

    #  获取占位符的值 # ${...}
    vals1 = _collect_from_placeholders(html, ctx)
    # 获取静态的HTML的值 sidecar 静态
    vals2 = _collect_from_static(html, _load_sidecar_map(tpl_path))
    table_vals = {**vals2, **vals1}  # 占位符优先

    # 写回
    ctx.setdefault("_table_vals", {}).setdefault(name, {}).update(table_vals)
    # _value_t1 =  from_table('施工工器具配置计划表', '临时横梁__根据临时横梁长度确定数量（4m）__规格', ctx)
    # print(_value_t1)
    #
    # print(pick(from_table('施工工器具配置计划表', '迪尼玛绳__牵网绳__规格', ctx), 'left'))
    #
    # print(num(pick(from_table('施工工器具配置计划表', '迪尼玛绳__牵网绳__规格', ctx), 'len_num')))
    #
    # print(from_table('施工工器具配置计划表', '眼镜滑车__10T__规格', ctx))
    #
    # print(from_table('施工工器具配置计划表', '迪尼玛绳__牵网绳__数量', ctx))
    #
    # print(from_table('施工工器具配置计划表', '合计__合计__数量', ctx))
    #
    # _value_t2 = from_table('施工工器具配置计划表', '迪尼玛绳__承载索__规格', ctx)
    # print(fmt_pick(_value_t2, 'phi'))

    _value_t3 = from_table('施工工器具配置计划表', '地锚__承载索锚固及机动绞磨锚固__规格', ctx)
    print(num(_value_t3))
    # 渲染
    return safe_replace_eval(html, ctx)

# ========= 取值 =========

def from_table(table_name: str, key: str, ctx: dict, default=None):
    """精确键读取"""
    return ctx.get("_table_vals", {}).get(table_name, {}).get(key, default)

def from_table_q(table_name: str, row: str, col: str, ctx: dict, where: dict | None = None, default=None):
    """
    条件查询式读取：
    from_table_q('表8施工工器具配置计划表', row='迪尼玛绳', col='规格', where={'备注':'拉网绳'}, ctx=context)
    """
    grid = ctx.get("_table_grids", {}).get(table_name)
    # 如果你希望 from_table_q 也能用，render_table 里可以把 _html_table2grid(html) 存到 ctx['_table_grids'][name]
    if not grid:
        return default
    header = grid[0]
    def _idx(n):
        try: return header.index(n)
        except ValueError: return -1
    ri = [r for r in grid[1:] if (len(r)>0 and r[0]==row) or (len(r)>1 and r[1]==row)]
    if where:
        for k, v in where.items():
            ci = _idx(k)
            ri = [r for r in ri if ci < len(r) and v in r[ci]]
    if not ri:
        return default
    ci = _idx(col)
    if ci == -1:
        return default
    return ri[0][ci] if ci < len(ri[0]) else default

# ========= 规格解析工具 =========
# 目的：支持 "Φ14×600米" 这类规格的按需抽取（左/右、直径、长度数值或单位）

_X_SEPS = ("×", "x", "X", "*")

def split_by_x(spec: str, seps=_X_SEPS):
    """按 ×/x/X/* 分隔，返回 (left, right)（去空格）；分不到返回 (spec, '')"""
    if not isinstance(spec, str):
        spec = str(spec or "")
    for s in seps:
        if s in spec:
            a, b = spec.split(s, 1)
            return a.strip(), b.strip()
    return spec.strip(), ""

def pick(spec: str, mode="right"):
    """
    统一入口：
      pick('Φ14×600米', 'left')     -> 'Φ14'
      pick('Φ14×600米', 'right')    -> '600米'
      pick('Φ14×600米', 'phi')      -> '14'
      pick('Φ14×600米', 'len_num')  -> '600'
      pick('Φ14×600米', 'len_unit') -> '米'
    """
    L, R = split_by_x(spec)
    if mode == "left":
        return L
    if mode == "right":
        return R
    if mode == "phi":
        m = re.search(r"[Φφ]\s*(\d+(?:\.\d+)?)", L)
        return m.group(1) if m else ""
    if mode == "len":
        return R
    if mode == "len_num":
        m = re.search(r"(\d+(?:\.\d+)?)", R)
        return m.group(1) if m else ""
    if mode == "len_unit":
        # 右侧去掉数字后的非空部分即单位
        m = re.search(r"\d+(?:\.\d+)?\s*(.*)", R)
        return (m.group(1) or "").strip() if m else ""
    return ""

def num(s, default=None):
    """提取第一个数字（含小数）"""
    if s is None:
        return default
    m = re.search(r"-?\d+(?:\.\d+)?", str(s))
    return float(m.group(0)) if m else default

def extract_re(text: str, pattern: str, group: int = 1, default: str = ""):
    """自定义正则提取（兜底）"""
    m = re.search(pattern, str(text) or "")
    return m.group(group) if m else default


def _html_table2grid2(html: str) -> list[list[str]]:
    """
    将普通 HTML 中的第一个表格转换为二维字符串列表。
    适用于结构良好的标准表格。
    """
    if not html or not isinstance(html, str):
        return []

    # 提取第一个 <table>...</table>
    tables = re.findall(r"<table\b[^>]*>.*?</table>", html, re.S | re.I)
    if not tables:
        return []

    # 在第一个表中找所有 <tr> 行
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", tables[0], re.S | re.I)
    grid = []

    for row in rows:
        # 提取所有 <td> 或 <th> 单元格
        cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, re.S | re.I)

        cleaned = []
        for c in cells:
            # 移除 HTML 标签
            c = re.sub(r"<[^>]+>", "", c)
            # 处理常见 HTML 实体
            c = c.replace("&nbsp;", " ") \
                .replace("&amp;", "&") \
                .replace("<", "<") \
                .replace(">", ">") \
                .replace("&quot;", '"') \
                .replace("&#160;", " ") \
                .replace("&#39;", "'")
            # 去除多余空白
            c = re.sub(r"\s+", " ", c.strip())
            cleaned.append(c)

        # 忽略完全为空的行
        if any(cleaned):
            grid.append(cleaned)

    return grid



def fmt_pick(spec: str, mode="right"):
    """
    统一入口：
      pick('Φ14×600米', 'left')     -> 'Φ14'
      pick('Φ14×600米', 'right')    -> '600米'
      pick('Φ14×600米', 'phi')      -> '14'
      pick('Φ14×600米', 'len_num')  -> '600'
      pick('Φ14×600米', 'len_unit') -> '米'
    """
    L, R = split_by_x(spec)
    if mode == "left":
        return L
    if mode == "right":
        return R
    if mode == "phi":
        m = re.search(r"[Φφ□]\s*(\d+(?:\.\d+)?)", L)
        return m.group(1) if m else ""
    if mode == "len":
        return R
    if mode == "len_num":
        m = re.search(r"(\d+(?:\.\d+)?)", R)
        return m.group(1) if m else ""
    if mode == "len_unit":
        # 右侧去掉数字后的非空部分即单位
        m = re.search(r"\d+(?:\.\d+)?\s*(.*)", R)
        return (m.group(1) or "").strip() if m else ""
    return ""



if __name__ == '__main__':
    # url = 'app/static/tables/跨输电线/施工工器具表_档距在200米及以下.html'
    # context = {"临时横梁":"□5000000×40米"}
    context = {}
    # E:\company\code\sk_backend\app\static\tables\跨输电线\施工工器具配置计划表_档距在200米及以下.htmlE:\company\code\sk_backend\app\static\tables\跨输电线\施工工器具配置计划表_档距在200米及以下.html
    # E:\company\code\sk_backend\app\utils\static\tables\跨输电线\施工工器具配置计划表_档距在200米及以下.html
    htmlA = render_table('施工工器具配置计划表', '档距在200米及以下', context)
    print(f"context:{context}")
    # context = {}
    # htmlA = render_table('施工人员配置计划表', '适用于新建直流、同塔双回交流线路（封网数量2顶）', context)
    # print(htmlA)
    # html1 = r"<meta charset=\"UTF-8\"><title>工器具B.docx</title><table border='1' style='width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;'><tr><th style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'><b>序号</b></th><th style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'><b>名称</b></th><th style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'><b>规格</b></th><th style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'><b>单位</b></th><th style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'><b>数量</b></th><th style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'><b>备注</b></th></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>1</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>临时横梁</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>□500×4米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>节</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根据临时横梁长度确定数量（4m）</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>2</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>临时横梁</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>□500×2米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>节</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根据临时横梁长度确定数量（2m）</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>3</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>迪尼玛绳</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ18×400米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承载索</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>4</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>迪尼玛绳</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ14×600米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>牵网绳</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>5</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>眼镜滑车</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6T</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>绝缘撑杆</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ50×8.3米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>24</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>组合网装置</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>7</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>加强筋</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ14×8.3米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>48</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>组合网装置</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>8</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>限位绳</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ10×2米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>144</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>组合网装置</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>9</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承托滑车</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>1.5T</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>300</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>组合网装置</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>10</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>D型扣</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>100mm</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>300</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>组合网装置</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>11</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>手扳葫芦</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>60kN</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承载索锚固与临时横梁悬挂</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>手扳葫芦</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>30kN</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>4</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>补强用</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>13</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>八字环</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>50kN</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承载索锚固</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>14</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>卸扣</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>50kN</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>120</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>15</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>起重滑车</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>50kN</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>起吊用</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>16</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>机动绞磨</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>50kN</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>台</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>2</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>17</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>地锚</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>50kN</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>个</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承载索锚固及机动绞磨锚固</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>18</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳套</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ13×200米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>2</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>19</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳套</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ15×4米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>4</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>临时横梁与塔身固定</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>20</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳套</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ18×3.5米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>地锚套</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>21</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳套</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ20×4米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>眼镜滑车悬吊</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>22</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳套</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ20×6米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>临时横梁悬吊、补强</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>23</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳套</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ20×8米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>临时横梁悬吊、补强</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>24</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳套</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ20×10米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>临时横梁悬吊、补强</td></tr><tr><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>25</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳套</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ18×20米</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td><td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承载索非绝缘段</td></tr></table>"
    # html_list = _html_table2grid(html1)
    # print(html_list)
    pass







