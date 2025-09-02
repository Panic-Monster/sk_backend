from docx import Document
from docx.shared import Pt, Inches
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.oxml.shared import OxmlElement, qn
from bs4 import BeautifulSoup
from pathlib import Path
import uuid
from collections import defaultdict

def merge_same_value_columns(table):
    """
    按列合并所有相同值的单元格（跨行合并），包括相邻的空值单元格
    """
    # 首先收集每列的所有值及其位置
    columns_data = defaultdict(list)
    
    # 遍历每一列
    for col_idx in range(len(table.columns)):
        # 遍历每一行
        for row_idx, row in enumerate(table.rows):
            cell = row.cells[col_idx]
            cell_text = cell.text.strip()
            columns_data[col_idx].append((cell_text, row_idx, cell))
    
    # 对每列进行处理
    for col_idx, cell_data in columns_data.items():
        # 按单元格值分组
        value_groups = defaultdict(list)
        for text, row_idx, cell in cell_data:
            # 处理所有单元格，包括空值
            value_groups[text].append((row_idx, cell))
        
        # 合并每组相同值的单元格
        for text, cells in value_groups.items():
            if len(cells) > 1:  # 只有多个相同值才需要合并
                # 按行号排序
                cells.sort(key=lambda x: x[0])
                
                # 检查是否连续
                consecutive_cells = []
                current_group = [cells[0]]
                
                for i in range(1, len(cells)):
                    if cells[i][0] == cells[i-1][0] + 1:  # 连续行
                        current_group.append(cells[i])
                    else:
                        if len(current_group) > 1:
                            consecutive_cells.append(current_group)
                        current_group = [cells[i]]
                
                if len(current_group) > 1:
                    consecutive_cells.append(current_group)
                
                # 合并连续的单元格
                for group in consecutive_cells:
                    if len(group) > 1:
                        first_row, first_cell = group[0]
                        # 保存第一个单元格的文本内容
                        first_cell_text = first_cell.text
                        
                        for row_idx, cell in group[1:]:
                            try:
                                first_cell.merge(cell)
                            except ValueError:
                                continue
                        
                        # 确保合并后只保留第一个单元格的文本
                        if first_cell.text != first_cell_text:
                            first_cell.text = first_cell_text

def apply_special_span_merges(table):
    """
    应用特殊的跨行合并效果 - 灵活处理任何表格结构
    """
    # 获取表格的行数和列数
    num_rows = len(table.rows)
    
    # 档距列通常是第4列（索引为3）
    span_column_idx = 3
    
    # 遍历档距列，查找需要特殊合并的单元格
    for row_idx in range(num_rows - 1):  # 不处理最后一行
        current_cell = table.cell(row_idx, span_column_idx)
        current_text = current_cell.text.strip()
        
        # 跳过空单元格
        if not current_text:
            continue
            
        # 检查下一个单元格是否为空
        next_cell = table.cell(row_idx + 1, span_column_idx)
        next_text = next_cell.text.strip()
        
        # 如果当前单元格有值，下一个单元格为空，则考虑合并
        if next_text == "" and current_text.isdigit():
            # 检查当前行的转角度数
            current_angle_cell = table.cell(row_idx, 2)  # 转角度数列
            current_angle = current_angle_cell.text.strip()
            
            # 检查下一行的转角度数
            next_angle_cell = table.cell(row_idx + 1, 2)  # 下一行的转角度数
            next_angle = next_angle_cell.text.strip()
            
            # 如果当前行有转角度数，下一行没有，则合并
            if current_angle and not next_angle:
                try:
                    current_cell.merge(next_cell)
                    print(f"合并成功: 行{row_idx}的{current_text}与行{row_idx+1}合并")
                except ValueError as e:
                    print(f"合并失败: {e}")
                    continue

def html_table_to_word_with_column_merge(html_file_path, output_docx_path):
    """
    将HTML表格转换为Word文档并按列合并所有相同值的单元格
    
    参数:
        html_file_path: HTML文件路径
        output_docx_path: 输出的Word文档路径
    """
    # 读取HTML文件
    with open(html_file_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    # 解析HTML
    soup = BeautifulSoup(html_content, 'html.parser')
    html_tables = soup.find_all('table')
    
    # 创建Word文档
    doc = Document()
    
    # 处理每个HTML表格
    for html_table in html_tables:
        # 在Word中添加表格
        row_count = len(html_table.find_all('tr'))
        col_count = max(len(row.find_all(['th', 'td'])) for row in html_table.find_all('tr'))
        
        if row_count == 0 or col_count == 0:
            continue
            
        word_table = doc.add_table(rows=row_count, cols=col_count)
        word_table.style = 'Table Grid'
        # 启用表格宽度自动调整，但保持固定高度
        word_table.autofit = True
        
        # 设置表格行高度
        for row in word_table.rows:
            row.height = Pt(20)  # 设置行高为15磅
            row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
        
        # 填充表格数据
        for row_idx, html_row in enumerate(html_table.find_all('tr')):
            cells = html_row.find_all(['th', 'td'])
            for col_idx, cell in enumerate(cells):
                # 处理单元格内容
                word_cell = word_table.cell(row_idx, col_idx)
                
                # 处理rowspan和colspan
                rowspan = int(cell.get('rowspan', 1))
                colspan = int(cell.get('colspan', 1))
                
                # 设置单元格文本（在合并之前设置）
                word_cell.text = cell.get_text(strip=True)
                
                # 设置单元格宽度为自适应
                tc = word_cell._tc
                tcPr = tc.get_or_add_tcPr()
                tcW = OxmlElement('w:tcW')
                tcW.set(qn('w:w'), '0')
                tcW.set(qn('w:type'), 'auto')  # 自动宽度，根据内容调整
                tcPr.append(tcW)
                
                if colspan > 1 or rowspan > 1:
                    # 合并单元格
                    to_merge = word_table.cell(
                        row_idx + rowspan - 1,
                        col_idx + colspan - 1
                    )
                    word_cell.merge(to_merge)
                
                # 设置单元格样式
                for paragraph in word_cell.paragraphs:
                    paragraph.style = 'Normal'
                    # 设置段落格式，防止换行
                    paragraph.paragraph_format.space_after = Pt(0)
                    paragraph.paragraph_format.space_before = Pt(0)
                    paragraph.paragraph_format.line_spacing = 1.0
                    for run in paragraph.runs:
                        run.font.size = Pt(10)
        
        # 应用特殊的跨行合并效果
        apply_special_span_merges(word_table)
        
        # 按列合并所有相同值的单元格
        merge_same_value_columns(word_table)
        
        # 重新设置所有行的固定高度（合并后可能需要重新设置）
        for row in word_table.rows:
            row.height = Pt(15)  # 设置行高为15磅
            row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
        
        # 确保表格宽度自适应内容
        word_table.autofit = True
        
        # 在表格后添加空行
        doc.add_paragraph()
    
    # 保存Word文档
    doc.save(output_docx_path)
    print(f"转换完成，结果已保存到: {output_docx_path}")

# 使用示例
if __name__ == "__main__":
    docx_name_prefix = 'output_table2050829'
    html_path = Path('output_table_20250829.html').resolve()
    # images_dir = Path(f"app/static/images/",docx_name_prefix).resolve()
    # img_dir = "http://120.26.193.92:90/data/draw/"
    # img_dict = {"static":images_dir,"draw":img_dir}
    # docx_path = Path(f'static/test1/', f'{docx_name_prefix}_{str(uuid.uuid4())}.docx').resolve()
    # html_path = Path(f'{docx_name_prefix}.html').resolve()
    # images_dir = Path('images').resolve()
    # img_dir = "http://120.26.193.92:90/data/draw/"
    # img_dict = {"static":images_dir,"draw":img_dir}
    docx_path = Path(f'{docx_name_prefix}_{str(uuid.uuid4())}.docx').resolve()
    # 打开并读取HTML文件
    # with open(html_path, 'r', encoding='utf-8') as file:
    #     content = file.read()
    #     for key, val in data.items():
    #             content = content.replace('${%s}' % key, val)
    # print(images_dir, img_dir)
    # html_to_word(docx_path, content, img_dict)
    html_table_to_word_with_column_merge(html_path, docx_path)