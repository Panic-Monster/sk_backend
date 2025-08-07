from typing import Union
import re
from bs4 import BeautifulSoup
import numpy as np

# def html_table2data(html):
#     soup = BeautifulSoup(html, 'html.parser')
#     table = soup.find('table')
#     result = []
#     for row in table.find_all('tr'):
#         cols = row.find_all(['td', 'th'])
#         row_data = [col.get_text(strip=True) for col in cols]
#         if row_data:
#             result.append(row_data)
#     return result

def html_table2data(html_table):
    soup = BeautifulSoup(html_table, 'html.parser')
    table = soup.find('table')
    # 初始化二维数组
    rows = table.find_all('tr')
    row_count = len(rows)
    col_count = max(len(row.find_all(['th', 'td'])) for row in rows)
    
    # 创建足够大的二维数组并用None填充
    table_data = [[None for _ in range(col_count)] for _ in range(row_count)]
    
    # 填充表格数据，处理rowspan和colspan
    for row_idx, row in enumerate(rows):
        cells = row.find_all(['th', 'td'])
        col_idx = 0
        
        for cell in cells:
            # 跳过已填充的单元格
            while col_idx < col_count and table_data[row_idx][col_idx] is not None:
                col_idx += 1
                
            if col_idx >= col_count:
                break
                
            # 获取单元格内容
            cell_text = cell.get_text(strip=True)
            
            # 获取rowspan和colspan值
            rowspan = int(cell.get('rowspan', 1))
            colspan = int(cell.get('colspan', 1))
            
            # 填充单元格及其跨行跨列的区域
            for r in range(row_idx, row_idx + rowspan):
                for c in range(col_idx, col_idx + colspan):
                    if r < row_count and c < col_count:
                        table_data[r][c] = cell_text
                        
            col_idx += colspan
    
    return table_data

def data2html_table(data, table_attrs={}):
    attrs_str = ' '.join(k if v is None else f'{k}="{v}"' for k,v in table_attrs.items())
    if attrs_str:
        attrs_str = ' ' + attrs_str
    html = f"""<table{attrs_str} border="1">"""
    for row in data:
        html += '<tr>'
        for a in row:
            html += f'<td>{a}</td>'
        html += '</tr>'
    html += """</table>"""
    return html

class TableUtil:
    def __init__(self, html_table:Union[list,tuple,np.array]):
        if isinstance(html_table, (list, tuple)):
            self.html_table = None
            self.data = html_table
            self.arr = np.array(self.data)
        elif isinstance(html_table, np.array):
            self.html_table = None
            self.data = None
            self.arr = html_table
        # reversed_arr = arr.transpose()
    
    def find_coord(self, reg: str):
        pattern = re.compile(reg, re.DOTALL)
        # ndenumerate 产生 (index_tuple, value) 的元组
        return next(
            (idx for idx, value in np.ndenumerate(self.arr) if pattern.fullmatch(value)),
            (None, None),
        )
        
    def find_coords(
        self,
        value_reg: str = None,
        key_reg: str = None,
        direction=None,
        cross_key_coords=[],
        unkey_reg: str = None,
    ):
        value_pattern = re.compile(value_reg, re.DOTALL)
        reg = key_reg if key_reg else value_reg
        y, x = self.find_coord(reg)
        # 检查是否真的存在
        if x is None:
            raise Exception()

        values = []
        if direction == "y":
            # 纵向查找
            y_arr = self.arr[y:, x]
            if cross_key_coords:
                values = [(a[0], x) for a in cross_key_coords]
            else:
                values = [
                    (y + i, x) for i, a in enumerate(y_arr) if value_pattern.fullmatch(a)
                ]
        elif direction == "x":
            # 横向查找
            x_arr = self.arr[y, x:]
            if cross_key_coords:
                values = [(y, a[1]) for a in cross_key_coords]
            else:
                values = [
                    (y, x + i) for i, a in enumerate(x_arr) if value_pattern.fullmatch(a)
                ]
        else:
            # 纵向查找
            y_arr = self.arr[y:, x]
            y_values = [
                (y + i, x) for i, a in enumerate(y_arr) if value_pattern.fullmatch(a)
            ]
            # 横向查找
            x_arr = self.arr[y, x:]
            x_values = [
                (y, x + i) for i, a in enumerate(x_arr) if value_pattern.fullmatch(a)
            ]
            if len(x_values) > len(y_values):
                direction = "x"
                values = x_values
            else:
                direction = "y"
                values = y_values

        return (y, x), values, direction
    
    def get_values(self, coords):
        values = [self.arr[a[0], a[1]].item() for a in coords]
        return values