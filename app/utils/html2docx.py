import os
from pathlib import Path
import uuid
import subprocess
from urllib.parse import quote
from PIL import Image
from bs4 import BeautifulSoup
from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT, WD_LINE_SPACING, WD_BREAK, WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, \
    WD_TAB_LEADER, WD_UNDERLINE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT  # 表格对齐方式
from docx.oxml.shared import OxmlElement
from docx.enum.section import WD_SECTION_START
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import requests
import re
import time
from io import BytesIO
from docx.opc.exceptions import PackageNotFoundError
import platform
from docx2pdf import convert
from docx.text.paragraph import Paragraph
import traceback
import tempfile


def set_fixed_line_spacing(paragraph, line_spacing_pt=28):
    """统一设置固定行间距为28磅，并清除段前段后间距"""
    paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    paragraph.paragraph_format.line_spacing = Pt(line_spacing_pt)
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    # 添加首行缩进28磅
    paragraph.paragraph_format.first_line_indent = Pt(28)
    # 清除其他缩进
    paragraph.paragraph_format.left_indent = Pt(0)
    paragraph.paragraph_format.right_indent = Pt(0)


def download_remote_image(url):
    """下载远程图片并返回PIL Image对象"""
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return Image.open(BytesIO(response.content))
    except Exception as e:
        print(f"下载远程图片失败: {e}")
        return None


def html_to_word(out_path, file_content, img_dict):
    """将HTML内容转换为Word文档（图片上下环绕+首行缩进28磅）"""
    doc = Document()
    # 设置全局默认样式
    normal_style = doc.styles['Normal']
    normal_style.paragraph_format.space_before = Pt(0)
    normal_style.paragraph_format.space_after = Pt(0)
    normal_style.paragraph_format.first_line_indent = Pt(28)

    soup = BeautifulSoup(file_content, 'html.parser')
    doc_title_name = "default_filename"
    first_p_processed = False  # 添加标志位来跟踪是否已处理第一个p标签
    print("=============开始处理html=============")
    p_counter = 0  # 初始化计数器
    img_counter = 0  # 添加图片计数器
    processed_captions = set()  # 用于记录已处理的图片说明段落
    last_text = None  # 新增：记录上一个非空文本段落内容
    table_counter = 0  # 添加表格计数器
    for tag in soup.find_all():
        if tag.name == 'title':
            doc_title_name = tag.text.strip()
            continue

        # 处理段落（p、div等非表格/标题内容）
        if tag.name in ['p', 'div'] and not tag.find('img'):
            # 检查是否已被作为图片说明处理过
            if tag in processed_captions:
                continue
            text = tag.get_text().strip()
            if text:
                last_text = text  # 记录上一个非空文本段落内容
            if not text:
                continue  # 跳过空内容
            paragraph = doc.add_paragraph()
            set_fixed_line_spacing(paragraph)

            if tag.name == 'p':
                p_counter += 1  # 每次遇到p标签计数器加1
                # 如果是第一个p标签且尚未处理
                if not first_p_processed:
                    [new_paragraph := paragraph.insert_paragraph_before() for _ in range(2)]
                    run = paragraph.add_run(text)
                    # 设置第一个p标签的特殊样式
                    # run.font.name = 'FZXiaoBiaoSong-B05'  # 方正小标宋_GBK的英文名
                    # run._element.rPr.rFonts.set(qn('w:eastAsia'), '方正小标宋_GBK')
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)  # 二号字对应22磅
                    run.font.bold = False  # 不加粗
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER  # 居中
                    first_p_processed = True  # 标记已处理
                    [run.add_break(WD_BREAK.LINE) for _ in range(5)]
                elif p_counter == 2:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(22)
                    # run.font.name = 'KaiTi_GB2312'
                    # run._element.rPr.rFonts.set(qn('w:eastAsia'), '楷体_GB2312')
                    run.font.bold = True
                elif p_counter == 3:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)
                    # run.font.name = 'KaiTi_GB2312'
                    # run._element.rPr.rFonts.set(qn('w:eastAsia'), '楷体_GB2312')
                    run.font.bold = False
                elif p_counter == 4:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    # run.font.name = 'KaiTi_GB2312'
                    # run._element.rPr.rFonts.set(qn('w:eastAsia'), '楷体_GB2312')
                    run.font.size = Pt(18)  # 二号字对应22磅
                    run.font.bold = False  # 不加粗
                    [new_paragraph := paragraph.insert_paragraph_before() for _ in range(10)]
                elif p_counter == 5:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    # run.font.name = 'KaiTi_GB2312'
                    # run._element.rPr.rFonts.set(qn('w:eastAsia'), '楷体_GB2312')
                    run.font.size = Pt(18)  # 二号字对应22磅
                    run.font.bold = False  # 不加粗
                    # 添加连续分节符
                    section = doc.add_section(WD_SECTION_START.CONTINUOUS)
                elif "年" in text and "月" in text:
                    run = paragraph.add_run(text.replace("_", "_").strip())
                    # 固定段落格式
                    paragraph.paragraph_format.keep_together = True
                    paragraph.paragraph_format.keep_with_next = True
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(14)
                    # === 关键设置1：段落格式 ===
                    pPr = paragraph._element.get_or_add_pPr()

                    # 1.1 禁止所有自动换行
                    no_wrap = OxmlElement("w:wordWrap")
                    no_wrap.set(qn("w:val"), "0")
                    pPr.append(no_wrap)

                    # 1.2 禁止断字
                    no_hyphen = OxmlElement("w:suppressAutoHyphens")
                    no_hyphen.set(qn("w:val"), "1")
                    pPr.append(no_hyphen)

                    # 1.3 强制保持在一行
                    keep = OxmlElement("w:keepLines")
                    keep.set(qn("w:val"), "1")
                    pPr.append(keep)

                    # 1.4 取消孤行控制
                    widow = OxmlElement("w:widowControl")
                    widow.set(qn("w:val"), "0")
                    pPr.append(widow)

                    # === 关键设置2：字符间距 ===
                    rPr = run._element.get_or_add_rPr()

                    # 2.1 压缩字符间距
                    spacing = OxmlElement("w:spacing")
                    spacing.set(qn("w:val"), "-1")  # 缩小1磅
                    rPr.append(spacing)

                    # 2.2 禁止字符缩放
                    scale = OxmlElement("w:w")
                    scale.set(qn("w:val"), "100")  # 100%不缩放
                    rPr.append(scale)

                    # === 关键设置3：页面边距 ===
                    sectPr = doc.sections[0]._sectPr
                    pgMar = OxmlElement("w:pgMar")
                    pgMar.set(qn("w:left"), "720")  # 1英寸左边距
                    pgMar.set(qn("w:right"), "720")  # 1英寸右边距
                    sectPr.append(pgMar)

                    # run.font.bold = True   # 加粗
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER  # 居中
                    [new_paragraph := paragraph.insert_paragraph_before() for _ in range(3)]
                    # run.add_break(WD_BREAK.LINE)
                    # set_font_style(run, level=None)
                # elif "表" in text and "-" in text:
                #     run = paragraph.add_run(text)
                #     # 设置5号字（10.5磅）和黑体GBK
                #     # run.font.name = 'FZHei-B01'  # 黑体GBK的英文名
                #     # run._element.rPr.rFonts.set(qn('w:eastAsia'), '方正黑体_GBK')
                else:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    # set_font_style(run, level=None)

                if "编审批页" in text or "目  录" in text or "目录" in text or "附件一：" in text or "附件二：" in text:
                    new_paragraph = paragraph.insert_paragraph_before()
                    new_paragraph.add_run().add_break(WD_BREAK.PAGE)
                    run.add_break(WD_BREAK.LINE)
                    run.font.bold = True
                    run.font.name = 'SimSun'
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    run.font.size = Pt(16)  # 3号字
                if "目  录" in text or "目录" in text:
                    run.font.name = "SimSun"
                    run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(16)  # 小二
                    run.font.bold = True  # 不加粗
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER  # 居中
                    # 插入唯一标识的空段落，便于后续插入分页符
                    toc_break_paragraph = doc.add_paragraph("__TOC_BREAK__")
                # if "目  录" in text or "目录" in text:


        # 处理图片（div下有img）
        elif tag.name == 'div' and tag.find('img'):
            img_tag = tag.find('img')
            src_url = img_tag.get("src")
            PAGE_MAX_WIDTH = Cm(14.5)
            PAGE_MAX_HEIGHT = Cm(22.5)
            paragraph = doc.add_paragraph()
            # 检查是否是第一张图片 - 更可靠的方法
            is_first_image = True
            for p in doc.paragraphs:
                for r in p.runs:
                    if r._element.xpath('.//a:blip'):
                        is_first_image = False
                        break
                if not is_first_image:
                    break
            if is_first_image:
                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.right_indent = Pt(0)
                paragraph.paragraph_format.left_indent = Pt(0)
                paragraph.paragraph_format.first_line_indent = Pt(0)
            else:
                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
            paragraph_format = paragraph.paragraph_format
            paragraph_format.keep_together = True
            paragraph_format.keep_with_next = True
            paragraph_format.page_break_before = False
            paragraph_format.widow_control = True
            img_path = ""
            for key, value in img_dict.items():
                if key in src_url:
                    img_path = os.path.join(value, src_url.split("/")[-1])
            print("图片地址：", img_path)
            if not img_path:
                print(f"找不到图片: {img_path} 检查图片地址！")
                continue
            print(f"正在处理图片: {img_path}")
            try:
                section = doc.sections[0]
                page_width = section.page_width - section.left_margin - section.right_margin
                page_height = section.page_height - section.top_margin - section.bottom_margin
                max_width = min(page_width, Inches(6.5))
                max_height = min(page_height * 0.4, Inches(4))
                img_paragraph = doc.add_paragraph()
                img_paragraph.alignment = paragraph.alignment
                img_paragraph.paragraph_format.keep_together = True
                img_paragraph.paragraph_format.keep_with_next = True
                img_paragraph.paragraph_format.page_break_before = False
                img_paragraph.paragraph_format.widow_control = True
                if is_first_image:
                    img_paragraph.paragraph_format.space_before = Pt(0)
                    img_paragraph.paragraph_format.space_after = Pt(0)
                    img_paragraph.paragraph_format.right_indent = Pt(0)
                    img_paragraph.paragraph_format.left_indent = Pt(0)
                    img_paragraph.paragraph_format.first_line_indent = Pt(0)
                else:
                    img_paragraph.paragraph_format.space_before = Pt(6)
                    img_paragraph.paragraph_format.space_after = Pt(6)
                run = img_paragraph.add_run()
                try:
                    if img_path.startswith('http'):
                        # pass
                        img = download_remote_image(img_path)
                        if img is None:
                            raise Exception("无法下载远程图片")
                    else:
                        img = Image.open(img_path)
                    width_ratio = max_width / Inches(img.width / 62)
                    height_ratio = max_height / Inches(img.height / 62)
                    scale_ratio = min(width_ratio, height_ratio)
                    if is_first_image:
                        scale_ratio = scale_ratio / 2
                    final_width = Inches(img.width / 62 * scale_ratio)
                    final_height = Inches(img.height / 62 * scale_ratio)
                    if img_path.startswith('http'):
                        img_byte_arr = BytesIO()
                        img.save(img_byte_arr, format=img.format)
                        img_byte_arr.seek(0)
                        run.add_picture(img_byte_arr, width=final_width)
                    else:
                        run.add_picture(img_path, width=final_width)
                    print(f"图片插入成功，尺寸: {final_width.inches:.2f} x {final_height.inches:.2f} 英寸")
                except Exception as e:
                    print(f"图片插入失败: {e}")
            except Exception as e:
                print(f"图片处理失败: {e}")
                try:
                    if os.path.exists(img_path):
                        img_paragraph = doc.add_paragraph()
                        img_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                        img_paragraph.paragraph_format.space_before = Pt(6)
                        img_paragraph.paragraph_format.space_after = Pt(6)
                        run = img_paragraph.add_run()
                        run.add_picture(img_path, width=Inches(8))
                        print("使用保底方案插入图片成功")
                    else:
                        print(f"图片文件不存在: {img_path}")
                except Exception as e:
                    print(f"保底方案也失败: {e}")
                try:
                    if 'img_path' in locals() and os.path.exists(img_path):
                        run = paragraph.add_run()
                        run.add_picture(img_path, width=PAGE_MAX_WIDTH)
                    else:
                        paragraph.add_run("[图片加载失败]")
                except Exception as e:
                    print(f"无法插入图片: {e}")
            img_counter += 1
            # 查找下一个标签
            next_tag = tag.find_next_sibling()
            if (
                    next_tag is not None and
                    next_tag.name in ['p', 'div'] and
                    next_tag.get_text().strip().startswith('图') and
                    img_counter > 1
            ):
                caption_text = next_tag.get_text().strip()
                caption_paragraph = doc.add_paragraph()
                caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = caption_paragraph.add_run(caption_text)
                run.font.name = 'SimSun'
                run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                run.font.size = Pt(10.5)
                run.font.bold = True
                processed_captions.add(next_tag)
        # 处理表格
        elif tag.name == 'table' or (tag.name == 'div' and tag.find('table')):
            # 保存当前文档段落数量，用于后续查找表格下方段落
            current_para_count = len(doc.paragraphs)

            rows = [row for row in tag.find_all('tr') if row.find_all(['td', 'th'])]
            if not rows:
                continue

            # 计算表格实际行列数（考虑合并单元格）
            num_rows = len(rows)
            num_cols = 0
            col_counts = []
            for row in rows:
                col_count = 0
                for cell in row.find_all(['td', 'th']):
                    colspan = int(cell.get('colspan', 1))
                    col_count += colspan
                col_counts.append(col_count)
            num_cols = max(col_counts) if col_counts else 0

            # 创建Word表格
            table = doc.add_table(rows=num_rows, cols=num_cols)
            table.style = 'Table Grid'
            table.autofit = True  # 启用自动适应
            table.allow_autofit = True  # 允许自动适应

            # 判断是否为“勘察记录”下的表格
            is_kcjl_table = (last_text is not None and '勘察日期' in last_text)

            # 设置表头样式 - 只设置第一行
            for cell in table.rows[0].cells:
                tcPr = cell._element.tcPr
                # 先移除所有已有的背景色
                for shd in tcPr.xpath('.//w:shd'):
                    tcPr.remove(shd)
                if not is_kcjl_table:
                    # 设置背景色
                    shd = OxmlElement('w:shd')
                    shd.set(qn('w:fill'), 'CCFFFF')  # RGB: 204,255,255
                    tcPr.append(shd)

            # 获取页面可用宽度（转换为Twips）
            section = doc.sections[0]
            PAGE_WIDTH = int(section.page_width - section.left_margin - section.right_margin)
            MAX_COLUMN_WIDTH = int(PAGE_WIDTH * 0.3)
            MIN_COLUMN_WIDTH = int(Pt(36))
            AVG_CHAR_WIDTH = int(Pt(6))

            # 初始化列宽和内容分析数据
            col_widths = [MIN_COLUMN_WIDTH] * num_cols
            col_content_types = ['text'] * num_cols
            col_max_lines = [1] * num_cols

            # 第一遍：分析表格内容和结构
            occupied = [[False] * num_cols for _ in range(num_rows)]
            cell_data = []

            for row_idx, row in enumerate(rows):
                col_idx = 0
                for cell in row.find_all(['td', 'th']):
                    while col_idx < num_cols and occupied[row_idx][col_idx]:
                        col_idx += 1
                    if col_idx >= num_cols:
                        break

                    colspan = min(int(cell.get('colspan', 1)), num_cols - col_idx)
                    rowspan = min(int(cell.get('rowspan', 1)), num_rows - row_idx)

                    for r in range(row_idx, row_idx + rowspan):
                        for c in range(col_idx, col_idx + colspan):
                            occupied[r][c] = True

                    cell_text = cell.get_text().strip()
                    lines = cell_text.split('\n')
                    line_count = len(lines)
                    is_number = any(c.isdigit() for c in cell_text) and len(cell_text) < 10

                    # 检查单元格内是否有图片
                    cell_images = []
                    img_tags = cell.find_all('img')
                    for img_tag in img_tags:
                        src_url = img_tag.get("src")
                        if src_url:
                            cell_images.append({
                                'src': src_url,
                                'alt': img_tag.get('alt', ''),
                                'width': img_tag.get('width'),
                                'height': img_tag.get('height')
                            })

                    for c in range(col_idx, col_idx + colspan):
                        if is_number:
                            if col_content_types[c] == 'text':
                                col_content_types[c] = 'mixed'
                        else:
                            if col_content_types[c] == 'number':
                                col_content_types[c] = 'mixed'

                    for c in range(col_idx, col_idx + colspan):
                        if line_count > col_max_lines[c]:
                            col_max_lines[c] = min(line_count, 3)

                    max_line_length = max(len(line) for line in lines[:3])
                    chinese_chars = sum(1 for c in cell_text if '\u4e00' <= c <= '\u9fff')
                    other_chars = len(cell_text) - chinese_chars
                    content_width = min(
                        int(chinese_chars * Pt(10) + other_chars * Pt(6)) + Pt(12),
                        MAX_COLUMN_WIDTH * colspan
                    )

                    cell_data.append({
                        'row': row_idx,
                        'col': col_idx,
                        'rowspan': rowspan,
                        'colspan': colspan,
                        'text': cell_text,
                        'is_header': cell.name == 'th' or row_idx == 0,
                        'content_width': content_width,
                        'line_count': line_count,
                        'is_number': is_number,
                        'images': cell_images,  # 新增：存储单元格内的图片信息
                        'original_cell': cell,  # 新增：保存原始单元格对象以便后续处理
                        'is_empty': len(cell_text.strip()) == 0
                    })

                    col_idx += colspan
            # 统计每列最大内容长度（含表头和内容）
            col_max_lens = [0] * num_cols
            for data in cell_data:
                for c in range(data['col'], data['col'] + data['colspan']):
                    col_max_lens[c] = max(col_max_lens[c], len(data['text']))

                # 按最大内容长度分配列宽
                total_len = sum(col_max_lens) if sum(col_max_lens) > 0 else 1
                col_widths = [max(int(PAGE_WIDTH * (l / total_len)), MIN_COLUMN_WIDTH) for l in col_max_lens]
                # 确保总宽度不超过页面宽度
                total_width = sum(col_widths)
                if total_width > PAGE_WIDTH:
                    scale = PAGE_WIDTH / total_width
                    col_widths = [int(w * scale) for w in col_widths]
            # 应用列宽
            for i, col in enumerate(table.columns):
                col.width = col_widths[i]
            # 设置表格宽度为100%页面宽度
            tblPr = table._element.tblPr
            tblW = OxmlElement('w:tblW')
            tblW.set(qn('w:w'), str(PAGE_WIDTH))
            tblW.set(qn('w:type'), 'dxa')
            tblPr.append(tblW)
            # 设置表格布局
            tblLayout = OxmlElement('w:tblLayout')
            tblLayout.set(qn('w:type'), 'fixed')
            tblPr.append(tblLayout)
            # 设置表格对齐方式
            tblPr.append(OxmlElement('w:jc'))
            tblPr.jc.set(qn('w:val'), 'center')
            # 添加表格不分页属性
            # 设置表格行不分页
            # 第三遍：填充内容和设置格式
            for data in cell_data:
                cell = table.cell(data['row'], data['col'])
                tcPr = cell._element.tcPr
                if not tcPr.xpath('.//w:tcMar'):
                    tcMar = OxmlElement('w:tcMar')
                    for margin_type in ['left', 'right', 'top', 'bottom']:
                        margin = OxmlElement(f'w:{margin_type}')
                        margin.set(qn('w:w'), '60')
                        margin.set(qn('w:type'), 'dxa')
                        tcMar.append(margin)
                    tcPr.append(tcMar)

                # 设置单元格不分页
                tcPr.append(OxmlElement('w:tcBorders'))
                # 移除noWrap，允许自动换行
                for nowrap in tcPr.xpath('.//w:noWrap'):
                    tcPr.remove(nowrap)
                tcPr.append(OxmlElement('w:vAlign'))
                tcPr.vAlign.set(qn('w:val'), 'center')

                # 处理文本内容
                text = data['text']
                max_lines = col_max_lines[data['col']]
                lines = text.split('\n')

                # 合并单元格
                if data['rowspan'] > 1 or data['colspan'] > 1:
                    end_cell = table.cell(
                        data['row'] + data['rowspan'] - 1,
                        data['col'] + data['colspan'] - 1
                    )
                    cell.merge(end_cell)

                # 不再截断内容，而是通过设置固定行高来控制显示
                cell.text = '\n'.join(lines)

                # 处理单元格内的图片
                if data['images']:
                    # 清除之前设置的文本内容，重新处理
                    cell.text = ''

                    # 先添加文本内容
                    if data['text']:
                        paragraph = cell.paragraphs[0] if cell.paragraphs else cell.add_paragraph()
                        run = paragraph.add_run(data['text'])
                        # 设置文本样式
                        if data['is_header']:
                            run.font.name = 'SimSun'
                            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            run.font.size = Pt(12)
                            run.font.bold = True
                        else:
                            run.font.name = 'SimSun'
                            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            run.font.size = Pt(10.5)
                            run.font.bold = False

                    # 处理图片
                    for img_info in data['images']:
                        src_url = img_info['src']
                        img_path = ""
                        for key, value in img_dict.items():
                            if key in src_url:
                                if key == "draw":
                                    img_path = src_url
                                else:
                                    print(value, src_url)
                                    img_path = os.path.join(value, src_url.split("/")[-1])
                                break
                        if img_path:
                            try:
                                original_img = None
                                if img_path.startswith('http'):
                                    original_img = download_remote_image(img_path)
                                else:
                                    if os.path.exists(img_path):
                                        original_img = Image.open(img_path)
                                if original_img:
                                    # 计算图片最大宽度（英寸）
                                    max_width_inch = min(col_widths[data['col']] / 914400, 2.0)  # 1英寸=914400 EMU，2英寸最大
                                    img_width_px, img_height_px = original_img.width, original_img.height
                                    # 计算原始宽高（英寸）
                                    orig_width_inch = img_width_px / 96 if img_width_px else 1.0
                                    orig_height_inch = img_height_px / 96 if img_height_px else 1.0
                                    # 缩放比例
                                    width_ratio = max_width_inch / orig_width_inch if orig_width_inch else 1.0
                                    # 计算目标宽高（英寸）
                                    target_width_inch = orig_width_inch * width_ratio
                                    target_height_inch = orig_height_inch * width_ratio
                                    # 最小高度1.5英寸
                                    min_height_inch = 1.5
                                    final_height_inch = max(target_height_inch, min_height_inch)
                                    print(
                                        f"图片尺寸计算: 宽度={target_width_inch:.2f}英寸, 高度={final_height_inch:.2f}英寸")
                                    # 插入图片
                                    img_paragraph = cell.add_paragraph()
                                    img_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                                    img_paragraph.paragraph_format.space_before = Pt(3)
                                    img_paragraph.paragraph_format.space_after = Pt(3)
                                    run = img_paragraph.add_run()
                                    if img_path.startswith('http'):
                                        img_byte_arr = BytesIO()
                                        original_img.save(img_byte_arr, format=original_img.format or 'PNG')
                                        img_byte_arr.seek(0)
                                        run.add_picture(img_byte_arr, width=Inches(target_width_inch))
                                    else:
                                        run.add_picture(img_path, width=Inches(target_width_inch))
                                    print(
                                        f"表格内图片插入成功: {img_path}, 尺寸: {target_width_inch:.2f} x {final_height_inch:.2f} 英寸")
                                    # 设置段落行高
                                    # 不要设置图片段落的 line_spacing_rule = WD_LINE_SPACING.EXACTLY
                                    # 可以用默认，或者
                                    img_paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
                                    # 设置表格行高
                                    table_row = cell._element.getparent()
                                    if table_row is not None:
                                        trPr = table_row.get_or_add_trPr()
                                        trHeight = OxmlElement('w:trHeight')
                                        row_height_twips = int(
                                            max(final_height_inch * 1440 + 120, 360))  # 1英寸=1440twips，+120twips边距，最小360
                                        trHeight.set(qn('w:val'), str(row_height_twips))
                                        trHeight.set(qn('w:hRule'), 'atLeast')  # 关键：改为 atLeast
                                        trPr.append(trHeight)
                                else:
                                    print(f"无法获取图片: {img_path}")
                            except Exception as e:
                                print(f"表格内图片插入失败: {e}")
                                error_paragraph = cell.add_paragraph()
                                error_run = error_paragraph.add_run(f"[图片加载失败: {src_url}]")
                                error_run.font.size = Pt(8)
                                error_run.font.color.rgb = RGBColor(255, 0, 0)

                for paragraph in cell.paragraphs:
                    pf = paragraph.paragraph_format
                    pf.left_indent = Pt(0)
                    pf.first_line_indent = Pt(0)
                    pf.space_before = Pt(0)
                    pf.space_after = Pt(0)

                    # 只有在没有图片的情况下才设置固定行高，避免与图片段落冲突
                    if not data['images']:
                        # 设置固定行高为12磅
                        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
                        pf.line_spacing = Pt(14)
                    else:
                        # 对于有图片的单元格，检查是否是图片段落
                        # 如果段落包含图片，跳过行高设置
                        has_image = False
                        for run in paragraph.runs:
                            if run._element.xpath('.//a:blip'):
                                has_image = True
                                break

                        if not has_image:
                            # 对于非图片段落，设置固定行高
                            pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
                            pf.line_spacing = Pt(12)

                    # pf.keep_together = True
                    # pf.keep_with_next = True
                    # pf.widow_control = True

                    # 只有在没有图片的情况下才设置对齐方式，避免与图片段落冲突
                    if not data['images']:
                        if data['is_header']:
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                            pf.keep_with_next = True
                            # 只有不是勘察记录表才设置表头背景色
                            if data['row'] == 0 and not is_kcjl_table:
                                shd = OxmlElement('w:shd')
                                shd.set(qn('w:fill'), 'CCFFFF')  # RGB: 204,255,255
                                tcPr = cell._element.tcPr
                                tcPr.append(shd)
                        elif data['is_number']:
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
                        else:
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT
                    else:
                        # 对于有图片的单元格，检查是否是图片段落
                        has_image = False
                        for run in paragraph.runs:
                            if run._element.xpath('.//a:blip'):
                                has_image = True
                                break

                        if not has_image:
                            # 对于非图片段落，设置对齐方式
                            if data['is_header']:
                                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                                pf.keep_with_next = True
                                # 设置表头背景色为浅蓝色 - 只对第一行设置
                                # if data['row'] == 0:
                                #     shd = OxmlElement('w:shd')
                                #     shd.set(qn('w:fill'), 'CCFFFF')  # RGB: 204,255,255
                                #     tcPr = cell._element.tcPr
                                #     tcPr.append(shd)
                            elif data['is_number']:
                                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
                            else:
                                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT

                for run in paragraph.runs:
                    if data['is_header']:
                        run.font.name = 'SimSun'
                        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                        run.font.size = Pt(12)  # 小四
                        run.font.bold = True
                        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                    else:
                        run.font.name = 'SimSun'
                        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                        run.font.size = Pt(10.5)  # 五号
                        run.font.bold = False
                        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

            # 修改：查找表格下方的段落并设置样式
            # 检查表格后是否有新增段落
            if len(doc.paragraphs) > current_para_count:
                # 获取表格后的第一个段落
                next_paragraph = doc.paragraphs[current_para_count]
                for run in next_paragraph.runs:
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(10.5)  # 5号字
                    run.font.bold = True

        # 处理标题（h1-h3）
        elif tag.name in ['h1', 'h2', 'h3']:
            level = tag.name[1]
            text_title(doc, tag, level)
        # 判断是否需要分页
        # if self_should_page_break(tag):
        #     paragraph.add_run().add_break(WD_BREAK.PAGE)
    print("=============处理html完成=============")
    doc.save(out_path)
    print(f"Word文档已保存为: {out_path}")

    set_page_header_from_page5(out_path, soup)
    # output_directory = None  # 设置为None则使用Word文件所在目录
    # main(out_path, output_directory)
    add_toc_with_libreoffice_final(out_path)


def set_page_header_from_page5(out_path, soup):
    doc = Document(out_path)

    # 1. 确保文档足够长（至少5页）
    # 检查文档是否已经有足够的页数
    # if len(doc.paragraphs) < 4:
    #     # 只添加必要的分页符
    #     for _ in range(4 - len(doc.paragraphs)):
    #         p = doc.add_paragraph()
    #         run = p.add_run()
    #         run.add_break(WD_BREAK.PAGE)

    # 2. 在第4页末尾插入分节符（下一页）
    # 先检查最后一个段落是否为空，如果是则删除
    # if doc.paragraphs and not doc.paragraphs[-1].text.strip():
    #     doc.paragraphs[-1]._element.getparent().remove(doc.paragraphs[-1]._element)

    # 添加分节符
    # new_section = doc.add_section(WD_SECTION_START.NEW_PAGE)

    # 3. 获取两个节
    sections = doc.sections
    for section in sections:
        # 设置页边距（上、下、左、右）
        section.top_margin = Cm(2)  # 上边距 2cm
        section.bottom_margin = Cm(3)  # 下边距 3cm
        section.left_margin = Cm(2.8)  # 左边距 2.8cm
        section.right_margin = Cm(2.6)  # 右边距 2.6cm
    first_section = sections[0]
    second_section = sections[-1]

    # 4. 断开第一节的页眉页脚链接（前4页无页眉页脚）
    first_header = first_section.header
    first_header.is_linked_to_previous = False
    for paragraph in first_header.paragraphs:
        paragraph.clear()

    first_footer = first_section.footer
    first_footer.is_linked_to_previous = False
    for paragraph in first_footer.paragraphs:
        paragraph.clear()

    # 5. 在第二节设置自定义页眉页脚
    header = second_section.header
    header.is_linked_to_previous = False  # 确保第二节的页眉不链接到第一节

    # 清除现有的页眉内容并添加新内容
    header.paragraphs[0].clear() if header.paragraphs else None
    header_paragraph = header.paragraphs[0] if header.paragraphs else header.add_paragraph()

    p_tags = soup.select('p:nth-of-type(2), p:nth-of-type(3)')
    if "方案" in p_tags[0].text:
        text1 = p_tags[0].text[:p_tags[0].text.find("专项施工方案")] + "专项施工方案"
    else:
        text1 = p_tags[0].text

    header_text = text1 if p_tags else "默认页眉"
    print(header_text)
    header_paragraph.text = header_text
    header_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

    # 设置页眉字体
    for run in header_paragraph.runs:
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run.font.size = Pt(10.5)

    # 添加页眉下方分割线
    pPr = header_paragraph._element.get_or_add_pPr()
    pBdr = OxmlElement('w:pBdr')
    pPr.append(pBdr)
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '4')
    bottom.set(qn('w:space'), '1')
    bottom.set(qn('w:color'), '000000')
    pBdr.append(bottom)

    # 6. 设置页码从1开始（剔除前4页）
    sectPr = second_section._sectPr
    pgNumType = OxmlElement('w:pgNumType')
    pgNumType.set(qn('w:start'), '1')  # 页码从1开始
    sectPr.append(pgNumType)

    # 7. 设置页脚（格式：第X页 / 共Y页，Y仅计算第二节的页数）
    footer = second_section.footer
    footer.is_linked_to_previous = False  # 确保第二节的页脚不链接到第一节

    # 清除现有的页脚内容
    footer.paragraphs[0].clear() if footer.paragraphs else None
    footer_paragraph = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    footer_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

    # 添加页脚上方分割线
    pPr = footer_paragraph._element.get_or_add_pPr()
    pBdr = OxmlElement('w:pBdr')
    pPr.append(pBdr)
    top = OxmlElement('w:top')
    top.set(qn('w:val'), 'single')
    top.set(qn('w:sz'), '4')
    top.set(qn('w:space'), '1')
    top.set(qn('w:color'), '000000')
    pBdr.append(top)

    # 添加页码字段（当前页）
    run = footer_paragraph.add_run("第")
    run = footer_paragraph.add_run()
    fldChar = OxmlElement('w:fldChar')
    fldChar.set(qn('w:fldCharType'), 'begin')
    run._element.append(fldChar)
    instrText = OxmlElement('w:instrText')
    instrText.set(qn('xml:space'), 'preserve')
    instrText.text = 'PAGE'
    run._element.append(instrText)
    fldChar = OxmlElement('w:fldChar')
    fldChar.set(qn('w:fldCharType'), 'end')
    run._element.append(fldChar)

    run = footer_paragraph.add_run("页 / 共")

    # 添加总页数字段（仅计算当前节的页数）
    run = footer_paragraph.add_run()
    fldChar = OxmlElement('w:fldChar')
    fldChar.set(qn('w:fldCharType'), 'begin')
    run._element.append(fldChar)
    instrText = OxmlElement('w:instrText')
    instrText.set(qn('xml:space'), 'preserve')
    instrText.text = 'NUMPAGES'  # 使用SECTIONPAGES计算当前节的页数
    run._element.append(instrText)
    fldChar = OxmlElement('w:fldChar')
    fldChar.set(qn('w:fldCharType'), 'end')
    run._element.append(fldChar)
    run = footer_paragraph.add_run("页")

    # 设置页脚字体
    for run in footer_paragraph.runs:
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run.font.size = Pt(10.5)
    # 设置页脚向上移动3厘米
    # 在节属性中设置页脚边距
    section.footer_distance = Inches(0.9)
    # 检查并删除最后一个空白段落（如果有）
    if doc.paragraphs and not doc.paragraphs[-1].text.strip():
        doc.paragraphs[-1]._element.getparent().remove(doc.paragraphs[-1]._element)

    doc.save(out_path)
    # print(f"Word文档已保存为: {out_path}")


def text_alignment_normal(style_list, paragraph):
    """设置段落对齐方式"""
    if "text-align: center" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
    elif "text-align: right" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
    elif "text-align: left" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT


def text_title(doc, tag, level):
    """设置标题样式（固定28磅行距+首行缩进）"""
    title = doc.add_heading(level=int(level))
    set_fixed_line_spacing(title)
    title.paragraph_format.first_line_indent = Pt(28)

    run = title.add_run(tag.get_text().strip())

    set_font_style(run, level=str(level))


def set_font_style(run, level=None):
    if level == '1':
        run.font.bold = True
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run.font.size = Pt(16)  # 3号字
        # run.font.name = 'FZHei-B01'
        # run._element.rPr.rFonts.set(qn('w:eastAsia'), '方正黑体_GBK')
    elif level == '2':
        run.font.bold = True
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        # run.font.name = 'KaiTi_GB2312'
        # run._element.rPr.rFonts.set(qn('w:eastAsia'), '楷体_GB2312')
        run.font.size = Pt(14)  # 4号字
    elif level == '3':
        run.font.bold = True
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        # run.font.name = 'FZFangSong-Z02'  # 方正仿宋的英文名
        # run._element.rPr.rFonts.set(qn('w:eastAsia'), '方正仿宋_GBK')
        run.font.size = Pt(14)  # 4号字
    else:
        run.font.bold = False
        # run.font.name = 'FZFangSong-Z02'  # 方正仿宋的英文名
        # run._element.rPr.rFonts.set(qn('w:eastAsia'), '方正仿宋_GBK')
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run.font.size = Pt(14)  # 4号字
    run.font.color.rgb = RGBColor(0, 0, 0)  # 纯黑色


def remove_existing_text_toc(docx_path):
    """删除文档中已有的纯文本书目录（通过Heading 1样式识别一级标题）"""
    try:
        doc = Document(docx_path)
        paragraphs = doc.paragraphs
        toc_start_idx = None
        first_heading_idx = None  # 第一个一级标题的位置

        # 目录标题模式（匹配"目录"或"目 录"）
        toc_title_pattern = r"^目\s*录$"

        # 第一步：找到目录起始位置和第一个一级标题位置
        for i, para in enumerate(paragraphs):
            para_text = para.text.strip()

            # 查找目录标题
            if toc_start_idx is None and re.match(toc_title_pattern, para_text):
                toc_start_idx = i
                print(f"找到目录标题: 第{i + 1}段 - {para_text}")
                continue

            # 查找第一个一级标题（在目录之后才开始查找）
            if toc_start_idx is not None and first_heading_idx is None:
                # 优先通过样式识别（最可靠的方式）
                if para.style.name.startswith("Heading"):
                    first_heading_idx = i
                    print(f"通过样式找到一级标题: 第{i + 1}段 - {para_text}")
                    break

        # 第二步：执行删除操作
        if toc_start_idx is not None and first_heading_idx is not None:
            # 确保一级标题在目录之后
            if first_heading_idx > toc_start_idx:
                # 计算要删除的范围（目录开始到一级标题之前）
                start = toc_start_idx + 2
                end = first_heading_idx - 1

                print(f"删除目录范围: 第{start + 1}段到第{end + 1}段")
                print("删除的目录内容预览:")
                for i in range(start, end + 1):
                    print(f"  第{i + 1}段: {paragraphs[i].text.strip()[:50]}...")

                # 从后往前删除，避免索引问题
                for i in range(end, start - 1, -1):
                    if i < len(paragraphs):
                        p = paragraphs[i]
                        p._element.getparent().remove(p._element)

                doc.save(docx_path)
                print(f"成功删除 {end - start + 1} 个目录段落")
            else:
                print("第一个一级标题在目录之前，不执行删除操作")
        elif toc_start_idx is not None:
            print("找到目录标题，但未找到一级标题，尝试替代方案...")
            # 替代方案：如果找不到一级标题，删除目录后20个段落
            start = toc_start_idx
            end = min(toc_start_idx + 20, len(paragraphs) - 1)

            print(f"替代方案 - 删除目录范围: 第{start + 1}段到第{end + 1}段")
            for i in range(end, start - 1, -1):
                if i < len(paragraphs):
                    p = paragraphs[i]
                    p._element.getparent().remove(p._element)

            doc.save(docx_path)
            print(f"替代方案 - 成功删除 {end - start + 1} 个段落")
        else:
            print("未找到目录标题，无需删除")

    except Exception as e:
        print(f"删除原有目录时出错: {e}")
        traceback.print_exc()


def add_toc_with_libreoffice_final(docx_path):
    """
    使用LibreOffice命令为Word文档添加带超链接的目录（最终版本）
    :param docx_path: Word文件路径
    """
    try:
        pf = platform.system()
        if "Windows" in pf:
            print("当前系统不是Linux，跳过LibreOffice目录添加")
            return
        elif "Linux" in pf:
            print("正在使用LibreOffice添加目录...")

            # 检查LibreOffice是否已安装
            try:
                subprocess.run(['soffice', '--version'], capture_output=True, check=True, timeout=10)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
                print("LibreOffice未安装或不可用，跳过目录添加")
                return
            try:
                # 启动LibreOffice服务（增加超时时间）
                print("启动LibreOffice服务...")
                try:
                    # 使用更长的超时时间和更好的参数
                    subprocess.run([
                        'soffice',
                        '--headless',
                        '--accept=socket,host=localhost,port=2002;urp;StarOffice.ComponentContext',
                        '--nofirststartwizard'
                    ], capture_output=True, timeout=30)

                    # 等待服务启动
                    print("等待服务启动...")
                    import time
                    time.sleep(10)  # 增加等待时间

                    # 检查服务是否成功启动
                    try:
                        import socket
                        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        sock.settimeout(5)
                        result = sock.connect_ex(('localhost', 2002))
                        sock.close()
                        if result != 0:
                            print("LibreOffice服务启动失败，端口2002不可用")
                            return
                    except Exception as e:
                        print(f"检查服务状态失败: {e}")
                        return

                except subprocess.TimeoutExpired:
                    print("LibreOffice服务启动超时，尝试使用备用方法")
                    # 尝试使用不同的端口
                    try:
                        subprocess.run([
                            'soffice',
                            '--headless',
                            '--accept=socket,host=localhost,port=2003;urp;StarOffice.ComponentContext',
                            '--nofirststartwizard'
                        ], capture_output=True, timeout=30)
                        import time
                        print("LibreOffice服务启动成功！！！")
                        time.sleep(10)
                    except subprocess.TimeoutExpired:
                        print("备用端口也启动失败，跳过LibreOffice目录添加")
                        return
                # 先删除已有的纯文本书目录
                remove_existing_text_toc(docx_path)
                print("执行目录添加脚本...")
                add_table_of_contents(docx_path)
            except subprocess.TimeoutExpired:
                print("LibreOffice操作超时")
            except Exception as e:
                print(f"LibreOffice操作失败: {e}")
            print("LibreOffice目录添加成功")
    except Exception as e:
        print(f"添加目录失败: {e}")
    # 插入目录后，插入分页符
    insert_page_break_after_toc_break(docx_path)


def add_table_of_contents(doc_path):
    try:
        import uno
        localContext = uno.getComponentContext()
        resolver = localContext.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", localContext)
        context = resolver.resolve("uno:socket,host=localhost,port=2003;urp;StarOffice.ComponentContext")
        desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
        print("连接成功")
        # 打开文档
        url = uno.systemPathToFileUrl(str(doc_path))
        doc = desktop.loadComponentFromURL(url, "_blank", 0, ())

        if not doc.supportsService("com.sun.star.text.TextDocument"):
            print("不是Writer文档，无法添加目录")
            doc.close(True)
            return

        text = doc.Text
        cursor = text.createTextCursor()
        cursor.gotoStart(False)

        toc = doc.createInstance("com.sun.star.text.ContentIndex")
        toc.setPropertyValue("Title", "")
        toc.setPropertyValue("Level", 3)
        toc.setPropertyValue("CreateFromOutline", True)

        # 遍历段落，查找“目  录”或“目录”
        enum = text.createEnumeration()
        found = False
        while enum.hasMoreElements():
            para = enum.nextElement()
            if para.supportsService("com.sun.star.text.Paragraph"):
                para_text = para.getString().replace(" ", "")
                if "目录" in para_text:
                    cursor.gotoRange(para.End, False)
                    text.insertTextContent(cursor, toc, False)
                    found = True
                    break

        if not found:
            print("未找到“目录”段落，目录未插入。")

        # 先设置目录样式字体
        styles = doc.StyleFamilies.getByName("ParagraphStyles")
        for i in range(1, 10):
            style_name = f"Contents {i}"
            if styles.hasByName(style_name):
                style = styles.getByName(style_name)
                style.CharFontName = "SimSun"
                style.CharHeight = 14

        # 再递归设置内容（可选）
        def set_font_recursively(element):
            try:
                if hasattr(element, 'CharFontName'):
                    element.CharFontName = "SimSun"
                    element.CharHeight = 14
                if hasattr(element, 'createEnumeration'):
                    enum = element.createEnumeration()
                    while enum.hasMoreElements():
                        set_font_recursively(enum.nextElement())
            except Exception as e:
                pass  # 忽略个别对象不支持属性

        for index in doc.getDocumentIndexes():
            toc_text = index.Anchor
            set_font_recursively(toc_text)
            # 刷新所有目录字段，确保目录页码和实际页码一致
            index.update()

        doc.store()
        doc.close(True)
        print("目录添加成功")

    except Exception as e:
        traceback.print_exc()
        print(f"添加目录时出错: {e}")
        try:
            doc.close(False)
        except:
            pass


def update_toc_with_libreoffice_cli(docx_path):
    """
    使用LibreOffice命令行直接更新目录
    原理：让LibreOffice完整打开文档并保存，触发自动更新
    """
    if not os.path.exists(docx_path):
        raise FileNotFoundError(f"文档不存在: {docx_path}")

    # 创建临时文件用于输出（避免覆盖原文件）
    temp_dir = tempfile.mkdtemp()
    file_name = os.path.basename(docx_path)
    temp_output = os.path.join(temp_dir, file_name)

    # 构建LibreOffice命令
    # --infilter确保正确识别Word格式
    # --norestore禁用恢复模式
    cmd = [
        'soffice',
        '--headless',
        '--norestore',
        '--nologo',
        '--infilter=Microsoft Word 2007-2013 XML',
        f'--convert-to', 'docx',
        '--outdir', temp_dir,
        docx_path
    ]

    try:
        # 第一次转换：触发目录更新
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            text=True
        )

        if result.returncode != 0:
            print(f"LibreOffice错误输出: {result.stderr}")
            raise Exception(f"转换失败，返回码: {result.returncode}")

        # 确保输出文件存在
        if not os.path.exists(temp_output):
            raise Exception("LibreOffice未生成输出文件")

        # 第二次转换：确保所有字段都已更新
        time.sleep(3)
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            text=True
        )

        # 替换原文件
        os.replace(temp_output, docx_path)
        print(f"目录更新成功，已保存到: {docx_path}")

    except subprocess.TimeoutExpired:
        raise Exception("LibreOffice处理超时")
    except Exception as e:
        print(f"更新失败: {str(e)}")
        raise
    finally:
        # 清理临时文件
        try:
            for file in os.listdir(temp_dir):
                os.remove(os.path.join(temp_dir, file))
            os.rmdir(temp_dir)
        except:
            pass


def add_table_of_contents1(doc_path):
    try:
        import uno
        localContext = uno.getComponentContext()
        resolver = localContext.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", localContext)
        context = resolver.resolve("uno:socket,host=localhost,port=2003;urp;StarOffice.ComponentContext")
        desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
        print("连接成功")
        # 打开文档
        url = uno.systemPathToFileUrl(str(doc_path))
        doc = desktop.loadComponentFromURL(url, "_blank", 0, ())

        if not doc.supportsService("com.sun.star.text.TextDocument"):
            print("不是Writer文档，无法添加目录")
            doc.close(True)
            return

        text = doc.Text
        cursor = text.createTextCursor()
        cursor.gotoStart(False)

        toc = doc.createInstance("com.sun.star.text.ContentIndex")
        toc.setPropertyValue("Title", "")
        toc.setPropertyValue("Level", 3)
        toc.setPropertyValue("CreateFromOutline", True)

        # 遍历段落，查找“目  录”或“目录”
        enum = text.createEnumeration()
        found = False
        while enum.hasMoreElements():
            para = enum.nextElement()
            if para.supportsService("com.sun.star.text.Paragraph"):
                para_text = para.getString().replace(" ", "")
                if "目录" in para_text:
                    cursor.gotoRange(para.End, False)
                    text.insertTextContent(cursor, toc, False)
                    found = True
                    break

        if not found:
            print("未找到“目录”段落，目录未插入。")

        # 先设置目录样式字体
        styles = doc.StyleFamilies.getByName("ParagraphStyles")
        for i in range(1, 10):
            style_name = f"Contents {i}"
            if styles.hasByName(style_name):
                style = styles.getByName(style_name)
                style.CharFontName = "SimSun"
                style.CharHeight = 14

        # 再递归设置内容（可选）
        def set_font_recursively(element):
            try:
                if hasattr(element, 'CharFontName'):
                    element.CharFontName = "SimSun"
                    element.CharHeight = 14
                if hasattr(element, 'createEnumeration'):
                    enum = element.createEnumeration()
                    while enum.hasMoreElements():
                        set_font_recursively(enum.nextElement())
            except Exception as e:
                pass  # 忽略个别对象不支持属性

        # --------------------------
        # 关键步骤2：超强度目录更新策略
        # --------------------------
        indexes = doc.getDocumentIndexes()
        update_strategy = [3, 2, 4, 3]  # 动态延迟策略

        for index in indexes:
            for i, delay in enumerate(update_strategy, 1):
                index.update()
                print(f"高强度更新第{i}次，延迟{delay}秒")
                time.sleep(delay)
                if i % 2 == 0:
                    doc.store()
                    print(f"第{i}次更新后保存")

        # 首次关闭文档
        doc.store()
        doc.close(True)
        print("首次关闭，清除内存缓存")
        time.sleep(4)

        # --------------------------
        # 关键步骤3：二次打开+最终校验
        # --------------------------
        doc = desktop.loadComponentFromURL(url, "_blank", 0, ())
        indexes = doc.getDocumentIndexes()

        if indexes.hasElements():
            print("二次打开文档，执行最终校验")
            view_cursor = doc.getCurrentController().getViewCursor()
            for _ in range(3):
                view_cursor.gotoEnd(False)
                time.sleep(1.5)
                view_cursor.gotoStart(False)
                time.sleep(1.5)

            for index in indexes:
                for i in range(2):
                    index.update()
                    print(f"最终校验更新第{i + 1}次")
                    time.sleep(3)

            doc.store()
            time.sleep(2)
            doc.store()
            doc.close(True)
            print("目录最终更新完成，页码应已同步")

    except Exception as e:
        traceback.print_exc()
        print(f"添加目录时出错: {e}")
        try:
            doc.close(False)
        except:
            pass


def insert_page_break_after_toc_break(docx_path):
    """
    找到内容为__TOC_BREAK__的段落，在其后插入分页符，并删除该段落。
    """
    from docx import Document
    from docx.enum.text import WD_BREAK
    doc = Document(docx_path)
    paragraphs = doc.paragraphs
    idx = None
    for i, p in enumerate(paragraphs):
        if p.text.strip() == "__TOC_BREAK__":
            idx = i
            break
    if idx is not None:
        # 在该段落后插入分页符
        if idx + 1 < len(paragraphs):
            next_para = paragraphs[idx + 1]
            next_para.insert_paragraph_before().add_run().add_break(WD_BREAK.PAGE)
        else:
            # 如果是最后一个段落，直接加分页符
            p = doc.add_paragraph()
            p.add_run().add_break(WD_BREAK.PAGE)
        # 删除该标识段落
        p = paragraphs[idx]
        p._element.getparent().remove(p._element)
        doc.save(docx_path)


if __name__ == "__main__":
    data = {
        "防护网展放示意图": "<img src=\"/data/draw/out18_ed38c467-7b82-4a26-8b70-fe7f61c3b336.png\" />",
        "跨越高速公路封网俯视示意图": "<img src=\"/data/draw/out8_64a6574d-3fe8-4aa8-9c83-eed02a2f2e8e.png\" />",
        "跨越封网侧面示意图": "<img src=\"/data/draw/out1_935cb83a-9982-4f0d-8f21-fe3414aa4487.png\" />",
        "交叉跨越俯视示意图": "<img src=\"/data/draw/out3_e7d28590-a02c-436a-a9a6-ab1e8b3f77d6.png\" />",
        "跨越架正面示意图_大号侧": "<img src=\"/data/draw/out10_10d2ae5a-ab35-4fa5-89d4-3f41af6f3f2e.png\" />",
        "跨越架拉线及地锚设置示意图": "<img src=\"/data/draw/out11_3230eac5-b4ea-4cff-974a-988284fdf90d.png\" />",
        "跨越架正面示意图_小号侧": "<img src=\"/data/draw/out10_f9b0e19d-0b14-4557-b939-9a8d0ef1bc23.png\" />",
        "跨越高速公路侧面示意图": "<img src=\"/data/draw/out9_358f70ac-6f5c-4616-bfc4-7505b293939c.png\" />"
    }
    docx_name_prefix = '1.跨越运行输电线路施工方案模板（标注版）-20250901'
    # html_path = Path('static/test1/', f'{docx_name_prefix}.html').resolve()
    # images_dir = Path(f"app/static/images/",docx_name_prefix).resolve()
    # img_dir = "http://120.26.193.92:90/data/draw/"
    # img_dict = {"static":images_dir,"draw":img_dir}
    # docx_path = Path(f'static/test1/', f'{docx_name_prefix}_{str(uuid.uuid4())}.docx').resolve()
    html_path = Path(f'{docx_name_prefix}.html').resolve()
    images_dir = Path('images').resolve()
    img_dir = "http://120.26.193.92:90/data/draw/"
    img_dict = {"static": images_dir, "draw": img_dir}
    docx_path = Path(f'{docx_name_prefix}_{str(uuid.uuid4())}.docx').resolve()
    # 打开并读取HTML文件
    with open(html_path, 'r', encoding='utf-8') as file:
        content = file.read()
        for key, val in data.items():
            content = content.replace('${%s}' % key, val)
    print(images_dir, img_dir)
    html_to_word(docx_path, content, img_dict)

    # 在Linux系统下使用LibreOffice添加带超链接的目录
    # add_toc_with_libreoffice_final(docx_path)
