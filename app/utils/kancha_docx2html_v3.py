import io
import os
from pathlib import Path
import re
import uuid
from typing import IO, Any
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
import time
from PIL import Image

images_proxy = 'http://localhost:5500/images'
table_names = ['现场勘察记录']


# 表格名称：表格的上一行是xxx表 > table_names > n
# 图片命名：图片的下一行是xxx图 > 表格名称 + n > n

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
            # cid = id(cell._tc)
            # cell_map[(r_idx, c_idx)] = cid
            # if cid not in cell_id_map:
            #     cell_id_map[cid] = (r_idx, c_idx)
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


def text_alignment_title(para, text_alignment_style, style_enable=False):
    level = int(para.style.name.split()[1])
    if level in [1, 4]:
        style_item = f' style="{text_alignment_style + "text-indent: 2em;"}"' if style_enable else ''
        return f"""<h{level}{style_item}>{para.text}</h{level}>"""
    elif level in [2, 3]:
        style_item = f' style="{text_alignment_style + "font-weight:bold;text-indent: 2em;"}"' if style_enable else ''
        return f"""<h{level}{style_item}">{para.text}</h{level}>"""


def extract_images_from_cell(cell, images_dir, images_proxy, doc, g_opts: dict = {}):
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
            image_name = f"survey_{g_opts['image_index']}_{str(uuid.uuid4())}.png"
            g_opts['image_index'] += 1
            print(f"image_name:{image_name}")
            image_path = images_dir / image_name
            image_url = f'{images_proxy}/{image_name}'
            image.save(image_path, format='PNG')
            image.close()
            img_htmls.append(f"""<img style="{image_style}" src="{image_url}" alt="Image">""")
    return img_htmls


def get_cell_text(cell, images_dir, images_proxy, cell_cache, doc=None, g_opts: dict = {}):
    # if id(cell._tc) in cell_cache:
    #     return cell_cache[id(cell._tc)]
    if hasattr(cell, '_id') and getattr(cell, '_id') in cell_cache:
        return cell_cache[getattr(cell, '_id')]
    img_htmls = extract_images_from_cell(cell, images_dir, images_proxy, doc, g_opts)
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


def docx2html(docx: str | IO[bytes], images_dir: str = '', images_proxy: str = '', filename: str = '',
              style_enable=False, image_enable_callback=lambda: False):
    if isinstance(docx, str):
        filename = os.path.basename(docx)
    doc = Document(docx)
    content = ['<meta charset="UTF-8">']

    para_map = {p._element: p for p in doc.paragraphs}
    table_map = {t._element: t for t in doc.tables}
    cell_cache = {}
    g_opts = {
        'cell_id': 0,
        'image_index': 0,
        'image_enable': False,
    }
    # 获取段落索引映射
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
            # 检查段落中是否包含图片
            for run in para.runs:
                if run._element.find('.//pic:pic',
                                     {'pic': 'http://schemas.openxmlformats.org/drawingml/2006/picture'}) is not None:
                    # 获取图片数据
                    # 尝试获取图片下方的文字（下一段落）
                    image_caption = ""
                    cleaned_text = ""
                    # 获取当前段落的索引
                    para_index = para_index_map.get(para, -1)
                    for rel in doc.part.rels.values():
                        if "image" in rel.reltype and rel.rId in run._element.xpath('.//a:blip/@r:embed'):
                            image_data = rel.target_part.blob
                            image = Image.open(io.BytesIO(image_data))
                            # 使用获取到的段落索引para_index替代原来的i
                            if para_index + 1 < len(doc.paragraphs):  # 确保不是最后一个段落
                                next_para = doc.paragraphs[para_index + 1]
                                image_caption = next_para.text.strip().split(" ")[-1]
                                cleaned_text = re.sub(r'\${.*?}|～', '', image_caption)

                                g_opts['image_index'] += 1
                    image_style = f"width: {image.width / 2}px; height: {image.height / 2}px"
                    image_name = f'{cleaned_text}.png' if cleaned_text else f"survey_{g_opts['image_index']}_{str(uuid.uuid4())}.png"
                    image_path = images_dir / image_name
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

                    text = get_cell_text(cell, images_dir, images_proxy, cell_cache, doc, g_opts) or "&nbsp;"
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
def docx2html_speed(docx_path, images_dir, images_proxy, image_enable_callback):
    start = time.time()
    html = docx2html(docx_path, images_dir, images_proxy, style_enable=False,
                     image_enable_callback=image_enable_callback)
    end = time.time()
    print(f"Processed {docx_path} in {end - start:.3f} seconds.")
    return html


# def docx2html_plugin (docx_files:str):
#     out_dir = Path('app/static').resolve()
#     docx_name_prefix = "现场勘察记录"
#     images_dir = Path(out_dir, 'images', docx_name_prefix).resolve()
#     images_proxy = f'/static/images/现场勘察记录'
#     print(images_dir)
#     # 创建该目录及其所有不存在的父目录（包括祖父文件夹）
#     images_dir.mkdir(parents=True, exist_ok=True)
#     def image_enable_callback(g_opts, contents, type):
#         return True
#
#     html_content = docx2html_speed(str(docx_files), images_dir, images_proxy,
#                                    image_enable_callback=image_enable_callback)
#     return html_content

# 如果你项目里已有 get_static_dir()，这里会优先用；没有就回退到 app/static
def _get_static_dir_fallback() -> Path:
    try:
        from app.utils.path_util import get_static_dir  # noqa
        return Path(get_static_dir()).resolve()
    except Exception:
        return Path("app/static").resolve()


def _safe_prefix(prefix: str) -> str:
    """把前缀做个简单清洗，避免出现路径分隔符等导致目录/URL异常。"""
    s = (prefix or "").strip().strip("/\\")
    s = re.sub(r"[\\/]+", " ", s)  # 把斜杠换成空格
    s = re.sub(r"\s+", "_", s)  # 连续空白压成单个下划线
    return s or "docx"


def docx2html_plugin(docx_files: str, docx_name_prefix: str = "现场勘察记录") -> str:
    """
    将 docx 转 html，图片输出到 app/static/images/{docx_name_prefix}，
    html 内引用 /static/images/{docx_name_prefix}/xxx.png。
    保持你现有的 main 调用方式不变。
    """
    docx_path = Path(str(docx_files))
    if not docx_path.exists():
        raise FileNotFoundError(f"docx 文件不存在: {docx_path}")

    safe_prefix = _safe_prefix(docx_name_prefix)

    # 基础静态目录（优先用项目内方法）
    out_dir = _get_static_dir_fallback()  # 一般是 app/static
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
    # from app.utils.path_util import get_static_dir
    # static_dir =  get_static_dir()
    # print(f"static_dir:{static_dir}")
    # 获取当前文件夹中所有.docx文件
    out_dir = Path('app/static').resolve()
    docx_name_prefix = "初勘-现场勘察记录"
    images_dir = Path(out_dir, 'images', docx_name_prefix).resolve()
    images_proxy = f'/static/images/现场勘察记录'
    print(images_dir)
    # 创建该目录及其所有不存在的父目录（包括祖父文件夹）
    images_dir.mkdir(parents=True, exist_ok=True)
    docx_files = Path('templates', f'{docx_name_prefix}.docx').resolve()
    # docx_files = r"E:\company\code\sk_backend\app\static\4c10f126-bee2-4df2-96a0-bdbab9a19b48_6.现场勘察记录模板及填写说明(跨越电力线模板).docx"
    html_filen_path = os.path.join(Path('app/static').resolve(), f'{docx_name_prefix}.html')


    def image_enable_callback(g_opts, contents, type):
        return True


    html_content = docx2html_speed(str(docx_files), images_dir, images_proxy,
                                   image_enable_callback=image_enable_callback)
    print(f"html_content:{html_content}")

    with open(html_filen_path, "w", encoding="utf-8") as f:
        f.write(html_content)

