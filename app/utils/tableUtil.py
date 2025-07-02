import ast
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
    return [var for var in visitor.variables if var not in context]
    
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
    
    res =  re.sub(r'\$\{(.*?)\}', safe_eval_match, content)
    return res

def get_table_missing_vars(table_content: str):
    missing_vars = []
    safe_replace_eval(table_content, {}, missing_vars)
    return missing_vars

# 抱杆中节_数量_800_4000, 抱杆中节_数量_800_2000, 钢丝套_规格_18_4, 固定地锚的钢丝绳套规格, 钢丝套_ 规格_18_14, 钢丝套_规格_24_14, 承力索张力, 迪尼玛绳_规格_22_350, 迪尼玛绳_规格_18_350, 封网绝缘绳_数量, 迪尼玛绳规格_拉网绳, 封网绝缘绳_规格, 抗弯连接器规格, 卸扣规格_锚固, 钢板地锚规格_10, 绝缘撑杆_数量
# (10, 8, 'Φ18×4m', 'Φ18×5m', 'Φ18×14m', '40kN', 'Φ24×14m', 'Ф18×350m', 'Ф22×350m', 96, 'Φ10×500m', '50kN尼龙压线滑车', ['25t'], 'DG5', '160kN', 16)
# (10, 8, 'Φ18×4m', 'Φ18×5m', 'Φ24×14m', '60kN', 'Φ18×14m', 'Ф18×350m', 'Ф22×350m', 96, 'Φ10×500m', '50kN尼龙压线滑车', ['25t'], 'DG5', '160kN', 16)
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
            <td style='font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center'>${钢丝套_规格_18_4}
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
                ${(钢丝套_规格_24_14,钢丝套_规格_18_14) if 承力索张力 == None else 钢丝套_规格_24_14 if 承力索张力 > 50 else 钢丝套_规格_18_14}</td>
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
        print(f'[table_sggqjb] error. keys = {', '.join(keys)} \n len(args)/len(keys) = {len(args)}/{len(keys)} \n missing_keys = {', '.join(missing_keys)}')
    else:
        print(f'[table_sggqjb] keys = {', '.join(keys)}')
    res = safe_replace_eval(table_content, data)
    return res


# 如何获取参数；
#   将表达式写入字符串，通过脚本计算所有参数
#   通过返回模板动态获取参数，需要参数依赖逻辑
# 如何获取模板
# 依赖参数的传递层级 获取
# 自动配置？获取条件参数？

# 传递所有参数？依赖参数问题如何解决：推理依赖计算参数、计算参数依赖推理参数
if __name__ == "__main__":
    # table_str = table_sggqjb(10, 8, 'Φ18×4m', 'Φ18×5m', 'Φ18×14m', '40kN', 'Φ24×14m', 'Ф18×350m', 'Ф22×350m', 96, 'Φ10×500m', '50kN尼龙压线滑车', ['25t'], 'DG5', '160kN', 16)
    table_str = table_sggqjb(10, 8, 'Φ18×4m', 'Φ18×5m', 'Φ18×14m', '60kN', 'Φ24×14m', 'Ф18×350m', 'Ф22×350m', 96, 'Φ10×500m', '50kN尼龙压线滑车', ['25t'], 'DG5', '160kN', 16)
    # re.findall(r'\$\{[\w\u4e00-\u9fa5]+\}', table_str)
    # keys = re.findall(r"\$\{\s*([^}]+)\s*\}", table_str)
    # keys1 = list(dict.fromkeys(keys))
    # values = [1] * len(keys1)
    # data = dict(zip(keys1, values))
    print(111)
