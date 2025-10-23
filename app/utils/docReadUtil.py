import re
from docx import Document
from typing import List

def norm(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = (s.replace("：", "：")
         .replace(":", "：")
         .replace("—", "-").replace("－", "-").replace("–", "-").replace("−", "-")  # 新增
         .replace("～", "~")
         .replace("／", "/")
         .replace("×", "x"))
    s = re.sub(r"[\u00A0\t ]+", " ", s)
    return s.strip()

def read_docx_to_lines_and_tables(doc_path: str) -> tuple[list[str], list[list[list[str]]]]:
    doc = Document(doc_path)
    lines: List[str] = []
    tables: List[List[List[str]]] = []

    # 添加一个函数来判断一行数据是否可能是跨页表格的延续行
    def is_continuation_row(row: List[str]) -> bool:
        # 统计数字单元格的数量
        numeric_count = 0
        # 定义数字的正则表达式
        num_pattern = re.compile(r'^[0-9]+(?:\.[0-9]+)?(?:[a-zA-Z%°])?$')
        # 定义可能的型号或技术参数模式
        model_pattern = re.compile(r'^[A-Za-z0-9\-\/]+$')

        # 检查每个单元格
        for cell in row:
            cell_clean = cell.strip()
            if not cell_clean:
                continue
            # 如果单元格包含纯数字或带有单位的数字
            if num_pattern.match(cell_clean):
                numeric_count += 1
            # 如果单元格包含疑似型号的内容
            elif len(cell_clean) > 2 and model_pattern.match(cell_clean):
                numeric_count += 1

        # 如果超过1/3的非空单元格是数字或疑似型号，则可能是延续行
        non_empty_cells = sum(1 for cell in row if cell.strip())
        if non_empty_cells == 0:
            return False

        return numeric_count / non_empty_cells > 1 / 3

    # 读取段落
    for p in doc.paragraphs:
        t = p.text.strip()
        if t:
            lines.append(norm(t))

    # 读取表格并处理跨页情况
    for tb in doc.tables:
        grid = []
        for row in tb.rows:
            row_vals = []
            for cell in row.cells:
                txt = "\n".join(norm(p.text) for p in cell.paragraphs if p.text.strip())
                row_vals.append(txt)
            grid.append(row_vals)

        # 判断是否需要合并到前一个表格
        if tables and grid and len(grid) > 0 and is_continuation_row(grid[0]):
            # 获取前一个表格的列数（取非空行的最大列数）
            prev_valid_rows = [row for row in tables[-1] if any(cell.strip() for cell in row)]
            if prev_valid_rows:
                prev_max_cols = max(len(row) for row in prev_valid_rows)
                # 获取当前grid的列数
                current_cols = len(grid[0]) if grid else 0

                # 如果当前表格的列数少于前一个表格
                if current_cols < prev_max_cols:
                    # 计算需要添加的列数
                    cols_to_add = prev_max_cols - current_cols
                    # 调整当前grid的每一行
                    adjusted_grid = []
                    for row in grid:
                        adjusted_row = row.copy()
                        # 每少一列，就将第一列复制一次到（第一列+1）列
                        for i in range(cols_to_add):
                            # 确保第一列存在
                            if adjusted_row:
                                # 在第一列后插入第一列的副本
                                adjusted_row.insert(1, adjusted_row[0])
                        adjusted_grid.append(adjusted_row)
                    grid = adjusted_grid

            # 合并到前一个表格
            tables[-1].extend(grid)
        else:
            # 添加为新表格
            tables.append(grid)

    return lines, tables