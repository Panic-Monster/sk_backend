import os
from pathlib import Path
import time
import uuid
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.shared import Inches
from PIL import Image
import io
import re
from typing import IO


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


def save_table_to_html(table_html, table_title, output_dir):
    """Save table HTML to a separate file"""
    # Create output directory if it doesn't exist
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    # Clean the table title to use as filename
    clean_title = re.sub(r'[\\/*?:"<>|]', "_", table_title)
    filename = f"{clean_title}.html"
    filepath = os.path.join(output_dir, filename)

    # Create complete HTML document
    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{table_title}</title>
    <style>
        body {{
            font-family: 方正仿宋_GBK, serif;
            margin: 20px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            border: 1px solid black;
            margin: 10px 0;
        }}
        th, td {{
            border: 1px solid black;
            padding: 5px;
        }}
        .image-container {{
            display: flex;
            justify-content: center;
            align-items: center;
            gap: 10px;
            margin: 10px 0;
        }}
        .image-item {{
            text-align: center;
        }}
        sub {{ vertical-align: sub; font-size: smaller; }}
        sup {{ vertical-align: super; font-size: smaller; }}
    </style>
</head>
<body>
    <h2 style="text-align: center;">{table_title}</h2>
    {table_html}
</body>
</html>"""

    # Write to file
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(html_content)
    return filename


def get_formatted_text(run):
    """处理单个run的文本格式，保留粗体、斜体、下划线、上标、下标"""
    text = run.text
    if not text:
        return ""

    # 处理格式
    if run.bold:
        if "$" not in text:
            text = f"<b>{text}</b>"
    if run.italic:
        text = f"<i>{text}</i>"
    if run.underline:
        text = f"<u>{text}</u>"
    if run.font.subscript:
        text = f"<sub>{text}</sub>"
    if run.font.superscript:
        text = f"<sup>{text}</sup>"

    return text


def process_paragraph_text(para):
    """处理段落文本，保留所有格式（包括上标下标）"""
    formatted_parts = []
    for run in para.runs:
        formatted_text = get_formatted_text(run)
        if formatted_text:
            formatted_parts.append(formatted_text)
    return ''.join(formatted_parts)


def word_to_html(docx_path, images_dir, images_proxy, tables_dir):
    # 创建目录
    if not os.path.exists(images_dir):
        os.makedirs(images_dir)
    if not os.path.exists(tables_dir):
        os.makedirs(tables_dir)

    doc = Document(docx_path)
    content = ['<meta charset="UTF-8">',
               '<style>',
               '.image-container { display: flex; justify-content: center; align-items: center; gap: 10px; margin: 10px 0; }',
               '.image-item { text-align: center; }',
               'sub { vertical-align: sub; font-size: smaller; }',
               'sup { vertical-align: super; font-size: smaller; }',
               '</style>']
    image__logo_index = 0

    # 关键标志位（控制每个标题只处理一次）
    found_survey_record = False  # 现场勘察记录（第一个出现）
    found_calculation_book = False  # 计算书（第二个出现）
    found_highway_permit = False  # 跨越高速公路许可文件（第三个出现）
    table_count = 0

    # 处理所有元素（按文档原生顺序）
    for element in doc.element.body:
        # 处理段落
        if element.tag.endswith('p'):
            # 找到当前段落对象
            para_index = 0
            for i, para in enumerate(doc.paragraphs):
                if para._element == element:
                    para_index = i
                    break
            para = doc.paragraphs[para_index]
            formatted_text = process_paragraph_text(para)

            # 1. 优先处理三个核心标题（避免重复，每个标题只处理一次）
            is_core_title = False
            if para.style.name.startswith("Heading") and formatted_text.strip():
                # 1.1 现场勘察记录（第一个出现）
                if "现场勘察记录" in para.text and not found_survey_record:
                    found_survey_record = True
                    is_core_title = True
                    # 保留标题格式
                    text_alignment_normal_style = text_alignment_normal(para, 'Heading')
                    text_alignment_title_style = text_alignment_title(para, text_alignment_normal_style, formatted_text)
                    content.append(text_alignment_title_style)
                    # 插入占位符（只插一次）
                    content.append('<p style="text-align: center;">${现场勘察记录}</p>')

                # 1.2 计算书（第二个出现，在勘察记录之后）
                elif "计算书" in para.text and found_survey_record and not found_calculation_book:
                    found_calculation_book = True
                    is_core_title = True
                    # 保留标题格式
                    text_alignment_normal_style = text_alignment_normal(para, 'Heading')
                    text_alignment_title_style = text_alignment_title(para, text_alignment_normal_style, formatted_text)
                    content.append(text_alignment_title_style)
                    # 插入占位符（只插一次）
                    content.append('<p style="text-align: center;">${计算书}</p>')

                # 1.3 跨越高速公路许可文件（第三个出现，在计算书之后）
                elif "跨越高速公路许可文件" in para.text and found_calculation_book and not found_highway_permit:
                    found_highway_permit = True
                    is_core_title = True
                    # 保留标题格式
                    text_alignment_normal_style = text_alignment_normal(para, 'Heading')
                    text_alignment_title_style = text_alignment_title(para, text_alignment_normal_style, formatted_text)
                    content.append(text_alignment_title_style)
                    # 插入占位符（只插一次）
                    content.append('<p style="text-align: center;">${跨越高速公路许可文件}</p>')

            # 2. 处理非核心标题的段落（避免重复处理）
            if not is_core_title:
                # 2.1 处理标题前的图片（只在第一个核心标题前处理）
                if not found_survey_record and not found_calculation_book and not found_highway_permit:
                    images_in_paragraph = []
                    for run in para.runs:
                        if run._element.find('.//pic:pic', {
                            'pic': 'http://schemas.openxmlformats.org/drawingml/2006/picture'}) is not None:
                            image_caption = ""
                            for rel in doc.part.rels.values():
                                if "image" in rel.reltype and rel.rId in run._element.xpath('.//a:blip/@r:embed'):
                                    image_data = rel.target_part.blob
                                    image = Image.open(io.BytesIO(image_data))
                                    if i + 1 < len(doc.paragraphs):
                                        next_para = doc.paragraphs[i + 1]
                                        image_caption = next_para.text.strip().split(" ")[-1]
                                        cleaned_text = re.sub(r'\${.*?}|～', '', image_caption)
                                        image__logo_index += 1
                            image_style = f"max-width: {image.width / 2}px; max-height: {image.height / 2}px; height: auto;"
                            image_name = f'{cleaned_text}.png' if cleaned_text else f'logo_{image__logo_index}.png'
                            image_path = os.path.join(images_dir, image_name)
                            image_url = f'{images_proxy}/{image_name}'
                            image.save(image_path, format='PNG')
                            image.close()

                            images_in_paragraph.append({
                                'style': image_style,
                                'url': image_url,
                                'name': image_name,
                                'caption': cleaned_text
                            })

                    # 渲染图片
                    if images_in_paragraph:
                        if len(images_in_paragraph) > 1:
                            content.append('<div class="image-container">')
                            for img_info in images_in_paragraph:
                                if "logo" in img_info['name']:
                                    content.append(
                                        f"""<div class="image-item"><img style="{img_info['style']}" src="{img_info['url']}" alt="Image"></div>""")
                                elif "公式" in img_info['caption']:
                                    continue
                                else:
                                    content.append(
                                        f"""<div class="image-item"><img style="{img_info['style']}" src="{img_info['url']}" alt="Image"></div>""")
                            content.append('</div>')
                        else:
                            img_info = images_in_paragraph[0]
                            if "logo" in img_info['name']:
                                content.append(
                                    f"""<div style="text-align: center"><img style="{img_info['style']}" src="{img_info['url']}" alt="Image"></div>""")
                            elif "公式" in img_info['caption']:
                                continue
                            else:
                                content.append(
                                    f"""<div style="text-align: center;"><img style="{img_info['style']}" src="{img_info['url']}" alt="Image"></div>""")

                # 2.2 处理标题前的普通文本（非核心标题）
                if not found_survey_record and not found_calculation_book and not found_highway_permit:
                    if formatted_text.strip() or para.text.strip():
                        if para.style.name == "Normal":
                            text_alignment_normal_style = text_alignment_normal(para, 'Normal')
                            if "年      月     日" in para.text:
                                formatted_text = formatted_text.replace(" ", "_")
                            text = f"""<p style=\"{text_alignment_normal_style}\">{formatted_text}</p>"""
                        elif para.style.name.startswith("Heading"):  # 其他非核心标题
                            text_alignment_normal_style = text_alignment_normal(para, 'Heading')
                            text_alignment_title_style = text_alignment_title(para, text_alignment_normal_style,
                                                                              formatted_text)
                            text = text_alignment_title_style
                        elif para.style.name.startswith("List"):
                            text_alignment_normal_style = text_alignment_normal(para, 'List')
                            text = f"""<p style=\"{text_alignment_normal_style}\">{formatted_text}</p>"""
                        else:
                            text_alignment_normal_style = text_alignment_normal(para, '')
                            text = f"""<p style=\"{text_alignment_normal_style}\">{formatted_text}</p>"""
                        content.append(text)

                # # 2.3 处理三个核心标题之间的普通文本（如果有）
                # elif found_survey_record and not found_highway_permit:
                #     if formatted_text.strip() or para.text.strip():
                #         if para.style.name == "Normal":
                #             text_alignment_normal_style = text_alignment_normal(para, 'Normal')
                #             text = f"""<p style=\"{text_alignment_normal_style}\">{formatted_text}</p>"""
                #         elif para.style.name.startswith("Heading"):  # 其他非核心标题
                #             text_alignment_normal_style = text_alignment_normal(para, 'Heading')
                #             text_alignment_title_style = text_alignment_title(para, text_alignment_normal_style, formatted_text)
                #             text = text_alignment_title_style
                #         else:
                #             text_alignment_normal_style = text_alignment_normal(para, '')
                #             text = f"""<p style=\"{text_alignment_normal_style}\">{formatted_text}</p>"""
                #         content.append(text)
        # 处理表格（只在三个标题之前处理表格）
        elif element.tag.endswith(
                'tbl') and not found_calculation_book and not found_highway_permit and not found_survey_record:
            # 使用表格的XML元素来查找对应的表格对象
            table_index = 0
            for i, table in enumerate(doc.tables):
                if table._element == element:
                    table_index = i
                    break

            # 获取表格上方的文字（前一个段落）
            table_caption = ""
            # 获取当前元素在文档中的位置
            element_index = list(doc.element.body).index(element)
            if element_index > 0:
                # 获取前一个元素
                prev_element = doc.element.body[element_index - 1]
                if prev_element.tag.endswith('p'):
                    # 找到对应的段落对象
                    for para in doc.paragraphs:
                        if para._element == prev_element:
                            table_caption = para.text.strip()
                            break

            # 如果找到表格标题，使用它作为占位符
            if "跨越架尺寸相关参数" in table_caption or "封顶网数量" in table_caption or "施工工器具表" in table_caption:
                cleaned_name = table_caption.split(" ")[-1]
                cleaned_text = "${" + cleaned_name + "}"

                # 生成表格HTML
                table = doc.tables[table_index]
                row_count = len(table.rows)
                col_count = max(len(row.cells) for row in table.rows) if row_count > 0 else 0

                # 创建HTML表格
                html_table = "<table border='1' style='width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;'>"

                # 初始化单元格信息矩阵
                cell_info = [[{
                    'text': '',
                    'rowspan': 1,
                    'colspan': 1,
                    'is_merged': False,
                    'is_empty': True,
                    'style': {}
                } for _ in range(col_count)] for _ in range(row_count)]

                def get_cell_text(cell):
                    """获取单元格文本，保留格式信息"""
                    text_parts = []
                    for paragraph in cell.paragraphs:
                        paragraph_text = []
                        for run in paragraph.runs:
                            run_text = get_formatted_text(run)
                            paragraph_text.append(run_text)
                        text_parts.append(''.join(paragraph_text))
                    return ' '.join(text_parts).strip()

                def get_cell_style(cell):
                    """获取单元格样式，包括文本格式"""
                    style = {
                        'font-family': '方正仿宋_GBK, serif',
                        'font-size': '10.5pt',
                        'padding': '5px',
                        'text-align': 'center'
                    }

                    # 获取对齐方式
                    if cell.paragraphs:
                        para = cell.paragraphs[0]
                        if para.alignment == WD_PARAGRAPH_ALIGNMENT.LEFT:
                            style['text-align'] = 'left'
                        elif para.alignment == WD_PARAGRAPH_ALIGNMENT.RIGHT:
                            style['text-align'] = 'right'
                        elif para.alignment == WD_PARAGRAPH_ALIGNMENT.CENTER:
                            style['text-align'] = 'center'

                    return style

                # 填充单元格内容和样式
                processed_cells = {}  # tc -> (text, style)
                for i, row in enumerate(table.rows):
                    for j, cell in enumerate(row.cells):
                        if cell._tc not in processed_cells:
                            processed_cells[cell._tc] = (get_cell_text(cell), get_cell_style(cell))
                        text, style = processed_cells[cell._tc]
                        cell_info[i][j] = {
                            'text': text,
                            'rowspan': 1,
                            'colspan': 1,
                            'is_merged': False,
                            'is_empty': not bool(text),
                            'style': style
                        }

                # 使用新的合并检测函数
                merge_info = detect_merged_cells(table, row_count, col_count)

                # 生成HTML表格
                for i in range(row_count):
                    html_table += "<tr>"
                    for j in range(col_count):
                        if merge_info[i][j]['is_merged']:
                            continue

                        cell = cell_info[i][j]
                        text = cell['text'] if not cell['is_empty'] else "&nbsp;"

                        # 合并单元格属性
                        rowspan_attr = f" rowspan='{merge_info[i][j]['rowspan']}'" if merge_info[i][j][
                                                                                          'rowspan'] > 1 else ""
                        colspan_attr = f" colspan='{merge_info[i][j]['colspan']}'" if merge_info[i][j][
                                                                                          'colspan'] > 1 else ""

                        # 单元格样式
                        style_dict = cell['style'].copy()
                        if i == 0:  # 表头样式
                            style_dict.update({
                                'font-weight': 'bold',
                                'font-size': '12pt',
                                'background-color': '#f6f8fa'
                            })

                        # 将样式字典转换为CSS字符串
                        style_str = '; '.join(f"{k}: {v}" for k, v in style_dict.items())

                        # 生成单元格
                        tag = "th" if i == 0 else "td"
                        html_table += f"<{tag} style='{style_str}'{rowspan_attr}{colspan_attr}>{text}</{tag}>"

                    html_table += "</tr>"

                html_table += "</table>"

                # 保存表格到单独的HTML文件
                table_filename = save_table_to_html(html_table, cleaned_name, tables_dir)

                # 在主要内容中添加表格引用
                content.append(
                    f"""<div style="text-align: center;">{cleaned_text}</div>""")
            else:
                # 使用表格的XML元素来查找对应的表格对象
                table_index = 0
                for i, table in enumerate(doc.tables):
                    if table._element == element:
                        table_index = i
                        break

                table = doc.tables[table_index]

                # 获取实际的行列数（考虑合并单元格）
                row_count = len(table.rows)
                col_count = max(len(row.cells) for row in table.rows) if row_count > 0 else 0

                # 创建HTML表格
                html_table = "<table border='1' style='width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;'>"

                # 初始化单元格信息矩阵
                cell_info = [[{
                    'text': '',
                    'rowspan': 1,
                    'colspan': 1,
                    'is_merged': False,
                    'is_empty': True,
                    'style': {}
                } for _ in range(col_count)] for _ in range(row_count)]

                def get_cell_text(cell):
                    """获取单元格文本，保留格式信息"""
                    text_parts = []
                    for paragraph in cell.paragraphs:
                        paragraph_text = []
                        for run in paragraph.runs:
                            run_text = get_formatted_text(run)
                            paragraph_text.append(run_text)
                        text_parts.append(''.join(paragraph_text))
                    return ' '.join(text_parts).strip()

                def get_cell_style(cell):
                    """获取单元格样式，包括文本格式"""
                    style = {
                        'font-family': '方正仿宋_GBK, serif',
                        'font-size': '10.5pt',
                        'padding': '5px',
                        'text-align': 'center'
                    }

                    # 获取对齐方式
                    if cell.paragraphs:
                        para = cell.paragraphs[0]
                        if para.alignment == WD_PARAGRAPH_ALIGNMENT.LEFT:
                            style['text-align'] = 'left'
                        elif para.alignment == WD_PARAGRAPH_ALIGNMENT.RIGHT:
                            style['text-align'] = 'right'
                        elif para.alignment == WD_PARAGRAPH_ALIGNMENT.CENTER:
                            style['text-align'] = 'center'

                    return style

                # 填充单元格内容和样式
                processed_cells = {}  # tc -> (text, style)
                for i, row in enumerate(table.rows):
                    for j, cell in enumerate(row.cells):
                        if cell._tc not in processed_cells:
                            processed_cells[cell._tc] = (get_cell_text(cell), get_cell_style(cell))
                        text, style = processed_cells[cell._tc]
                        cell_info[i][j] = {
                            'text': text,
                            'rowspan': 1,
                            'colspan': 1,
                            'is_merged': False,
                            'is_empty': not bool(text),
                            'style': style
                        }

                # 使用新的合并检测函数
                merge_info = detect_merged_cells(table, row_count, col_count)

                # 生成HTML表格
                for i in range(row_count):
                    html_table += "<tr>"
                    for j in range(col_count):
                        if merge_info[i][j]['is_merged']:
                            continue

                        cell = cell_info[i][j]
                        text = cell['text'] if not cell['is_empty'] else "&nbsp;"

                        # 合并单元格属性
                        rowspan_attr = f" rowspan='{merge_info[i][j]['rowspan']}'" if merge_info[i][j][
                                                                                          'rowspan'] > 1 else ""
                        colspan_attr = f" colspan='{merge_info[i][j]['colspan']}'" if merge_info[i][j][
                                                                                          'colspan'] > 1 else ""

                        # 单元格样式
                        style_dict = cell['style'].copy()
                        if i == 0:  # 表头样式
                            style_dict.update({
                                'font-weight': 'bold',
                                'font-size': '12pt',
                                'background-color': '#f6f8fa'
                            })

                        # 将样式字典转换为CSS字符串
                        style_str = '; '.join(f"{k}: {v}" for k, v in style_dict.items())

                        # 生成单元格
                        tag = "th" if i == 0 else "td"
                        html_table += f"<{tag} style='{style_str}'{rowspan_attr}{colspan_attr}>{text}</{tag}>"

                    html_table += "</tr>"

                html_table += "</table>"
                content.append(html_table)
    new_context = ""

    for data in content:
        new_context += data
    # 生成现场勘察记录后内容的HTML
    survey_html_path = os.path.join(tables_dir, f'现场勘察记录.html')

    def image_enable_callback(g_opts, contents, type):
        # return False
        content = ''.join(contents)
        # 检查是否已经遇到"计算书"标题
        if '计算书' in content:
            return False  # 遇到计算书，跳过不处理
        if '现场勘察记录' in content and type == '<table>':
            if type == '<table>':
                return True
            elif type == '</table>':
                return False
            else:
                return True
        return False

    # 注意：这里需要定义docx2html_speed函数（已在下方定义）
    html_content = docx2html_speed(str(docx_path), images_dir, image_enable_callback=image_enable_callback)

    with open(survey_html_path, "w", encoding="utf-8") as f:
        f.write(html_content)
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

    # 暂时固定写死 不知道为什么有的没有取到缩进
    if type == 'Normal':
        stype += "text-indent: 2em;"
    elif type == ' ':
        stype += "text-indent: 2em;"
    elif type == 'List':
        stype += "text-indent: 2em;"
    elif type == 'Toc':
        pass
    return stype


# 设置标题标签样式（修改为接收格式化后的文本）
def text_alignment_title(para, text_alignment_style, formatted_text):
    level = int(para.style.name.split()[1])

    # 1 4 级别不加加粗
    if level in [1, 4]:
        text_alignment_style += "text-indent: 2em;"
        return f"""<h{level} style="{text_alignment_style}">{formatted_text}</h{level}>"""
    # 2 3 级别加粗（如果原有文本没有加粗，这里添加）
    elif level in [2, 3]:
        # 检查formatted_text是否已经有bold标签
        if '<b>' not in formatted_text and '</b>' not in formatted_text:
            text_alignment_style += "font-weight:bold; text-indent: 2em;"
            return f"""<h{level} style="{text_alignment_style}">{formatted_text}</h{level}>"""
        else:
            text_alignment_style += "text-indent: 2em;"
            return f"""<h{level} style="{text_alignment_style}">{formatted_text}</h{level}>"""


# 设置目录样式
def text_toc(para):
    text = para.text
    level = para.style.name
    if "-" in text:
        page = text.split("-")[-2]
        text0 = "".join("".join(text.split("-")[:-1]).split(" ")[:-2])
    else:
        page = text.split()[-1]
        text0 = "".join(text.split()[:-1])

    # 处理目录文本中的格式
    formatted_text0 = process_paragraph_text(para).replace(page, '').strip()

    # 缩进的px像素
    retract_px = (int(level.split()[1]) - 1) * 20
    return f"""<div style="display: flex; justify-content: space-between; margin: 3px 0; margin-left: {retract_px}px; line-height: 1.5;"><span style="flex-shrink: 0; white-space: nowrap;">{formatted_text0}</span><span style="flex-grow: 1; border-bottom: 1px dotted #999; margin: 0 8px; position: relative; top: -3px;"> </span><span style="flex-shrink: 0;">{page}</span></div>"""


# 暂时不处理  有需要特定样式在进行处理   li
def text_list(para, type=None):
    pass


def sum_row(row_idx, col_idx, cid, cell_map, row_count):
    total = 0
    for i in range(row_idx + 1, row_count):
        if cell_map.get((i, col_idx)) == cid:
            total += 1
        else:
            return total
    return total


def sum_col(row_idx, col_idx, cid, cell_map, col_count):
    total = 0
    for j in range(col_idx + 1, col_count):
        if cell_map.get((row_idx, j)) == cid:
            total += 1
        else:
            return total
    return total


def detect_merged_cells_fast(table, g_opts: dict):
    # (row_id, col_id): cell_id
    cell_map = {}
    # cell_id: (row_id, col_id)
    cell_id_map = {}

    row_count = len(table.rows)
    col_count = max(len(row.cells) for row in table.rows) if row_count else 0

    merge_info = [[{'rowspan': 1, 'colspan': 1, 'is_merged': False} for _ in range(col_count)] for _ in
                  range(row_count)]

    for r_idx, row in enumerate(table.rows):
        for c_idx, cell in enumerate(row.cells):
            # 添加 _id 属性
            if not hasattr(cell, '_id'):
                setattr(cell, '_id', g_opts['cell_id'])
                g_opts['cell_id'] = g_opts['cell_id'] + 1
            cell_map[(r_idx, c_idx)] = getattr(cell, '_id')
            if getattr(cell, '_id') not in cell_id_map:
                cell_id_map[getattr(cell, '_id')] = (r_idx, c_idx)

    for (r_idx, c_idx), cid in cell_map.items():
        top_left = cell_id_map[cid]
        if top_left != (r_idx, c_idx):
            merge_info[r_idx][c_idx]['is_merged'] = True
        else:
            rowspan = sum_row(r_idx, c_idx, cid, cell_map, row_count)
            colspan = sum_col(r_idx, c_idx, cid, cell_map, col_count)
            merge_info[r_idx][c_idx]['rowspan'] += rowspan
            merge_info[r_idx][c_idx]['colspan'] += colspan

    return merge_info


def extract_images_from_cell(cell, images_dir, doc, g_opts: dict = {}):
    # 查找所有图片节点
    img_htmls = []
    if not g_opts['image_enable']:
        return img_htmls

    for blip in cell._element.xpath('.//*[local-name()="blip"]'):
        rId = blip.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed')
        if rId and rId in doc.part.rels:
            rel = doc.part.rels[rId]
            image_data = rel.target_part.blob
            image = Image.open(io.BytesIO(image_data))
            image_style = f"max-width: {image.width / 2}px; max-height: {image.height / 2}px; height: auto;"
            image_name = f"survey_{g_opts['image_index']}.png"
            g_opts['image_index'] += 1
            image_path = Path(images_dir) / image_name
            image.save(image_path, format='PNG')
            image.close()
            img_htmls.append(f"""<img style="{image_style}" src="{image_path}" alt="Image">""")
    return img_htmls


def get_cell_text(cell, images_dir, cell_cache, doc=None, g_opts: dict = {}):
    if hasattr(cell, '_id') and getattr(cell, '_id') in cell_cache:
        return cell_cache[getattr(cell, '_id')]
    img_htmls = extract_images_from_cell(cell, images_dir, doc, g_opts)
    # 先插入图片，再插入文本
    text_parts = []
    if img_htmls:
        text_parts.extend(img_htmls)
    # 下面是原有的文本提取
    for para in cell.paragraphs:
        paragraph_text = []
        for run in para.runs:
            txt = get_formatted_text(run)
            paragraph_text.append(txt)
        text_parts.append(''.join(paragraph_text))
    final_text = ''.join(text_parts).strip()
    cell_cache[getattr(cell, '_id')] = final_text
    return final_text


def get_cell_style(cell):
    style = {
        'font-family': '方正仿宋_GBK, serif',
        'font-size': '10.5pt',
        'padding': '5px',
        'text-align': 'center'
    }
    if cell.paragraphs:
        para = cell.paragraphs[0]
        if para.alignment == WD_PARAGRAPH_ALIGNMENT.LEFT:
            style['text-align'] = 'left'
        elif para.alignment == WD_PARAGRAPH_ALIGNMENT.RIGHT:
            style['text-align'] = 'right'
        elif para.alignment == WD_PARAGRAPH_ALIGNMENT.CENTER:
            style['text-align'] = 'center'
    return style


def docx2html(docx: str | IO[bytes], images_dir: str = '', filename: str = '', style_enable=False,
              image_enable_callback=lambda: False):
    if isinstance(docx, str):
        filename = os.path.basename(docx)
    doc = Document(docx)
    content = ['<meta charset="UTF-8">',
               f'<title>现场勘察记录</title>',
               '<style>',
               '.image-container { display: flex; justify-content: center; align-items: center; gap: 10px; margin: 10px 0; }',
               '.image-item { text-align: center; }',
               'sub { vertical-align: sub; font-size: smaller; }',
               'sup { vertical-align: super; font-size: smaller; }',
               '</style>']

    para_map = {p._element: p for p in doc.paragraphs}
    table_map = {t._element: t for t in doc.tables}
    cell_cache = {}
    g_opts = {
        'cell_id': 0,
        'image_index': 0,
        'image_enable': False,
    }

    found_title = False  # 标志是否找到"现场勘察记录"标题
    found_calculation_book = False  # 标志是否找到"计算书"标题
    found_highway_permit = False  # 新增：标志是否找到"跨越高速公路许可文件"标题

    content.append(f"<h1 style='text-align: left;text-indent: 2em;'>现场勘察记录</h1>")
    for element in doc.element.body:
        # 如果已找到"计算书"标题，跳过后续处理
        if found_calculation_book:
            break

        if not found_title:
            if element.tag.endswith('p'):
                para = para_map.get(element, None)
                if para and para.text.strip():
                    # 同时检查三个标题
                    if para.style.name.startswith("Heading") and "现场勘察记录" in para.text.strip():
                        found_title = True
                    elif para.style.name.startswith("Heading") and "跨越高速公路许可文件" in para.text.strip():
                        found_highway_permit = True
                    elif para.style.name.startswith("Heading") and "计算书" in para.text.strip():
                        found_calculation_book = True
            continue  # 没找到目标标题前，跳过后续处理

        # 下面的内容只会在找到目标标题后执行
        if element.tag.endswith('p'):
            para = para_map.get(element, None)
            if para and para.text.strip():
                # 检查是否是"计算书"标题
                if para.style.name.startswith("Heading") and "计算书" in para.text.strip():
                    found_calculation_book = True
                    continue  # 跳过这个标题本身
                # 检查是否是"跨越高速公路许可文件"标题
                elif para.style.name.startswith("Heading") and "跨越高速公路许可文件" in para.text.strip():
                    found_highway_permit = True
                    continue  # 跳过这个标题本身

                align_style = text_alignment_normal(para, para.style.name) if style_enable else ''
                style_attr = f' style="{align_style}"' if style_enable else ''
                formatted_text = process_paragraph_text(para)
                if para.style.name.startswith("Heading"):
                    content.append(text_alignment_title(para, align_style, formatted_text))
                else:
                    content.append(f"<p{style_attr}>{formatted_text}</p>")
                g_opts['image_enable'] = image_enable_callback(g_opts, content, '<p>')

            if not g_opts['image_enable']:
                continue

            # 收集当前段落中的所有图片
            images_in_paragraph = []
            for run in para.runs:
                if run._element.find('.//pic:pic',
                                     {'pic': 'http://schemas.openxmlformats.org/drawingml/2006/picture'}) is not None:
                    # 获取图片数据
                    image_caption = ""
                    for rel in doc.part.rels.values():
                        if "image" in rel.reltype and rel.rId in run._element.xpath('.//a:blip/@r:embed'):
                            image_data = rel.target_part.blob
                            image = Image.open(io.BytesIO(image_data))
                            i = para_index  # 使用之前获取的段落索引
                            if i + 1 < len(doc.paragraphs):  # 确保不是最后一个段落
                                next_para = doc.paragraphs[i + 1]
                                image_caption = next_para.text.strip().split(" ")[-1]
                                cleaned_text = re.sub(r'\${.*?}|～', '', image_caption)
                                g_opts['image_index'] += 1
                    image_style = f"max-width: {image.width / 2}px; max-height: {image.height / 2}px; height: auto;"
                    image_name = f'{cleaned_text}.png' if cleaned_text else f"survey_{g_opts['image_index']}.png"
                    image_path = Path(images_dir) / image_name
                    image.save(image_path, format='PNG')
                    image.close()

                    images_in_paragraph.append({
                        'style': image_style,
                        'url': str(image_path),
                        'caption': cleaned_text
                    })

            # 处理段落中的图片
            if images_in_paragraph:
                if len(images_in_paragraph) > 1:
                    content.append('<div class="image-container">')
                    for img_info in images_in_paragraph:
                        content.append(
                            f"""<div class="image-item"><img style="{img_info['style']}" src="{img_info['url']}" alt="Image"><br>{img_info['caption']}</div>""")
                    content.append('</div>')
                else:
                    img_info = images_in_paragraph[0]
                    content.append(
                        f"""<div style="text-align: center"><img style="{img_info['style']}" src="{img_info['url']}" alt="Image"><br>{img_info['caption']}</div>""")

                g_opts['image_enable'] = image_enable_callback(g_opts, content, '<img>')
        elif element.tag.endswith('tbl'):
            table = table_map.get(element)
            if not table:
                continue

            row_count = len(table.rows)
            col_count = max(len(row.cells) for row in table.rows) if row_count else 0
            merge_info = detect_merged_cells_fast(table, g_opts)
            table_style = ' style="width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;"' if style_enable else ''
            g_opts['image_enable'] = image_enable_callback(g_opts, content, '<table>')
            html_table = f'<table border="1"{table_style}>'
            for i in range(row_count):
                html_table += "<tr>"
                for j in range(col_count):
                    if merge_info[i][j]['is_merged']:
                        continue
                    try:
                        cell = table.rows[i].cells[j]
                    except IndexError:
                        continue
                    # 添加 _id 属性
                    if not hasattr(cell, '_id'):
                        setattr(cell, '_id', g_opts['cell_id'])
                        g_opts['cell_id'] = g_opts['cell_id'] + 1

                    text = get_cell_text(cell, images_dir, cell_cache, doc, g_opts) or "&nbsp;"
                    rowspan = merge_info[i][j]['rowspan']
                    colspan = merge_info[i][j]['colspan']
                    rowspan_attr = f" rowspan='{rowspan}'" if rowspan > 1 else ""
                    colspan_attr = f" colspan='{colspan}'" if colspan > 1 else ""
                    style_dict = get_cell_style(cell)
                    if i == 0:
                        style_dict.update({
                            'font-weight': 'bold',
                            'font-size': '12pt',
                            'background-color': '#f6f8fa'
                        })
                    style_str = '; '.join(f"{k}: {v}" for k, v in style_dict.items())
                    style_attr = f' style="{style_str}"' if style_enable else ''
                    tag = "th" if i == 0 else "td"
                    html_table += f"<{tag}{style_attr}{rowspan_attr}{colspan_attr}>{text}</{tag}>"
                html_table += "</tr>"
            html_table += "</table>"
            g_opts['image_enable'] = image_enable_callback(g_opts, content, '</table>')
            content.append(html_table)
    return ''.join(content)


# 测试用例
def docx2html_speed(docx_path, images_dir, image_enable_callback):
    start = time.time()
    html = docx2html(docx_path, images_dir, style_enable=False, image_enable_callback=image_enable_callback)
    end = time.time()
    print(f"Processed {docx_path} in {end - start:.3f} seconds.")
    return html


def ensure_dir(p: Path):
    if not p.exists():
        p.mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    # 1) 项目根路径与目录定位
    templates_dir = Path('templates').resolve()
    out_dir = Path('app/static').resolve()
    print(f"[INFO] templates_dir = {templates_dir}")
    print(f"[INFO] out_dir       = {out_dir}")

    ensure_dir(out_dir)

    # 2) 批量遍历所有 .docx
    docx_files = sorted(templates_dir.glob("*.docx"))
    if not docx_files:
        print("[WARN] 未找到任何 .docx 文件")
        raise SystemExit(0)

    total = len(docx_files)
    ok = 0
    fail = []

    t0 = time.time()
    for i, docx_path in enumerate(docx_files, 1):
        docx_name_prefix = docx_path.stem  # 不带扩展名的文件名
        print(f"\n[{i}/{total}] ▶ 处理：{docx_name_prefix}.docx")

        # 3) 针对每个 docx 设置输出路径s
        out_path = out_dir / f"{docx_name_prefix}.html"
        images_dir = out_dir / "images" / docx_name_prefix
        tables_dir = out_dir / "tables" / docx_name_prefix
        images_proxy = f"/static/images/{docx_name_prefix}"

        ensure_dir(images_dir)
        ensure_dir(tables_dir)

        t1 = time.time()
        try:
            content = word_to_html(docx_path, images_dir, images_proxy, tables_dir)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(content)
            ok += 1
            print(f"[OK] 生成：{out_path}  耗时：{time.time() - t1:.2f}s")
        except Exception as e:
            fail.append((docx_path.name, str(e)))
            print(f"[ERR] 失败：{docx_path.name}  -> {e}")

    # 4) 汇总
    print("\n====== 总结 ======")
    print(f"总计：{total}，成功：{ok}，失败：{len(fail)}，总耗时：{time.time() - t0:.2f}s")
    if fail:
        print("失败列表：")
        for name, msg in fail:
            print(f" - {name}: {msg}")