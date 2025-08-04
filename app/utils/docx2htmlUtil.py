import io
import os
from pathlib import Path
import re
from typing import IO, Callable, Union
import uuid
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
import time
from PIL import Image

# 表格名称：表格的上一行是xxx表 > table_names > n
# 图片命名：图片的下一行是xxx图 > 表格名称 + n > n

def in_disable_enable_list(val=None, disable_list=None, enable_list=None):
    if isinstance(disable_list, (list, tuple)) and val in disable_list:
        return False
    if isinstance(enable_list, (list, tuple)):
        if val in enable_list:
            return True
        return False
    else:
        return True

def fn_bool(fn: Union[Callable, bool, None], default_value=False, *args):
    if isinstance(fn, bool):
        return fn
    if callable(fn):
        res = fn(*args)
        return res
    return default_value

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
    
    
def detect_merged_cells_fast(table, g_opts:dict, opts:dict):
    # (row_id, col_id): cell_id
    cell_map = {}
    # cell_id: (row_id, col_id)
    cell_id_map = {}

    row_count = len(table.rows)
    col_count = max(len(row.cells) for row in table.rows) if row_count else 0

    merge_info = [[{'rowspan': 1, 'colspan': 1, 'is_merged': False} for _ in range(col_count)] for _ in range(row_count)]
    if opts.get('merge_cell_level') == 0:
        return merge_info

    # 合并单元格增强：行的值相同，列的值相同且之间的值也相同
    for r_idx, row in enumerate(table.rows):
        for c_idx, cell in enumerate(row.cells):
            # 添加 _id 属性
            if not hasattr(cell, '_id'):
                if opts.get('merge_cell_level', 0) <= 1:
                    setattr(cell, '_id', g_opts['cell_id'])
                    g_opts['cell_id'] = g_opts['cell_id'] + 1
                # 判断是否和左侧cell text相同
                elif c_idx > 0 and cell.text and (r_idx, c_idx - 1) in cell_map and cell.text == row.cells[c_idx - 1].text:
                    setattr(cell, '_id', cell_map[(r_idx, c_idx - 1)])
                # 判断是否和上面cell text相同
                elif r_idx > 0 and cell.text and (r_idx-1, c_idx) in cell_map and cell.text == table.cell(r_idx-1, c_idx).text:
                    setattr(cell, '_id', cell_map[(r_idx-1, c_idx)])
                else:
                    setattr(cell, '_id', g_opts['cell_id'])
                    g_opts['cell_id'] = g_opts['cell_id'] + 1
            cell_map[(r_idx, c_idx)] = getattr(cell, '_id')
            if getattr(cell, '_id') not in cell_id_map:
                cell_id_map[getattr(cell, '_id')] = (r_idx, c_idx)
            # if cell.text == '白银750变电站门型':
            #     print(cell._id, cell_id_map[cell._id])

    for (r_idx, c_idx), cid in cell_map.items():
        top_left = cell_id_map[cid]
        # 如果当前 cell 不是其所在合并区域的左上角，标记为被合并的单元格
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

def text_alignment_title(el: str, text, text_alignment_style, opts: dict):
    if el in ['h1', 'h4']:
        style_item = f' style="{text_alignment_style + "text-indent: 2em;"}"' if opts.get('style_enable', True) else ''
        return f"""<{el}{style_item}>{text}</{el}>"""
    elif el in ['h2', 'h3']:
        style_item = f' style="{text_alignment_style + "font-weight:bold;text-indent: 2em;"}"' if opts.get('style_enable', True) else ''
        return f"""<{el}{style_item}">{text}</{el}>"""
    
def extract_images_from_cell(cell, doc, g_opts:dict={}, opts={}):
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
            image_style = f"width: {image.width / 2}px; height: {image.height / 2}px"
            image_name = f'image_{str(uuid.uuid4())}.png'
            g_opts['image_index'] += 1
            image_path = f'{opts.get('images_dir')}/{image_name}' if opts.get('images_dir') else image_name
            image_url = f'{opts.get('images_proxy')}/{image_name}'
            image.save(image_path, format='PNG')
            image.close()
            if g_opts.get('style_enable'):
                img_htmls.append(f"""<img style="{image_style}" src="{image_url}" alt="Image">""")
            else:
                img_htmls.append(f"""<img src="{image_url}" alt="Image">""")
    return img_htmls

def get_cell_text(cell, cell_cache, doc=None, g_opts:dict = {}, opts={}):
    # if id(cell._tc) in cell_cache:
    #     return cell_cache[id(cell._tc)]
    if hasattr(cell, '_id') and getattr(cell, '_id') in cell_cache:
        return cell_cache[getattr(cell, '_id')]
    img_htmls = extract_images_from_cell(cell, doc, g_opts, opts)
    # 先插入图片，再插入文本
    text_parts = []
    if img_htmls:
        text_parts.extend(img_htmls)
    # 下面是原有的文本提取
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
    cell_cache['_id'] = final_text
    return final_text

def get_cell_style(cell, opts: dict):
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

def docx2html(docx: str | IO[bytes], filename: str = '', opts:dict = {}):
    if isinstance(docx, str):
        filename = os.path.basename(docx)
    doc = Document(docx)
    content = []
    if in_disable_enable_list('meta', opts.get('disable_elements'), opts.get('enable_elements')):
        content.append('<meta charset="UTF-8">')
    if in_disable_enable_list('title', opts.get('disable_elements'), opts.get('enable_elements')):
        content.append(f'<title>{filename}</title>')
    else:
        content.append(filename)

    para_map = {p._element: p for p in doc.paragraphs}
    table_map = {t._element: t for t in doc.tables}
    cell_cache = {}
    g_opts = {
        'cell_id': 0,
        'image_index': 0,
        'image_enable': False,
    }

    for element in doc.element.body:
        if element.tag.endswith('p'):
            para = para_map.get(element, None)
            if para and para.text.strip():
                align_style = text_alignment_normal(para, para.style.name) if opts.get('style_enable', True) else ''
                style_attr = f' style="{align_style}"' if opts.get('style_enable', True) else ''
                if para.style.name.startswith("Heading"):
                    level = int(para.style.name.split()[1])
                    el = f'f{level}'
                    if in_disable_enable_list(el, opts.get('disable_elements'), opts.get('enable_elements')):
                        content.append(text_alignment_title(f'h{level}', para.text, align_style, opts))
                    else:
                        content.append(para.text)
                    g_opts['image_enable'] = fn_bool(opts.get('image_enable'), False, g_opts, content, f'<{el}>')
                else:
                    if in_disable_enable_list('p', opts.get('disable_elements'), opts.get('enable_elements')):
                        content.append(f"<p{style_attr}>{para.text}</p>")
                    else:
                        content.append(para.text)
                    g_opts['image_enable'] = fn_bool(opts.get('image_enable'), False, g_opts, content, '<p>')
                
            if not g_opts['image_enable']:
                continue
            if not in_disable_enable_list('img', opts.get('disable_elements'), opts.get('enable_elements')):
                continue
             # 检查段落中是否包含图片
            for run in para.runs:
                if run._element.find('.//pic:pic',
                                     {'pic': 'http://schemas.openxmlformats.org/drawingml/2006/picture'}) is not None:
                    # 获取图片数据
                    # 尝试获取图片下方的文字（下一段落）
                    image_caption = ""
                    for rel in doc.part.rels.values():
                        if "image" in rel.reltype and rel.rId in run._element.xpath('.//a:blip/@r:embed'):
                            image_data = rel.target_part.blob
                            image = Image.open(io.BytesIO(image_data))
                            if i + 1 < len(doc.paragraphs):  # 确保不是最后一个段落
                                next_para = doc.paragraphs[i + 1]
                                image_caption = next_para.text.strip().split(" ")[-1]
                                cleaned_text = re.sub(r'\${.*?}|～', '', image_caption)

                                g_opts['image_index'] += 1
                    image_style = f"width: {image.width / 2}px; height: {image.height / 2}px"
                    # image_name = f'{cleaned_text}.png' if cleaned_text else f'image_{g_opts['image_index']}.png'
                    # image_path = f'{opts.get('images_dir')}/{image_name}' if opts.get('images_dir') else image_name
                    # image_url = f'{opts.get('images_proxy')}/{image_name}' if opts.get('images_proxy') else image_name
                    image_name = f'image_{str(uuid.uuid4())}.png'
                    image_path = f'{opts.get('images_dir')}/{image_name}' if opts.get('images_dir') else image_name
                    image_url = f'{opts.get('images_proxy')}/{image_name}'
                    image.save(image_path, format='PNG')
                    image.close()
                    if g_opts.get('style_enable'):
                        content.append(
                            f"""<div style="text-align: center"><img style="{image_style}" src="{image_url}" alt="Image"></div>""")
                    else:
                        content.append(
                            f"""<img src="{image_url}" alt="Image">""")
                    g_opts['image_enable'] = fn_bool(opts.get('image_enable'), False, g_opts, content, '<img>')
        elif element.tag.endswith('tbl'):
            table = table_map.get(element)
            if not table:
                continue

            row_count = len(table.rows)
            col_count = max(len(row.cells) for row in table.rows) if row_count else 0
            merge_info = detect_merged_cells_fast(table, g_opts, opts)
            # merge_info = detect_merged_cells_fast(table, row_count, col_count)
            table_style = ' style="width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;"' if opts.get('style_enable', True) else ''
            g_opts['image_enable'] = fn_bool(opts.get('image_enable'), False, g_opts, content, '<table>')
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

                    text = get_cell_text(cell, cell_cache, doc, g_opts, opts) or "&nbsp;"
                    # print(getattr(cell, '_id'), text)
                    rowspan = merge_info[i][j]['rowspan']
                    colspan = merge_info[i][j]['colspan']
                    rowspan_attr = f" rowspan='{rowspan}'" if rowspan > 1 else ""
                    colspan_attr = f" colspan='{colspan}'" if colspan > 1 else ""
                    style_dict = get_cell_style(cell, opts)
                    if i == 0:
                        style_dict.update({
                            'font-weight': 'bold',
                            'font-size': '12pt',
                            'background-color': '#f6f8fa'
                        })
                    style_str = '; '.join(f"{k}: {v}" for k, v in style_dict.items())
                    style_attr = f' style="{style_str}"' if opts.get('style_enable', True) else ''
                    tag = "th" if i == 0 else "td"
                    if in_disable_enable_list('table', opts.get('disable_elements'), opts.get('enable_elements')):
                        html_table += f"<{tag}{style_attr}{rowspan_attr}{colspan_attr}>{text}</{tag}>"
                    else:
                        html_table += text
                html_table += "</tr>"
            html_table += "</table>"
            g_opts['image_enable'] = fn_bool(opts.get('image_enable'), False, g_opts, content, '</table>')
            content.append(html_table)
    return ''.join(content)

if __name__ == "__main__":
    docx_name_prefix = '1'
    docx = Path(__file__).parent/f'{docx_name_prefix}.docx'
    out_path = Path(__file__).parent/f'{docx_name_prefix}.html'
    
    images_dir = Path('app/static/images')
    # 创建该目录及其所有不存在的父目录（包括祖父文件夹）
    images_dir.mkdir(parents=True, exist_ok=True)
    images_proxy = '/static/images'
    
    opts = {
        'images_proxy': images_proxy,
        'images_dir': images_dir,
    }

    # 处理docx文件
    time1 = time.time()
    content = docx2html(str(docx), opts=opts)
    # 将内容写入txt文件
    with open(out_path.resolve(), 'w', encoding='utf-8') as f:
        f.write(content)
    print("处理完成！", time.time() - time1)