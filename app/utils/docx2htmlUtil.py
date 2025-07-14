import os
from pathlib import Path
from typing import IO
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
import time

def sum_row(row_idx, col_idx, cid, cell_map, row_count):
    # rowspan = sum(1 for i in range(row_idx + 1, row_count) if cell_map.get((i, col_idx)) == cid)
    # colspan = sum(1 for j in range(col_idx + 1, col_count) if cell_map.get((row_idx, j)) == cid)
    total = 0
    for i in range(row_idx + 1, row_count):
        if cell_map.get((i, col_idx)) == cid:
            total += 1
        else:
            return total
    return total
        
def sum_col(row_idx, col_idx, cid, cell_map, col_count):
    # rowspan = sum(1 for i in range(row_idx + 1, row_count) if cell_map.get((i, col_idx)) == cid)
    # colspan = sum(1 for j in range(col_idx + 1, col_count) if cell_map.get((row_idx, j)) == cid)
    total = 0
    for j in range(col_idx + 1, col_count):
        if cell_map.get((row_idx, j)) == cid:
            total += 1
        else:
            return total
    return total
    
def detect_merged_cells_fast(table, opts):
    g_cell_id, = opts
    # (row_id, col_id): cell_id
    cell_map = {}
    # cell_id: (row_id, col_id)
    cell_id_map = {}

    row_count = len(table.rows)
    col_count = max(len(row.cells) for row in table.rows) if row_count else 0

    merge_info = [[{'rowspan': 1, 'colspan': 1, 'is_merged': False} for _ in range(col_count)] for _ in range(row_count)]

    for r_idx, row in enumerate(table.rows):
        for c_idx, cell in enumerate(row.cells):
            # cid = id(cell._tc)
            # cell_map[(r_idx, c_idx)] = cid
            # if cid not in cell_id_map:
            #     cell_id_map[cid] = (r_idx, c_idx)
            # 添加 _id 属性
            if not hasattr(cell, '_id'):
                setattr(cell, '_id', g_cell_id)
                g_cell_id = g_cell_id + 1
            cell_map[(r_idx, c_idx)] = getattr(cell, '_id')
            if getattr(cell, '_id') not in cell_id_map:
                cell_id_map[getattr(cell, '_id')] = (r_idx, c_idx)

    for (r_idx, c_idx), cid in cell_map.items():
        top_left = cell_id_map[cid]
        if top_left != (r_idx, c_idx):
            merge_info[r_idx][c_idx]['is_merged'] = True
        else:
            # rowspan = sum(1 for i in range(r_idx + 1, row_count) if cell_map.get((i, c_idx)) == cid)
            # colspan = sum(1 for j in range(c_idx + 1, col_count) if cell_map.get((r_idx, j)) == cid)
            rowspan = sum_row(r_idx, c_idx, cid, cell_map, row_count)
            colspan = sum_col(r_idx, c_idx, cid, cell_map, col_count)
            merge_info[r_idx][c_idx]['rowspan'] += rowspan
            merge_info[r_idx][c_idx]['colspan'] += colspan

    return merge_info

# def detect_merged_cells_fast(table, row_count, col_count):
#     """Detect merged cells from the table's XML structure"""
#     merge_info = [[{'rowspan': 1, 'colspan': 1, 'is_merged': False} for _ in range(col_count)] for _ in
#                   range(row_count)]

#     for r in range(row_count):
#         for c in range(col_count):
#             if merge_info[r][c]['is_merged']:
#                 continue

#             # 安全访问
#             if c >= len(table.rows[r].cells):
#                 continue
#             cell = table.rows[r].cells[c]

#             # Rowspan
#             rowspan = 1
#             for i in range(r + 1, row_count):
#                 try:
#                     if c < len(table.rows[i].cells) and table.rows[i].cells[c]._tc is cell._tc:
#                         rowspan += 1
#                     else:
#                         break
#                 except IndexError:
#                     break

#             # Colspan
#             colspan = 1
#             for j in range(c + 1, col_count):
#                 try:
#                     if j < len(table.rows[r].cells) and table.rows[r].cells[j]._tc is cell._tc:
#                         colspan += 1
#                     else:
#                         break
#                 except IndexError:
#                     break

#             if rowspan > 1 or colspan > 1:
#                 merge_info[r][c]['rowspan'] = rowspan
#                 merge_info[r][c]['colspan'] = colspan
#                 for i in range(r, r + rowspan):
#                     for j in range(c, c + colspan):
#                         if i == r and j == c:
#                             continue
#                         if i < row_count and j < col_count:
#                             merge_info[i][j]['is_merged'] = True

#     return merge_info

def text_alignment_normal(para, type=None):
    stype = ''
    if para.alignment:
        if para.alignment.value == 1:
            stype += "text-align: center;"
        elif para.alignment.value == 2:
            stype += "text-align: right;"
        elif para.alignment.value == 0:
            stype += "text-align: left;"
    else:
        stype += "text-align: left;"

    if type in ['Normal', ' ', 'List']:
        stype += "text-indent: 2em"
    return stype

def text_alignment_title(para, text_alignment_style, style_enable=False):
    level = int(para.style.name.split()[1])
    if level in [1, 4]:
        style_item = f' style="{text_alignment_style + "text-indent: 2em;"}"' if style_enable else ''
        return f"""<h{level}{style_item}>{para.text}</h{level}>"""
    elif level in [2, 3]:
        style_item = f' style="{text_alignment_style + "font-weight:bold;text-indent: 2em;"}"' if style_enable else ''
        return f"""<h{level}{style_item}">{para.text}</h{level}>"""

def docx2html(docx: str | IO[bytes], filename: str = '', style_enable=False):
    if isinstance(docx, str):
        filename = os.path.basename(docx)
    doc = Document(docx)
    content = ['<meta charset="UTF-8">', f'<title>{filename}</title>']

    para_map = {p._element: p for p in doc.paragraphs}
    table_map = {t._element: t for t in doc.tables}
    cell_cache = {}
    g_cell_id = 0

    for element in doc.element.body:
        if element.tag.endswith('p'):
            para = para_map.get(element, None)
            if para and para.text.strip():
                align_style = text_alignment_normal(para, para.style.name) if style_enable else ''
                style_attr = f' style="{align_style}"' if style_enable else ''
                if para.style.name.startswith("Heading"):
                    content.append(text_alignment_title(para, align_style, style_enable))
                else:
                    content.append(f"<p{style_attr}>{para.text}</p>")
        elif element.tag.endswith('tbl'):
            table = table_map.get(element)
            if not table:
                continue

            row_count = len(table.rows)
            col_count = max(len(row.cells) for row in table.rows) if row_count else 0
            merge_info = detect_merged_cells_fast(table, (g_cell_id,))
            # merge_info = detect_merged_cells_fast(table, row_count, col_count)
            table_style = ' style="width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;"' if style_enable else ''
            html_table = f'<table border="1"{table_style}>'

            def get_cell_text(cell):
                # if id(cell._tc) in cell_cache:
                #     return cell_cache[id(cell._tc)]
                if hasattr(cell, '_id') and getattr(cell, '_id') in cell_cache:
                    return cell_cache[getattr(cell, '_id')]
                text_parts = []
                for para in cell.paragraphs:
                    paragraph_text = []
                    for run in para.runs:
                        txt = run.text
                        if run.bold:
                            txt = f"<b>{txt}</b>"
                        if run.italic:
                            txt = f"<i>{txt}</i>"
                        if run.underline:
                            txt = f"<u>{txt}</u>"
                        if run.font.subscript:
                            txt = f"<sub>{txt}</sub>"
                        if run.font.superscript:
                            txt = f"<sup>{txt}</sup>"
                        paragraph_text.append(txt)
                    text_parts.append(''.join(paragraph_text))
                final_text = ' '.join(text_parts).strip()
                # cell_cache[id(cell._tc)] = final_text
                cell_cache['_id'] = final_text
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
                    for run in para.runs:
                        if run.font.bold:
                            style['font-weight'] = 'bold'
                        if run.font.italic:
                            style['font-style'] = 'italic'
                        if run.font.subscript:
                            style['vertical-align'] = 'sub'
                        if run.font.superscript:
                            style['vertical-align'] = 'super'
                return style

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
                        setattr(cell, '_id', g_cell_id)
                        g_cell_id = g_cell_id + 1
                    text = get_cell_text(cell) or "&nbsp;"
                    # print(getattr(cell, '_id'), text)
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
            content.append(html_table)
    return ''.join(content)


if __name__ == "__main__":
    docx_name_prefix = '1'
    docx = Path(__file__).parent/f'{docx_name_prefix}.docx'
    out_path = Path(__file__).parent/f'{docx_name_prefix}.html'
    # 处理docx文件
    time1 = time.time()
    content = docx2html(str(docx))
    # 将内容写入txt文件
    with open(out_path.resolve(), 'w', encoding='utf-8') as f:
        f.write(content)
    print("处理完成！", time.time() - time1)