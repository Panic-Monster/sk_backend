import os
from pathlib import Path
import time
from typing import IO
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
import re

def detect_merged_cells(table, row_count, col_count):
    """Detect merged cells from the table's XML structure"""
    merge_info = [[{'rowspan': 1, 'colspan': 1, 'is_merged': False} for _ in range(col_count)] for _ in
                  range(row_count)]

    for r in range(row_count):
        for c in range(col_count):
            if merge_info[r][c]['is_merged']:
                continue

            # 安全访问
            if c >= len(table.rows[r].cells):
                continue
            cell = table.rows[r].cells[c]

            # Rowspan
            rowspan = 1
            for i in range(r + 1, row_count):
                try:
                    if c < len(table.rows[i].cells) and table.rows[i].cells[c]._tc is cell._tc:
                        rowspan += 1
                    else:
                        break
                except IndexError:
                    break

            # Colspan
            colspan = 1
            for j in range(c + 1, col_count):
                try:
                    if j < len(table.rows[r].cells) and table.rows[r].cells[j]._tc is cell._tc:
                        colspan += 1
                    else:
                        break
                except IndexError:
                    break

            if rowspan > 1 or colspan > 1:
                merge_info[r][c]['rowspan'] = rowspan
                merge_info[r][c]['colspan'] = colspan
                for i in range(r, r + rowspan):
                    for j in range(c, c + colspan):
                        if i == r and j == c:
                            continue
                        if i < row_count and j < col_count:
                            merge_info[i][j]['is_merged'] = True

    return merge_info


def docx2html(docx: str | IO[bytes] | None = None, filename:str='', style_enable=False):
    if isinstance(docx, str):
        filename = os.path.basename(docx)
    # 打开docx文件
    doc = Document(docx)

    # 用于存储处理后的内容
    content = ['<meta charset="UTF-8">',
               f'<title>{filename}</title>', ]

    # 处理所有元素（按顺序）
    for element in doc.element.body:

        # 处理段落
        if element.tag.endswith('p'):
            # 使用段落的XML元素来查找对应的段落对象
            para_index = 0
            for i, para in enumerate(doc.paragraphs):
                if para._element == element:
                    para_index = i
                    break

            para = doc.paragraphs[para_index]
            if para.text.strip():  # 忽略空段落
                text_alignment_normal_style = text_alignment_normal(para, para.style.name) if style_enable else ''
                text_alignment_normal_style_item = f' style="{text_alignment_normal_style}"' if style_enable else ''
                if para.style.name == "Normal":  # 正文
                    if "年      月     日" in para.text:
                        para.text = (para.text.split(":")[0] + ": " + para.text.split(":")[-1].replace(" ", "_"))
                    text = f"""<p{text_alignment_normal_style_item}>{para.text}</p>"""

                elif para.style.name.startswith("Heading"):  # 标题
                    text_alignment_title_style = text_alignment_title(para, text_alignment_normal_style, style_enable=style_enable)
                    text = text_alignment_title_style

                elif para.style.name.startswith("List"):
                    text = f"""<p{text_alignment_normal_style_item}>{para.text}</p>"""
                else:
                    text = f"""<p{text_alignment_normal_style_item}>{para.text}</p>"""
                content.append(text)

            # 检查段落中是否包含图片

        # elif element.tag.endswith('tbl'):
        #     # 使用表格的XML元素来查找对应的表格对象
        #     table_index = 0
        #     for i, table in enumerate(doc.tables):
        #         if table._element == element:
        #             table_index = i
        #             break

        #     # 获取表格上方的文字（前一个段落）
        #     table_caption = ""
        #     # 获取当前元素在文档中的位置
        #     element_index = list(doc.element.body).index(element)
        #     if element_index > 0:
        #         # 获取前一个元素
        #         prev_element = doc.element.body[element_index - 1]
        #         if prev_element.tag.endswith('p'):
        #             # 找到对应的段落对象
        #             for para in doc.paragraphs:
        #                 if para._element == prev_element:
        #                     table_caption = para.text.strip()
        #                     break

        #     # 使用表格的XML元素来查找对应的表格对象
        #     table_index = 0
        #     for i, table in enumerate(doc.tables):
        #         if table._element == element:
        #             table_index = i
        #             break

        #     table = doc.tables[table_index]

        #     # 获取实际的行列数（考虑合并单元格）
        #     row_count = len(table.rows)
        #     col_count = max(len(row.cells) for row in table.rows) if row_count > 0 else 0

        #     # 创建HTML表格
        #     table_style_item = ' style="width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;"' if style_enable else ''
        #     html_table = f'<table border="1"{table_style_item}>'

        #     # 初始化单元格信息矩阵
        #     cell_info = [[{
        #         'text': '',
        #         'rowspan': 1,
        #         'colspan': 1,
        #         'is_merged': False,
        #         'is_empty': True,
        #         'style': {}
        #     } for _ in range(col_count)] for _ in range(row_count)]

        #     def get_cell_text(cell):
        #         """获取单元格文本，保留格式信息"""
        #         text_parts = []
        #         for paragraph in cell.paragraphs:
        #             paragraph_text = []
        #             for run in paragraph.runs:
        #                 run_text = run.text
        #                 # 保留原始格式
        #                 if run.bold:
        #                     run_text = f"<b>{run_text}</b>"
        #                 if run.italic:
        #                     run_text = f"<i>{run_text}</i>"
        #                 if run.underline:
        #                     run_text = f"<u>{run_text}</u>"
        #                 if run.font.subscript:
        #                     run_text = f"<sub>{run_text}</sub>"
        #                 if run.font.superscript:
        #                     run_text = f"<sup>{run_text}</sup>"
        #                 paragraph_text.append(run_text)
        #             text_parts.append(''.join(paragraph_text))
        #         return ' '.join(text_parts).strip()

        #     def get_cell_style(cell):
        #         """获取单元格样式，包括文本格式"""
        #         style = {
        #             'font-family': '方正仿宋_GBK, serif',
        #             'font-size': '10.5pt',
        #             'padding': '5px',
        #             'text-align': 'center'
        #         }

        #         # 获取对齐方式
        #         if cell.paragraphs:
        #             para = cell.paragraphs[0]
        #             if para.alignment == WD_PARAGRAPH_ALIGNMENT.LEFT:
        #                 style['text-align'] = 'left'
        #             elif para.alignment == WD_PARAGRAPH_ALIGNMENT.RIGHT:
        #                 style['text-align'] = 'right'
        #             elif para.alignment == WD_PARAGRAPH_ALIGNMENT.CENTER:
        #                 style['text-align'] = 'center'

        #         # 获取文本格式
        #         if cell.paragraphs:
        #             for run in cell.paragraphs[0].runs:
        #                 if getattr(run.font, 'bold', False):
        #                     style['font-weight'] = 'bold'
        #                 if getattr(run.font, 'italic', False):
        #                     style['font-style'] = 'italic'
        #                 if getattr(run.font, 'subscript', False):
        #                     style['vertical-align'] = 'sub'
        #                 if getattr(run.font, 'superscript', False):
        #                     style['vertical-align'] = 'super'

        #         return style

        #     # 填充单元格内容和样式
        #     processed_cells = {}  # tc -> (text, style)
        #     for i, row in enumerate(table.rows):
        #         for j, cell in enumerate(row.cells):
        #             if cell._tc not in processed_cells:
        #                 processed_cells[cell._tc] = (get_cell_text(cell), get_cell_style(cell))
        #             text, style = processed_cells[cell._tc]
        #             cell_info[i][j] = {
        #                 'text': text,
        #                 'rowspan': 1,
        #                 'colspan': 1,
        #                 'is_merged': False,
        #                 'is_empty': not bool(text),
        #                 'style': style
        #             }

        #     # 使用新的合并检测函数
        #     merge_info = detect_merged_cells(table, row_count, col_count)

        #     # 生成HTML表格
        #     for i in range(row_count):
        #         html_table += "<tr>"
        #         for j in range(col_count):
        #             if merge_info[i][j]['is_merged']:
        #                 continue

        #             cell = cell_info[i][j]
        #             text = cell['text'] if not cell['is_empty'] else "&nbsp;"

        #             # 合并单元格属性
        #             rowspan_attr = f" rowspan='{merge_info[i][j]['rowspan']}'" if merge_info[i][j][
        #                                                                               'rowspan'] > 1 else ""
        #             colspan_attr = f" colspan='{merge_info[i][j]['colspan']}'" if merge_info[i][j][
        #                                                                               'colspan'] > 1 else ""

        #             # 单元格样式
        #             style_dict = cell['style'].copy()
        #             if i == 0:  # 表头样式
        #                 style_dict.update({
        #                     'font-weight': 'bold',
        #                     'font-size': '12pt',
        #                     'background-color': '#f6f8fa'
        #                 })

        #             # 将样式字典转换为CSS字符串
        #             style_str = '; '.join(f"{k}: {v}" for k, v in style_dict.items())
        #             style_item = f' style="{style_str}"' if style_enable else ''

        #             # 生成单元格
        #             tag = "th" if i == 0 else "td"
        #             html_table += f"<{tag}{style_item}{rowspan_attr}{colspan_attr}>{text}</{tag}>"

        #         html_table += "</tr>"

        #     html_table += "</table>"
        #     content.append(html_table)

    new_context = ""

    for data in content:
        new_context += data
    return new_context


def is_merged_cell(cell, processed_cells):
    """
    检查当前单元格是否已经被处理过（即是否是合并单元格的一部分）。
    """
    return cell in processed_cells

# 设置文本对齐方式
def text_alignment_normal(para, type=None):
    stype = ''
    if para.alignment:
        if para.alignment.value == 1:  # 居中
            stype += "text-align: center;"
        elif para.alignment.value == 2:  # 居右
            stype += "text-align: right;"
        elif para.alignment.value == 0:  # 居左
            stype += "text-align: left;"
    else:
        stype += "text-align: left;"

    # if para.paragraph_format.left_indent:

    #  暂时固定写死 不知道为什么有的没有取到缩进
    if type == 'Normal':
        stype += "text-indent: 2em"
    elif type == ' ':
        stype += "text-indent: 2em"
    elif type == 'List':
        stype += "text-indent: 2em"
    elif type == 'Toc':
        pass
    return stype

# 设置标题标签样式
def text_alignment_title(para, text_alignment_style, style_enable=False):
    level = int(para.style.name.split()[1])
    # 1 4 级别不加加粗
    if level in [1, 4]:
        style_item = f' style="{text_alignment_style + "text-indent: 2em;"}"' if style_enable else ''
        return f"""<h{level}{style_item}>{para.text}</h{level}>"""
    # 2  3 级别加粗
    elif level in [2, 3]:
        style_item = f' style="{text_alignment_style + "font-weight:bold;text-indent: 2em;"}"' if style_enable else ''
        return f"""<h{level}{style_item}">{para.text}</h{level}>"""


# 设置目录样式
def text_toc(para, style_enable=False):
    text = para.text
    level = para.style.name
    if "-" in text:
        page = text.split("-")[-2]

        text0 = "".join("".join(text.split("-")[:-1]).split(" ")[:-2])
    else:
        page = text.split()[-1]
        text0 = "".join(text.split()[:-1])

    # 缩进的px像素
    retract_px = (int(level.split()[1]) - 1) * 20
    # text0 = text.split(r"\n")[0]
    div_style_item = f' style="display: flex; justify-content: space-between; margin: 3px 0; margin-left: {retract_px}px; line-height: 1.5;"' if style_enable else ''
    span_style_item = f' style="flex-shrink: 0; white-space: nowrap;"' if style_enable else ''
    span_style_item1 = f' style="flex-grow: 1; border-bottom: 1px dotted #999; margin: 0 8px; position: relative; top: -3px;"' if style_enable else ''
    span_style_item2 = f' style="flex-shrink: 0;"' if style_enable else ''
    return f"""<div{div_style_item}><span{span_style_item}>{text0}</span><span{span_style_item1}> </span><span{span_style_item2}>{page}</span></div>"""


# 暂时不处理  有需要特定样式在进行处理   li
def text_list(para, type=None):
    pass


if __name__ == "__main__":
    docx_name_prefix = '1'
    docx = Path(__file__).parent/f'{docx_name_prefix}.docx'
    out_path = Path(__file__).parent/f'{docx_name_prefix}.html'
    # 处理docx文件
    time1 = time.time()
    content = docx2html(docx.resolve())
    # 将内容写入txt文件
    with open(out_path.resolve(), 'w', encoding='utf-8') as f:
        f.write(content)
    print("处理完成！", time.time() - time1)