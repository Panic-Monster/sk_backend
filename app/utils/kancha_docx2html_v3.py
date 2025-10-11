import io
import os
from pathlib import Path
import re
import uuid
from typing import IO, Any, Dict, List
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
import time
from PIL import Image


# 定义Word XML命名空间
XML_NAMESPACES = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
}

images_proxy = 'http://localhost:5500/images'
table_names = ['现场勘察记录']

def sum_row(row_idx, col_idx, cid, cell_map, row_count):
    """计算纵向合并的单元格数量（当前单元格下方有多少个合并单元格）"""
    total = 0
    # 从当前行的下一行开始检查
    for i in range(row_idx + 1, row_count):
        # 检查当前列的下一行是否具有相同的单元格ID
        if cell_map.get((i, col_idx)) == cid:
            total += 1
        else:
            # 遇到不同ID说明合并结束
            break
    return total
        
def sum_col(row_idx, col_idx, cid, cell_map, col_count):
    """计算横向合并的单元格数量（当前单元格右侧有多少个合并单元格）"""
    total = 0
    # 从当前列的下一列开始检查
    for j in range(col_idx + 1, col_count):
        # 检查当前行的下一列是否具有相同的单元格ID
        if cell_map.get((row_idx, j)) == cid:
            total += 1
        else:
            # 遇到不同ID说明合并结束
            break
    return total
    
def detect_merged_cells_fast(table, g_opts:dict):
    """更准确地检测表格中的合并单元格，特别是纵向合并"""
    # (row_id, col_id): cell_id - 记录每个单元格位置对应的ID
    cell_map = {}
    # cell_id: (row_id, col_id) - 记录每个单元格ID对应的左上角位置
    cell_id_map = {}

    row_count = len(table.rows)
    col_count = max(len(row.cells) for row in table.rows) if row_count else 0

    # 初始化合并信息：默认每个单元格都是1x1且未合并
    merge_info = [[{'rowspan': 1, 'colspan': 1, 'is_merged': False} for _ in range(col_count)] for _ in range(row_count)]

    # 为每个单元格分配唯一ID并建立映射
    for r_idx, row in enumerate(table.rows):
        for c_idx, cell in enumerate(row.cells):
            if not hasattr(cell, '_id'):
                # 为单元格分配唯一ID
                setattr(cell, '_id', g_opts['cell_id'])
                g_opts['cell_id'] += 1
            cell_id = getattr(cell, '_id')
            cell_map[(r_idx, c_idx)] = cell_id
            # 只记录单元格第一次出现的位置（左上角）
            if cell_id not in cell_id_map:
                cell_id_map[cell_id] = (r_idx, c_idx)

    # 检测合并单元格
    for (r_idx, c_idx), cell_id in cell_map.items():
        # 获取该单元格ID对应的左上角位置
        top_left = cell_id_map[cell_id]
        
        if top_left != (r_idx, c_idx):
            # 不是左上角单元格，标记为已合并
            merge_info[r_idx][c_idx]['is_merged'] = True
        else:
            # 是左上角单元格，计算合并范围
            # 纵向合并行数 = 下方连续相同ID的单元格数 + 1（当前行）
            rowspan = sum_row(r_idx, c_idx, cell_id, cell_map, row_count) + 1
            # 横向合并列数 = 右侧连续相同ID的单元格数 + 1（当前列）
            colspan = sum_col(r_idx, c_idx, cell_id, cell_map, col_count) + 1
            
            # 设置合并信息
            merge_info[r_idx][c_idx]['rowspan'] = rowspan
            merge_info[r_idx][c_idx]['colspan'] = colspan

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
        stype += "text-align: left;"  # 默认左对齐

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
        return f"""<h{level}{style_item}>{para.text}</h{level}>"""
    
def extract_images_from_cell(cell, images_dir, images_proxy, doc, g_opts:dict={}):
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
            image_name = f"survey_{g_opts['image_index']}_{str(uuid.uuid4())}.png"
            g_opts['image_index'] += 1
            print(f"image_name:{image_name}")
            image_path = images_dir / image_name
            image_url = f'{images_proxy}/{image_name}'
            image.save(image_path, format='PNG')
            image.close()
            img_htmls.append(f"""<img style="{image_style}" src="{image_url}" alt="Image">""")
    return img_htmls
def get_run_style(run) -> str:
    """提取单个文本片段的样式并转换为CSS"""
    style = []
    
    # 字体样式
    if run.font.name:
        style.append(f"font-family: '{run.font.name}', sans-serif;")
    
    # 字体大小 (Word中的单位是半磅)
    if run.font.size:
        style.append(f"font-size: {run.font.size.pt}pt;")
    
    # 字体颜色
    if run.font.color.rgb:
        rgb = run.font.color.rgb
        style.append(f"color: #{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x};")
    
    # 粗体
    if run.font.bold:
        style.append("font-weight: bold;")
    
    # 斜体
    if run.font.italic:
        style.append("font-style: italic;")
    
    # 下划线
    if run.font.underline:
        style.append("text-decoration: underline;")
    
    # 上标/下标
    if run.font.subscript:
        style.append("vertical-align: sub; font-size: smaller;")
    elif run.font.superscript:  # 修复了这里的拼写错误
        style.append("vertical-align: super; font-size: smaller;")
    
    # 文本高亮 - 修复部分
    try:
        # 尝试获取高亮颜色，如果失败则表示没有高亮
        if run.font.highlight_color:
            # 简单映射几种常见高亮颜色
            highlight_map = {
                1: "#ffff00",   # 黄色
                2: "#ffc0cb",   # 浅红
                3: "#00ffff",   # 浅蓝
                4: "#90ee90",   # 浅绿
            }
            color = highlight_map.get(run.font.highlight_color.value, "#ffff00")
            style.append(f"background-color: {color};")
    except ValueError:
        # 捕获"none"值导致的错误，不添加高亮样式
        pass
    
    return ' '.join(style)

def get_cell_text(cell, images_dir, images_proxy, cell_cache, doc=None, g_opts:dict = {}):
    """提取单元格文本并保留所有样式"""
    if hasattr(cell, '_id') and getattr(cell, '_id') in cell_cache:
        return cell_cache[getattr(cell, '_id')]
    
    img_htmls = extract_images_from_cell(cell, images_dir, images_proxy, doc, g_opts)
    text_parts = []
    
    # 先插入图片
    if img_htmls:
        text_parts.extend(img_htmls)
    
    # 提取文本及样式
    for para in cell.paragraphs:
        # 处理段落对齐 - 强制左对齐
        para_style = ["text-align: left;"]
        
        para_html = []
        if para_style:
            para_html.append(f'<span style="{" ".join(para_style)}">')
        
        # 处理每个文本片段
        for run in para.runs:
            if not run.text.strip():
                continue
                
            # 获取文本片段样式
            run_style = get_run_style(run)
            if run_style:
                para_html.append(f'<span style="{run_style}">{run.text}</span>')
            else:
                para_html.append(run.text)
        
        if para_style:
            para_html.append('</span>')
            
        # 添加段落分隔
        if para_html:
            text_parts.append(''.join(para_html))
            # 添加段落间距
            text_parts.append('<br>')
    
    # 移除最后一个多余的<br>
    if text_parts and text_parts[-1] == '<br>':
        text_parts.pop()
    
    final_text = ''.join(text_parts).strip()
    if hasattr(cell, '_id'):
        cell_cache[getattr(cell, '_id')] = final_text
    return final_text

def get_cell_style(cell):
    style = {
        'font-family': '方正仿宋_GBK, serif',
        'font-size': '10.5pt',
        'padding': '5px',
        'text-align': 'left'  # 默认左对齐
    }
    
    if cell.paragraphs:
        para = cell.paragraphs[0]
        # 单元格背景色 - 使用正确的命名空间查找
        tc_pr = cell._tc.get_or_add_tcPr()
        shading_elm = tc_pr.find('w:shd', namespaces=XML_NAMESPACES)
        if shading_elm is not None:
            color = shading_elm.get('w:fill')
            if color:
                style['background-color'] = f'#{color}'
    
    return style

def docx2html(docx: str | IO[bytes], images_dir: str = '', images_proxy: str='', filename: str = '', style_enable=False, image_enable_callback=lambda: False):
    if isinstance(docx, str):
        filename = os.path.basename(docx)
    doc = Document(docx)
    content = ['<meta charset="UTF-8">']
    # 添加基础样式以确保更好的兼容性
    content.append("""<style>
        table { border-collapse: collapse; margin: 10px 0; }
        td, th { border: 1px solid #000; padding: 5px; }
        img { max-width: 100%; height: auto; }
    </style>""")

    para_map = {p._element: p for p in doc.paragraphs}
    table_map = {t._element: t for t in doc.tables}
    cell_cache = {}
    g_opts = {
        'cell_id': 0,
        'image_index': 0,
        'image_enable': False,
    }
    
    para_index_map = {para: idx for idx, para in enumerate(doc.paragraphs)}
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
                g_opts['image_enable'] = image_enable_callback(g_opts, content, '<p>')
            
            if not g_opts['image_enable']:
                continue
            
            for run in para.runs:
                if run._element.find('.//pic:pic',
                                    {'pic': 'http://schemas.openxmlformats.org/drawingml/2006/picture'}) is not None:
                    image_caption = ""
                    cleaned_text = ""
                    para_index = para_index_map.get(para, -1)
                    for rel in doc.part.rels.values():
                        if "image" in rel.reltype and rel.rId in run._element.xpath('.//a:blip/@r:embed'):
                            image_data = rel.target_part.blob
                            image = Image.open(io.BytesIO(image_data))
                            if para_index + 1 < len(doc.paragraphs):
                                next_para = doc.paragraphs[para_index + 1]
                                image_caption = next_para.text.strip().split(" ")[-1]
                                cleaned_text = re.sub(r'\${.*?}|～', '', image_caption)

                                g_opts['image_index'] += 1
                    image_style = f"width: {image.width / 2}px; height: {image.height / 2}px"
                    image_name = f'{cleaned_text}.png' if cleaned_text else f"survey_{g_opts['image_index']}_{str(uuid.uuid4())}.png"
                    image_path = Path(images_dir)/image_name
                    image_url = f'{images_proxy}/{image_name}'
                    image.save(image_path, format='PNG')
                    image.close()
                    content.append(
                            f"""<div style="text-align: center"><img style="{image_style}" src="{image_url}" alt="Image"></div>""")
                    g_opts['image_enable'] = image_enable_callback(g_opts, content, '<img>')
        elif element.tag.endswith('tbl'):
            table = table_map.get(element)
            if not table:
                continue

            row_count = len(table.rows)
            col_count = max(len(row.cells) for row in table.rows) if row_count else 0
            # 获取合并单元格信息
            merge_info = detect_merged_cells_fast(table, g_opts)
            table_style = ' style="width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;"' if style_enable else ''
            g_opts['image_enable'] = image_enable_callback(g_opts, content, '<table>')
            html_table = f'<table border="1"{table_style}>'
            
            for i in range(row_count):
                html_table += "<tr>"
                for j in range(col_count):
                    # 如果是合并单元格的被合并部分，则跳过
                    if merge_info[i][j]['is_merged']:
                        continue
                    
                    try:
                        cell = table.rows[i].cells[j]
                    except IndexError:
                        continue
                    
                    if not hasattr(cell, '_id'):
                        setattr(cell, '_id', g_opts['cell_id'])
                        g_opts['cell_id'] += 1

                    text = get_cell_text(cell, images_dir, images_proxy, cell_cache, doc, g_opts) or "&nbsp;"
                    rowspan = merge_info[i][j]['rowspan']
                    colspan = merge_info[i][j]['colspan']
                    
                    # 生成合并属性
                    rowspan_attr = f" rowspan='{rowspan}'" if rowspan > 1 else ""
                    colspan_attr = f" colspan='{colspan}'" if colspan > 1 else ""
                    
                    # 获取单元格样式
                    style_dict = get_cell_style(cell)
                    if i == 0:
                        style_dict.update({
                            'font-weight': 'bold',
                            'font-size': '12pt',
                            'background-color': '#f6f8fa'
                        })
                    style_str = '; '.join(f"{k}: {v}" for k, v in style_dict.items())
                    style_attr = f' style="{style_str}"' if style_enable else ''
                    
                    # 确定单元格标签（表头或内容）
                    tag = "th" if i == 0 else "td"
                    html_table += f"<{tag}{style_attr}{rowspan_attr}{colspan_attr}>{text}</{tag}>"
                html_table += "</tr>"
            html_table += "</table>"
            g_opts['image_enable'] = image_enable_callback(g_opts, content, '</table>')
            content.append(html_table)
    return ''.join(content)

def docx2html_speed(docx_path, images_dir, images_proxy, image_enable_callback):
    start = time.time()
    html = docx2html(docx_path, images_dir, images_proxy, style_enable=False, image_enable_callback=image_enable_callback)
    end = time.time()
    print(f"Processed {docx_path} in {end - start:.3f} seconds.")
    return html

def _get_static_dir_fallback() -> Path:
    try:
        from app.utils.path_util import get_static_dir  # noqa
        return Path(get_static_dir()).resolve()
    except Exception:
        return Path("app/static").resolve()

def _safe_prefix(prefix: str) -> str:
    s = (prefix or "").strip().strip("/\\")
    s = re.sub(r"[\\/]+", " ", s)
    s = re.sub(r"\s+", "_", s)
    return s or "docx"

def docx2html_plugin(docx_files: str, docx_name_prefix: str = "现场勘察记录") -> str:
    docx_path = Path(str(docx_files))
    if not docx_path.exists():
        raise FileNotFoundError(f"docx 文件不存在: {docx_path}")

    safe_prefix = _safe_prefix(docx_name_prefix)

    out_dir = _get_static_dir_fallback()
    images_dir = Path(out_dir / "images" / safe_prefix).resolve()
    images_proxy = f"/static/images/{safe_prefix}"
    images_dir.mkdir(parents=True, exist_ok=True)

    def image_enable_callback(g_opts, contents, type):
        return True

    html_content = docx2html_speed(
        str(docx_path),
        images_dir,
        images_proxy,
        image_enable_callback=image_enable_callback
    )
    return html_content



if __name__ == "__main__":
    out_dir = Path('app/static').resolve()
    docx_name_prefix = "初勘-现场勘察记录"
    images_dir = Path(out_dir, 'images', docx_name_prefix).resolve()
    images_proxy = f'/static/images/现场勘察记录'
    print(images_dir)
    images_dir.mkdir(parents=True, exist_ok=True)
    docx_files = Path('templates', f'{docx_name_prefix}.docx').resolve()
    html_filen_path = os.path.join(Path('app/static').resolve() , f'{docx_name_prefix}.html')
    
    def image_enable_callback(g_opts, contents, type):
        return True
        
    html_content = docx2html_speed(str(docx_files), images_dir, images_proxy, image_enable_callback = image_enable_callback)
    print(f"html_content:{html_content}")
        
    with open(html_filen_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    