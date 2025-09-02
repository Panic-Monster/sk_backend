import ast
import json
from pathlib import Path
import re


# def table_sggqjb(*args):
#     table_path = Path("app/static/tables/跨输电线/施工工器具表.html")
#     # 读取 HTML 文件内容
#     with open(table_path, "r", encoding="utf-8") as f:
#         html_content = f.read()
#         # 使用正则匹配所有的 <table>...</table> 内容（支持跨行、嵌套）
#         pattern = re.compile(r"<table\b[^>]*>.*?</table>", re.DOTALL)
#         tables = pattern.findall(html_content)
#         return tables[0] if len(tables) > 0 else None


def gfloat(s, default_value=None):
    """将带单位的字符串转换为浮点数"""
    if isinstance(s, (int, float)):
        return s
    elif isinstance(s, str):
        # 去除前后空格
        # s = s.strip()
        s = re.sub(r"\s+", "", s)
        # 使用正则表达式匹配数字（包括小数）
        finds = re.findall(r"-?\d+(?:\.\d+)?", s)
        return float(finds[0]) if finds else default_value
    else:
        print(f"[bfloat] 未知输入 '{s}'\n")
        return default_value
    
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
    
# before:Callable[[str], None]|None=None
def safe_replace_eval(content: str, data: dict = {}, missing_vars:list|None = None):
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
    
    res =  re.sub(r'\$\{(.*?)}', safe_eval_match, content)
    return res

def fmt_keys(keys:list, step: int):
    return '\n'.join([', '.join(keys[i: i+step]) + ',' for i in range(0, len(keys), step)])

def get_table_missing_vars(table_content: str):
    missing_vars = []
    safe_replace_eval(table_content, {}, missing_vars)
    return missing_vars

# 抱杆中节_数量_800_4000, 抱杆中节_数量_800_2000, 承力索张力, 钢丝套_规格_18_4, 钢丝套_规格_24_4,
# 固定地锚的钢丝绳套规格, 钢丝套_规格_18_14, 钢丝套_规格_24_14, 迪尼玛绳_规格_18_350, 迪尼玛绳_规格_22_350,
# 封网绝缘绳_数量, 迪尼玛绳规格_拉网绳, 封网绝缘绳_规格, 抗弯连接器规格, 卸扣规格_锚固,
# 钢板地锚规格_10, 绝缘撑杆_数量
def table_sggqjb(*args):    
    table_content = """
    <table border='1' style='width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;'>
        <tr>
            <th
                style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'>
                <b>序号</b></th>
            <th
                style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'>
                <b>名称</b></th>
            <th
                style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'>
                <b>规格</b></th>
            <th
                style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'>
                <b>单位</b></th>
            <th
                style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'>
                <b>数量</b></th>
            <th
                style='font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa'>
                <b>备注</b></th>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>1</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>抱杆中段</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>□800×4000</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>节</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>
                ${抱杆中节_数量_800_4000}</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center' rowspan='2'>
                配6.8级M20×55连接螺栓</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>2</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>抱杆中段</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>□800×2000</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>节</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>
                ${抱杆中节_数量_800_2000}</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>3</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝绳</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ13×150m</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>8</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>起吊绳</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>4</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝套</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ15×5m</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>8</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>横梁捆绑塔身</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>5</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝套</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>
            ${(钢丝套_规格_24_4,钢丝套_规格_18_4) if 承力索张力 == None else 钢丝套_规格_24_4 if 承力索张力 > 42 else 钢丝套_规格_18_4}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>4</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>横梁悬吊</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝套</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${固定地锚的钢丝绳套规格}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>保险</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>7</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝套</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ18×10m</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>20</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>补强及保险</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>8</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝套</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>
                ${(钢丝套_规格_24_14,钢丝套_规格_18_14) if 承力索张力 == None else 钢丝套_规格_24_14 if 承力索张力 > 42 else 钢丝套_规格_18_14}</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>4</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>横梁悬吊</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>9</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢丝套</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ20×30m</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>8</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承载索连接绳</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>10</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>迪尼玛绳</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>
                ${(迪尼玛绳_规格_22_350,迪尼玛绳_规格_18_350) if 承力索张力 == None else 迪尼玛绳_规格_22_350 if 承力索张力 > 50 else 迪尼玛绳_规格_18_350}</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承载索</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>11</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>封网绝缘绳</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>迪Φ10</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${封网绝缘绳_数量}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>带锁扣</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>迪尼玛绳</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${迪尼玛绳规格_拉网绳}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>拉网绳</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>13</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>滑车</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${封网绝缘绳_规格}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>支撑滑车</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>14</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>起重滑车</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>30kN单轮</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>20</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>15</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>抗弯连接器</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>50kN</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>30</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>16</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>抗弯连接器</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${抗弯连接器规格}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>17</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>链条葫芦</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>50kN</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>36</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>承载索锚固</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>18</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>马鞍螺栓</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>/</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>40</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>19</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>卸扣</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${卸扣规格_锚固}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>20</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>临时横梁和塔身锚固</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>20</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>卸扣</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>DG6.3</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>120</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>主承载索连接</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>21</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>卸扣</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>DG8</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>22</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>支撑滑车悬挂</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>22</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>卡线器</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>适用Φ18迪尼玛绳</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>8</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>23</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>吊点滑车</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>80kN</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>6</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Φ18迪尼玛绳锚固</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>24</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>机动绞磨</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>50kN</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>台</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>4</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>25</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>钢板地锚</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${钢板地锚规格_10}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>只</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>配相应钢丝套</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>26</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>铁桩</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>Ф50×1.2m</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>10</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>迪尼玛绳临锚用</td>
        </tr>
        <tr>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>27</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>绝缘撑杆</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>12m</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>根</td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${绝缘撑杆_数量}
            </td>
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>&nbsp;</td>
        </tr>
    </table>
    """ 
    keys = get_table_missing_vars(table_content)
    data = dict(zip(keys, args))
    if '承力索张力' in data:
        data['承力索张力'] = gfloat(data['承力索张力'])
    
    missing_keys = [a for a in keys if a not in data]
    if missing_keys:
        print(f'[table_sggqjb] error. keys = \n{fmt_keys(keys, 5)} \n len(args)/len(keys) = {len(args)}/{len(keys)} \n missing_keys =\n{fmt_keys(missing_keys, 5)}')
    else:
        print(f'[table_sggqjb] keys =\n{fmt_keys(keys, 5)}')
    res = safe_replace_eval(table_content, data)
    return res

# 新增表格渲染工具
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
    name: 表名
    version 可以是参数名（如 '工器具选择'）或直接传中文版本名（如 '档距在200米及以下'）
    ctx: 上下文字典，包含所有需要的变量
    scheme_type: 方案类型，默认为 None，表示跨输电线；可选 '跨输电线' 或 '跨铁路' 等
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

    # print(from_table('施工工器具表', '钢丝绳套__Φ13×200米__规格', ctx))
    # print(pick(from_table('施工工器具表', '迪尼玛绳__牵网绳__规格', ctx), 'left'))
    # print(num(pick(from_table('施工工器具表', '迪尼玛绳__牵网绳__规格', ctx), 'len_num')))
    # print(from_table('施工工器具表', '迪尼玛绳__牵网绳__数量', ctx))
    # print(from_table('施工人员配置计划表', '合计__合计__数量', ctx))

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


def _to_float(val, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        return float(val)
    except Exception:
        return default

# ========= 临时横梁版本选择，这里版本号对应table里面表明的_取值，需要一一对应 =========
def pick_lin_shi_heng_liang_version(ctx: dict) -> str:
    """
    计算书返回的结果，根据这个来确定
    根据两个数量字段决定版本：
    - 两个都有值(>0) => '临时横梁悬吊介绍4m2m'
    - 4m == 0 且 2m > 0 => '临时横梁悬吊介绍2m'
    - 4m > 0 且 2m == 0 => '临时横梁悬吊介绍4m'
    """
    v4 = _to_float(ctx.get("临时横梁钢抱杆数量_4m"))
    v2 = _to_float(ctx.get("临时横梁钢抱杆数量_2m"))
    if v4 > 0 and v2 > 0:
        return "4m2m"
    if v4 == 0 and v2 > 0:
        return "2m"
    if v4 > 0 and v2 == 0:
        return "4m"
    return ""


# 参数提取：落网分裂导线数量
_CN_NUM = {'零':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10}

def _cn_to_int(s: str) -> int | None:
    # 只处理 1~10 的常见写法（够用了）
    if s in _CN_NUM: return _CN_NUM[s]
    # 兼容“十二/十六”
    if len(s) == 2 and s[0] == '十' and s[1] in _CN_NUM:
        return 10 + _CN_NUM[s[1]]
    if len(s) == 2 and s[1] == '十' and s[0] in _CN_NUM:
        return _CN_NUM[s[0]] * 10
    return None

# 用于从指定的文本提取相关内容
def extract_split_from_section(files, section_name='工程概况'):
    """
    从 __sections[section_name] 里提取“导线分裂数”（返回 int 或 None）
    优先规则：
      1) 先找“(中文/阿拉伯)分裂”，如“六分裂”“2分裂”
      2) 再找“(\d+)[×xX＊*]”，如“6×JL1/...”
    """
    sec = None
    for f in files or []:
        s = (f or {}).get('__sections', {})
        if section_name in s:
            sec = s[section_name]
            break
    return sec

def extract_split_from_section_fen_lie(files, section_name='工程概况'):
    """
    从 __sections[section_name] 里提取“导线分裂数”（返回 int 或 None）
    优先规则：
      1) 先找“(中文/阿拉伯)分裂”，如“六分裂”“2分裂”
      2) 再找“(\d+)[×xX＊*]”，如“6×JL1/...”
    """
    sec = None
    for f in files or []:
        s = (f or {}).get('__sections', {})
        if section_name in s:
            sec = s[section_name]
            break
    if not sec:
        return None

    txt = re.sub(r'<[^>]+>', '', sec)         # 去标签
    txt = re.sub(r'\s+', ' ', txt).strip()    # 压空白

    # 1) “中文/阿拉伯 + 分裂”
    m = re.search(r'(?:(?P<cn>[一二两三四五六七八九十])|(?P<num>[1-9]\d?))\s*分裂', txt)
    if m:
        if m.group('num'): return int(m.group('num'))
        cn = _cn_to_int(m.group('cn'))
        if cn is not None: return cn

    # 2) “阿拉伯 + ×/x/* … ”（常见在导线型号前）
    m = re.search(r'(?P<n>[1-9]\d?)\s*[×xX＊*]\s*[A-Za-z0-9]+', txt)
    if m:
        return int(m.group('n'))

    # 3) 特例：单分裂/双分裂
    if '单分裂' in txt: return 1
    if '双分裂' in txt: return 2

    return None



# 如何获取参数；
#   将表达式写入字符串，通过脚本计算所有参数
#   通过返回模板动态获取参数，需要参数依赖逻辑
# 如何获取模板
# 依赖参数的传递层级 获取
# 自动配置？获取条件参数？

# 传递所有参数？依赖参数问题如何解决：推理依赖计算参数、计算参数依赖推理参数
if __name__ == "__main__":
    table_str = table_sggqjb()
    # re.findall(r'\$\{[\w\u4e00-\u9fa5]+\}', table_str)
    # keys = re.findall(r"\$\{\s*([^}]+)\s*\}", table_str)
    # keys1 = list(dict.fromkeys(keys))
    # values = [1] * len(keys1)
    # data = dict(zip(keys1, values))
    print(111)
