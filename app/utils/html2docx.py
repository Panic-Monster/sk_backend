import os
from pathlib import Path
import uuid
import subprocess
import time
import socket
import traceback
import tempfile
import re
from urllib.parse import quote
from PIL import Image
from bs4 import BeautifulSoup, NavigableString
from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor, Twips
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT, WD_LINE_SPACING, WD_BREAK, WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml.shared import OxmlElement
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.section import WD_SECTION_START, WD_ORIENT
from docx.oxml.ns import qn
from docx.oxml import parse_xml
from io import BytesIO
from docx.opc.exceptions import PackageNotFoundError
import platform

# 全局变量用于存储特殊表格信息
risk_tables_info = []
construction_tables_info = []

# 图片尺寸常量
MIN_WIDTH = Inches(2.0)  # 最小图片宽度
MIN_HEIGHT = Inches(1.5)  # 最小图片高度


def set_fixed_line_spacing(paragraph):
    """设置固定行距为28磅"""
    paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    paragraph.paragraph_format.line_spacing = Pt(28)


def download_remote_image(url):
    """下载远程图片并返回PIL Image对象"""
    try:
        import requests
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return Image.open(BytesIO(response.content))
    except Exception as e:
        print(f"下载远程图片失败: {e}")
        return None


def insert_image_to_paragraph(paragraph, img_path, max_width, is_first_image=False):
    """将图片插入到指定段落中，固定宽度为6.0英寸，高度自适应"""
    try:
        # 导入所需模块
        from PIL import Image
        from io import BytesIO
        from docx.shared import Inches
        import requests  # 用于下载远程图片
        import traceback
        def download_remote_image(url):
            """下载远程图片并返回Image对象"""
            try:
                response = requests.get(url, timeout=10)
                response.raise_for_status()
                return Image.open(BytesIO(response.content))
            except Exception as e:
                print(f"下载图片失败: {e}")
                return None

        if img_path.startswith('http'):
            img = download_remote_image(img_path)
            if img is None:
                raise Exception("无法下载远程图片")
        else:
            img = Image.open(img_path)

        # 计算图片原始宽高比
        orig_width = img.width
        orig_height = img.height
        aspect_ratio = orig_height / orig_width  # 高/宽比例
        # 固定最终宽度为6.0英寸
        final_width = Inches(5.5)

        # 根据宽高比计算自适应高度
        final_height = Inches(final_width.inches * aspect_ratio)
        if final_height.inches > 9:
            final_height = Inches(8.6)
        # 首张图片特殊处理（宽度仍保持6.0英寸，按比例缩小）
        if is_first_image:
            final_width = Inches(6.0 / 2)
            final_height = Inches(final_width.inches * aspect_ratio)

        # 插入图片
        run = paragraph.add_run()
        if img_path.startswith('http'):
            img_byte_arr = BytesIO()
            img.save(img_byte_arr, format=img.format)
            img_byte_arr.seek(0)
            run.add_picture(img_byte_arr, width=final_width, height=final_height)
        else:
            run.add_picture(img_path, width=final_width, height=final_height)

        # 输出处理信息
        print(f"图片处理完成 - 原始尺寸: {orig_width}x{orig_height}像素, "
              f"最终尺寸: {final_width.inches:.2f}x{final_height.inches:.2f}英寸")
        return True
    except Exception as e:
        print(f"图片插入失败: {e}")
        traceback.print_exc()
        return False


def html_to_word(out_path, file_content, img_dict):
    """将HTML内容转换为Word文档（图片上下环绕+首行缩进28磅）"""
    global risk_tables_info, construction_tables_info, tension_tables_info, calculation_tables_info
    risk_tables_info = []  # 重置全局变量
    construction_tables_info = []  # 重置施工计划表信息
    tension_tables_info = []  # 新增：放线牵张力表信息
    calculation_tables_info = []  # 新增：计算相关表格信息

    doc = Document()
    # 设置全局默认样式
    normal_style = doc.styles['Normal']
    normal_style.paragraph_format.space_before = Pt(0)
    normal_style.paragraph_format.space_after = Pt(0)
    normal_style.paragraph_format.first_line_indent = Pt(28)
    normal_style.font.name = "SimSun"
    normal_style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    soup = BeautifulSoup(file_content, 'html.parser')

    # 查找所有的p标签
    p_tags = soup.find_all('p')

    # 逐个检查并删除空的p标签
    for tag in p_tags:
        # 检查标签是否真的为空
        is_empty = False

        # 情况1：没有任何内容
        if len(tag.contents) == 0:
            is_empty = True
        # 情况2：只有一个内容节点且是空白字符串
        elif len(tag.contents) == 1:
            content = tag.contents[0]
            # 检查是否是字符串类型且去除空白后为空
            if isinstance(content, NavigableString) and str(content).strip() == '':
                is_empty = True

        if is_empty:
            tag.decompose()

    doc_title_name = "default_filename"
    first_p_processed = False
    print("=============开始处理html=============")
    p_counter = 0
    img_counter = 0
    processed_captions = set()
    last_text = None
    table_counter = 0
    processed_tables = set()

    # 保存原始页面设置，用于恢复
    original_orientation = None
    original_page_width = None
    original_page_height = None

    # 新增：跟踪是否为现场勘察记录下方的表格
    is_following_kcjl = False
    # 新增：记录勘察记录标题的位置，用于清除空行
    kcjl_title_pos = None

    # 新增：标记是否处理到"附件二"之后的内容
    after_attachment_two = False

    # 第一步：分析HTML结构，找出所有需要特殊格式的段落
    all_tags = list(soup.find_all())
    print(f"总共找到 {len(all_tags)} 个标签")

    # 记录需要特殊格式的段落
    special_format_tags = set()
    kcjl_position = None

    # 查找勘察记录的位置
    for i, tag in enumerate(all_tags):
        if tag.name in ['h1']:
            text = tag.get_text().strip()
            if "勘察记录" in text:
                kcjl_position = i
                print(f"发现勘察记录在第 {i} 个位置: {text[:50]}")
                break
    # 标记勘察记录之前的所有表格前段落
    if kcjl_position is not None:
        # 修复：检查勘察记录之前的所有标签，不限制数量
        for i in range(kcjl_position):
            tag = all_tags[i]
            if tag.name == 'p' and tag.get_text().strip().startswith('表'):
                next_tag = tag.find_next_sibling()

                # 跳过p标签和table标签之间的所有空内容标签
                while next_tag is not None:
                    # 如果遇到表格标签，停止跳过
                    if next_tag.name == 'table':
                        break
                    # 如果是空内容标签，继续跳过
                    if not next_tag.get_text().strip():
                        next_tag = next_tag.find_next_sibling()
                    else:
                        # 如果遇到非空内容标签，说明这不是直接指向表格的段落
                        next_tag = None
                        break
                if next_tag and next_tag.name == 'table':
                    special_format_tags.add(tag)

    # 第二步：处理所有标签
    for i, tag in enumerate(all_tags):
        # 处理图片容器（并排显示的图片）
        if tag.name == 'div' and tag.get('class') == ['image-container']:
            image_items = tag.find_all('div', class_='image-item')
            if len(image_items) <= 1:
                continue  # 单张图片不特殊处理

            print(f"发现图片容器，包含 {len(image_items)} 张图片，将并排显示")

            # 获取页面可用宽度
            section = doc.sections[0]
            page_width = section.page_width - section.left_margin - section.right_margin
            max_image_width = page_width / len(image_items) * 0.9  # 每张图片最大宽度，留10%间距

            # 创建表格来并排显示图片
            table = doc.add_table(rows=1, cols=len(image_items))
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = True

            # 移除表格边框
            tblPr = table._element.tblPr
            tblBorders = OxmlElement('w:tblBorders')
            for border_name in ['top', 'left', 'bottom', 'right', 'insideH', 'insideV']:
                border = OxmlElement(f'w:{border_name}')
                border.set(qn('w:val'), 'none')
                tblBorders.append(border)
            tblPr.append(tblBorders)

            # 向表格中添加图片
            for j, item in enumerate(image_items):
                img_tag = item.find('img')
                if not img_tag:
                    continue

                src_url = img_tag.get("src")
                img_path = ""
                for key, value in img_dict.items():
                    if key in src_url:
                        img_path = os.path.join(value, src_url.split("/")[-1])
                        break

                if not img_path:
                    print(f"找不到图片: {src_url} 检查图片地址！")
                    continue

                # 获取单元格并插入图片
                cell = table.cell(0, j)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                paragraph = cell.add_paragraph()
                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

                # 插入图片
                insert_image_to_paragraph(paragraph, img_path, max_image_width)

            img_counter += len(image_items)
            # 标记这些图片已处理，避免被重复处理
            for item in image_items:
                img_tag = item.find('img')
                if img_tag:
                    img_tag['processed'] = 'true'

            # 添加段落间距
            para = doc.add_paragraph()
            para.paragraph_format.space_before = Pt(3)
            para.paragraph_format.space_after = Pt(3)

            # 处理完图片容器后继续处理其他标签
            continue

        # 跳过已处理的图片
        if tag.name == 'img' and tag.get('processed') == 'true':
            continue

        if tag.name == 'title':
            doc_title_name = tag.text.strip()
            continue

        # 处理段落（p、div等非表格/标题内容）
        if tag.name in ['p', 'div'] and not tag.find('img'):
            # 检查是否已被作为图片说明处理过
            if tag in processed_captions:
                continue
            # 检查是否已被作为表格说明处理过
            if tag in processed_tables:
                continue

            text = tag.get_text().strip()
            if not text:
                continue

            paragraph = doc.add_paragraph()
            set_fixed_line_spacing(paragraph)

            # 检查是否是标题后的第一个段落
            if len(doc.paragraphs) > 1 and doc.paragraphs[-2].style.name.startswith("Heading"):
                paragraph.paragraph_format.space_before = Pt(0)

            if tag.name == 'p':
                p_counter += 1

                # 关键部分：检查是否需要特殊格式
                if tag in special_format_tags:
                    run = paragraph.add_run(text)
                    # 明确设置段落格式 - 居中
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                    # 取消首行缩进
                    paragraph.paragraph_format.first_line_indent = Pt(0)
                    # 设置段落间距
                    paragraph.paragraph_format.space_before = Pt(6)
                    paragraph.paragraph_format.space_after = Pt(6)

                    # 明确设置字体格式 - 宋体五号
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(9)  # 五号字对应10.5磅
                    run.font.bold = False

                # 原有的其他条件处理
                elif not first_p_processed:
                    for _ in range(2):
                        paragraph.insert_paragraph_before()
                    run = paragraph.add_run(text)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)
                    run.font.bold = False
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                    first_p_processed = True
                    for _ in range(6):
                        run.add_break(WD_BREAK.LINE)

                elif p_counter == 2:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)
                    run.font.bold = False

                elif p_counter == 3:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)
                    run.font.bold = False

                elif p_counter == 4:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)
                    run.font.bold = False
                    for _ in range(10):
                        paragraph.insert_paragraph_before()

                elif p_counter == 5:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)
                    run.font.bold = False

                elif "日期" in text and "年" in text and "月" in text:
                    run = paragraph.add_run(text)
                    paragraph.paragraph_format.keep_together = True
                    paragraph.paragraph_format.keep_with_next = True
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(14)

                    # 关键设置1：段落格式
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

                    # 关键设置2：字符间距
                    rPr = run._element.get_or_add_rPr()

                    # 2.1 压缩字符间距
                    spacing = OxmlElement("w:spacing")
                    spacing.set(qn("w:val"), "-1")  # 缩小1磅
                    rPr.append(spacing)

                    # 2.2 禁止字符缩放
                    scale = OxmlElement("w:w")
                    scale.set(qn("w:val"), "100")  # 100%不缩放
                    rPr.append(scale)

                    # 关键设置3：页面边距
                    sectPr = doc.sections[0]._sectPr
                    pgMar = OxmlElement("w:pgMar")
                    pgMar.set(qn("w:left"), "720")  # 1英寸左边距
                    pgMar.set(qn("w:right"), "720")  # 1英寸右边距
                    sectPr.append(pgMar)

                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                    for _ in range(3):
                        paragraph.insert_paragraph_before()

                else:
                    # 普通段落处理
                    if after_attachment_two:
                        paragraph.clear()
                        for child in tag.contents:
                            if child.name == 'sub':
                                sub_text = child.get_text().strip()
                                if sub_text:
                                    run = paragraph.add_run(sub_text)
                                    set_font_style(run, level=None)
                                    rPr = run._element.get_or_add_rPr()
                                    vertAlign = OxmlElement("w:vertAlign")
                                    vertAlign.set(qn("w:val"), "subscript")
                                    rPr.append(vertAlign)
                            elif child.name == 'sup':
                                sup_text = child.get_text().strip()
                                if sup_text:
                                    run = paragraph.add_run(sup_text)
                                    set_font_style(run, level=None)
                                    rPr = run._element.get_or_add_rPr()
                                    vertAlign = OxmlElement("w:vertAlign")
                                    vertAlign.set(qn("w:val"), "superscript")
                                    rPr.append(vertAlign)
                            elif isinstance(child, NavigableString):
                                plain_text = str(child).strip()
                                if plain_text:
                                    run = paragraph.add_run(plain_text)
                                    set_font_style(run, level=None)
                    else:
                        run = paragraph.add_run(text)
                        set_font_style(run, level=None)

                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)

                # 处理特殊标题：编审批页、目录、附件一、附件二
                if "编审批页" in text or "目  录" in text or "目录" in text:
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

        # 处理图片（div或p标签包含img）
        elif (tag.name == 'div' or tag.name == 'p'):
            # 查找当前标签下所有未处理的img
            img_tags = tag.find_all('img', attrs={'processed': lambda x: x != 'true'})
            if not img_tags:
                continue

            # 检查是否是图片容器内的图片（已处理）
            if tag.find_parent('div', class_='image-container'):
                continue

            # 检查是否包含多个图片
            if len(img_tags) > 1:
                print(f"发现一个标签包含 {len(img_tags)} 张图片，将垂直排列显示")

                # 检查是否是特殊图片组（施工区域标牌及设施布设图）
                is_special_image_group = False
                special_image_caption = "施工区域标牌及设施布设图"

                # 检查标签文本或相邻标签是否包含特殊图名
                tag_text = tag.get_text().replace(" ", "").strip().replace("\n", "").strip()
                if special_image_caption in tag_text:
                    is_special_image_group = True
                else:
                    next_tag = tag.find_next_sibling()
                    while next_tag is not None:
                        if not next_tag.get_text().strip():
                            next_tag = next_tag.find_next_sibling()
                        else:
                            next_caption = next_tag.get_text().replace(" ", "").strip().replace("\n", "").strip()
                            if special_image_caption in next_caption:
                                is_special_image_group = True
                            break

                # 特殊图片组处理（横向页面，垂直排列）
                if is_special_image_group:
                    # 保存当前章节设置
                    current_section = doc.sections[-1]
                    original_orientation = current_section.orientation
                    original_page_width = current_section.page_width
                    original_page_height = current_section.page_height
                    original_left_margin = current_section.left_margin
                    original_right_margin = current_section.right_margin
                    original_top_margin = current_section.top_margin
                    original_bottom_margin = current_section.bottom_margin

                    # 添加新的横向章节
                    new_section = doc.add_section()
                    new_section.orientation = WD_ORIENT.LANDSCAPE
                    new_section.page_width = Cm(29.7)
                    new_section.page_height = Cm(21)
                    new_section.left_margin = Cm(1.5)
                    new_section.right_margin = Cm(1.5)
                    new_section.top_margin = Cm(1.5)
                    new_section.bottom_margin = Cm(1.5)

                    # 计算图片最大尺寸
                    page_width = new_section.page_width - new_section.left_margin - new_section.right_margin
                    page_height = new_section.page_height - new_section.top_margin - new_section.bottom_margin
                    max_width = min(page_width * 0.9, Cm(25))
                    max_height = min(page_height * 0.4, Cm(10))  # 每张图片高度不超过页面40%

                    # 垂直排列特殊图片
                    for j, img_tag in enumerate(img_tags):
                        src_url = img_tag.get("src")
                        img_path = ""
                        for key, value in img_dict.items():
                            if key in src_url:
                                if key == "img":
                                    img_path = src_url
                                else:
                                    img_path = os.path.join(value, src_url.split("/")[-1])

                        if not img_path:
                            print(f"找不到特殊图片: {src_url}")
                            continue

                        # 创建独立段落插入图片
                        paragraph = doc.add_paragraph()
                        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

                        # 清除缩进
                        paragraph_format = paragraph.paragraph_format
                        paragraph_format.left_indent = Pt(0)
                        paragraph_format.right_indent = Pt(0)
                        paragraph_format.first_line_indent = Pt(0)
                        paragraph_format.space_before = Pt(12) if j > 0 else Pt(0)
                        paragraph_format.space_after = Pt(6)

                        # 插入图片
                        try:
                            run = paragraph.add_run()
                            run.add_picture(img_path, width=max_width, height=max_height)
                            img_tag['processed'] = 'true'
                            img_counter += 1

                            # 为每张图片添加序号说明
                            img_caption = f"{special_image_caption}（{j + 1}/{len(img_tags)}）"
                            caption_paragraph = doc.add_paragraph()
                            caption_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                            run = caption_paragraph.add_run(img_caption)
                            run.font.name = 'SimSun'
                            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            run.font.size = Pt(9)

                        except Exception as e:
                            print(f"特殊图片组中图片处理失败: {e}")
                            paragraph.add_run(f"[图片加载失败：{special_image_caption}（{j + 1}/{len(img_tags)}）]")

                    # 处理整体图片说明
                    caption_text = special_image_caption
                    next_tag = tag.find_next_sibling()
                    while next_tag is not None:
                        if not next_tag.get_text().strip():
                            next_tag = next_tag.find_next_sibling()
                        else:
                            caption_text = next_tag.get_text().replace(" ", "").strip().replace("\n", "").strip()
                            processed_captions.add(next_tag)
                            break

                    # 整体说明（居中，加粗）
                    main_caption_paragraph = doc.add_paragraph()
                    main_caption_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                    main_caption_paragraph.paragraph_format.space_before = Pt(12)
                    run = main_caption_paragraph.add_run(caption_text)
                    run.font.name = 'SimSun'
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    run.font.size = Pt(10.5)
                    run.font.bold = True

                    # 恢复纵向页面设置
                    restore_section = doc.add_section()
                    restore_section.orientation = original_orientation
                    restore_section.page_width = original_page_width
                    restore_section.page_height = original_page_height
                    restore_section.left_margin = original_left_margin
                    restore_section.right_margin = original_right_margin
                    restore_section.top_margin = original_top_margin
                    restore_section.bottom_margin = original_bottom_margin

                    continue

                # 普通多图片处理（垂直排列）
                else:
                    # 检查是否是第一张图片组
                    is_first_image_group = True
                    for p in doc.paragraphs:
                        for r in p.runs:
                            if r._element.xpath('.//a:blip'):
                                is_first_image_group = False
                                break
                        if not is_first_image_group:
                            break

                    # 垂直排列图片
                    for j, img_tag in enumerate(img_tags):
                        src_url = img_tag.get("src")
                        img_path = ""
                        for key, value in img_dict.items():
                            if key in src_url:
                                if key == "img":
                                    img_path = src_url
                                else:
                                    img_path = os.path.join(value, src_url.split("/")[-1])

                        if not img_path:
                            print(f"找不到图片: {src_url}")
                            continue

                        # 创建独立段落插入图片
                        paragraph = doc.add_paragraph()

                        # 第一张图片特殊处理（右对齐）
                        if is_first_image_group and j == 0:
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
                        else:
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

                        # 清除缩进
                        paragraph_format = paragraph.paragraph_format
                        paragraph_format.left_indent = Pt(0)
                        paragraph_format.right_indent = Pt(0)
                        paragraph_format.first_line_indent = Pt(0)
                        paragraph_format.space_before = Pt(12) if j > 0 else Pt(0)
                        paragraph_format.space_after = Pt(6)
                        paragraph_format.keep_together = True
                        paragraph_format.keep_with_next = True

                        # 计算图片尺寸
                        section = doc.sections[0]
                        page_width = section.page_width - section.left_margin - section.right_margin
                        max_width = min(page_width, Inches(6.5))
                        page_height = section.page_height - section.top_margin - section.bottom_margin
                        max_height = min(page_height * 0.4, Inches(4))

                        # 插入图片
                        insert_image_to_paragraph(paragraph, img_path, max_width, is_first_image_group and j == 0)
                        img_tag['processed'] = 'true'
                        img_counter += 1

                    # 处理图片说明（如果有）
                    next_tag = tag.find_next_sibling()
                    while next_tag is not None:
                        if not next_tag.get_text().strip():
                            next_tag = next_tag.find_next_sibling()
                        else:
                            if next_tag.get_text().strip().startswith('图'):
                                caption_text = next_tag.get_text().replace(" ", "").strip().replace("\n", "").strip()
                                # 如果是多图共用一个说明
                                if f"图{img_counter - len(img_tags) + 1}-{img_counter}" not in caption_text:
                                    caption_text = f"图{img_counter - len(img_tags) + 1}-{img_counter} {caption_text.lstrip('图').lstrip()}"

                                caption_paragraph = doc.add_paragraph()
                                caption_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                                run = caption_paragraph.add_run(caption_text)
                                run.font.name = 'SimSun'
                                run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                                run.font.size = Pt(9)
                                processed_captions.add(next_tag)
                            break

                    # 添加间距
                    para = doc.add_paragraph()
                    para.paragraph_format.space_before = Pt(3)
                    para.paragraph_format.space_after = Pt(3)

                    continue

            # 单张图片处理（原有逻辑）
            img_tag = img_tags[0]
            # 检查是否是特殊图片（施工区域标牌及设施布设图）
            is_special_image = False
            special_image_caption = "施工区域标牌及设施布设图"

            # 先检查图片标签本身的文本或相邻标签是否包含特殊图名
            tag_text = tag.get_text().replace(" ", "").strip().replace("\n", "").strip()
            if special_image_caption in tag_text:
                is_special_image = True
            else:
                # 检查下一个兄弟标签是否是该图片的说明文字
                next_tag = tag.find_next_sibling()
                while next_tag is not None:
                    if not next_tag.get_text().strip():
                        next_tag = next_tag.find_next_sibling()
                    else:
                        next_caption = next_tag.get_text().replace(" ", "").strip().replace("\n", "").strip()
                        if special_image_caption in next_caption:
                            is_special_image = True
                        break

            # 处理特殊图片（单独占页+横向）
            if is_special_image:
                # 保存当前章节设置（用于后续恢复）
                current_section = doc.sections[-1]
                original_orientation = current_section.orientation
                original_page_width = current_section.page_width
                original_page_height = current_section.page_height
                original_left_margin = current_section.left_margin
                original_right_margin = current_section.right_margin
                original_top_margin = current_section.top_margin
                original_bottom_margin = current_section.bottom_margin

                # 添加新的横向章节（单独页面）
                new_section = doc.add_section()
                new_section.orientation = WD_ORIENT.LANDSCAPE  # 设置横向

                # 调整横向页面的边距和尺寸（保持合适的显示空间）
                new_section.page_width = Cm(29.7)  # A4横向宽度
                new_section.page_height = Cm(21)  # A4横向高度
                new_section.left_margin = Cm(1.5)
                new_section.right_margin = Cm(1.5)
                new_section.top_margin = Cm(1.5)
                new_section.bottom_margin = Cm(1.5)

                # 创建图片段落（居中显示，占满可用空间）
                paragraph = doc.add_paragraph()
                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

                # 清除所有缩进
                paragraph_format = paragraph.paragraph_format
                paragraph_format.left_indent = Pt(0)
                paragraph_format.right_indent = Pt(0)
                paragraph_format.first_line_indent = Pt(0)
                paragraph_format.space_before = Pt(0)
                paragraph_format.space_after = Pt(0)
                paragraph_format.keep_together = True

                # 计算图片最大尺寸（适应横向页面）
                page_width = new_section.page_width - new_section.left_margin - new_section.right_margin
                page_height = new_section.page_height - new_section.top_margin - new_section.bottom_margin
                max_width = min(page_width * 0.9, Cm(25))  # 占页面宽度90%，最大25cm
                max_height = min(page_height * 0.8, Cm(16))  # 占页面高度90%，最大17cm

                # 查找图片路径
                img_path = ""
                src_url = img_tag.get("src")
                for key, value in img_dict.items():
                    if key in src_url:
                        if key == "img":
                            img_path = src_url
                        else:
                            img_path = os.path.join(value, src_url.split("/")[-1])
                print("特殊图片地址：", img_path)

                if not img_path:
                    print(f"找不到特殊图片: {img_path} 检查图片地址！")
                    # 恢复页面设置
                    next_section = doc.add_section()
                    next_section.orientation = original_orientation
                    next_section.page_width = original_page_width
                    next_section.page_height = original_page_height
                    next_section.left_margin = original_left_margin
                    next_section.right_margin = original_right_margin
                    next_section.top_margin = original_top_margin
                    next_section.bottom_margin = original_bottom_margin
                    continue

                print(f"正在处理特殊图片（单独页面+横向）: {img_path}")

                try:
                    # 插入特殊图片
                    run = paragraph.add_run()
                    run.add_picture(img_path, width=max_width, height=max_height)
                    img_tag['processed'] = 'true'

                    # 处理图片说明文字
                    caption_text = special_image_caption
                    # 查找并获取完整的说明文字
                    next_tag = tag.find_next_sibling()
                    while next_tag is not None:
                        if not next_tag.get_text().strip():
                            next_tag = next_tag.find_next_sibling()
                        else:
                            caption_text = next_tag.get_text().replace(" ", "").strip().replace("\n", "").strip()
                            processed_captions.add(next_tag)  # 标记为已处理
                            break

                    # 添加图片说明（居中，宋体，9号字）
                    caption_paragraph = doc.add_paragraph()
                    caption_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                    run = caption_paragraph.add_run(caption_text)
                    run.font.name = 'SimSun'
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    run.font.size = Pt(9)

                except Exception as e:
                    print(f"特殊图片处理失败: {e}")
                    paragraph.add_run(f"[特殊图片加载失败：{special_image_caption}]")

                # 恢复纵向页面设置（为后续内容）
                restore_section = doc.add_section()
                restore_section.orientation = original_orientation
                restore_section.page_width = original_page_width
                restore_section.page_height = original_page_height
                restore_section.left_margin = original_left_margin
                restore_section.right_margin = original_right_margin
                restore_section.top_margin = original_top_margin
                restore_section.bottom_margin = original_bottom_margin

                img_counter += 1
                continue  # 跳过常规图片处理逻辑

            # 常规图片处理逻辑（保持原有代码不变）
            paragraph = doc.add_paragraph()
            # 检查是否是第一张图片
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
                # 强制清除所有缩进
                paragraph.paragraph_format.left_indent = Pt(0)
                paragraph.paragraph_format.right_indent = Pt(0)
                paragraph.paragraph_format.first_line_indent = Pt(0)
            paragraph_format = paragraph.paragraph_format
            paragraph_format.keep_together = True
            paragraph_format.keep_with_next = True
            paragraph_format.page_break_before = False
            paragraph_format.widow_control = True
            # 再次明确清除缩进（关键修改）
            paragraph_format.left_indent = Pt(0)
            paragraph_format.right_indent = Pt(0)
            paragraph_format.first_line_indent = Pt(0)
            paragraph_format.space_before = Pt(0)
            paragraph_format.space_after = Pt(0)

            # 查找图片路径
            img_path = ""
            src_url = img_tag.get("src")
            for key, value in img_dict.items():
                if key in src_url:
                    if key == "img":
                        img_path = src_url
                    else:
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

                insert_image_to_paragraph(paragraph, img_path, max_width, is_first_image)
                img_tag['processed'] = 'true'
            except Exception as e:
                print(f"图片处理失败: {e}")
                try:
                    if os.path.exists(img_path):
                        img_paragraph = doc.add_paragraph()
                        img_paragraph.paragraph_format.left_indent = Pt(0)
                        img_paragraph.paragraph_format.right_indent = Pt(0)
                        img_paragraph.paragraph_format.first_line_indent = Pt(0)
                        img_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                        img_paragraph.paragraph_format.space_before = Pt(6)
                        img_paragraph.paragraph_format.space_after = Pt(6)
                        run = img_paragraph.add_run()
                        run.add_picture(img_path, width=Inches(5.5))
                        img_tag['processed'] = 'true'
                        print("使用保底方案插入图片成功")
                    else:
                        print(f"图片文件不存在: {img_path}")
                except Exception as e:
                    print(f"保底方案也失败: {e}")
                try:
                    if 'img_path' in locals() and os.path.exists(img_path):
                        run = paragraph.add_run()
                        run.add_picture(img_path, width=Inches(5.5))
                        img_tag['processed'] = 'true'
                    else:
                        paragraph.add_run("[图片加载失败]")
                except Exception as e:
                    print(f"无法插入图片: {e}")
            img_counter += 1

            # 查找下一个标签
            next_tag = tag.find_next_sibling()
            # 循环跳过空行标签
            while next_tag is not None:
                # 检查是否为空行（仅包含空白字符）
                if not next_tag.get_text().strip():  # 如果是空行
                    next_tag = next_tag.find_next_sibling()  # 继续查找下一个标签
                else:
                    break  # 找到非空标签，退出循环
            if (
                    next_tag is not None and
                    next_tag.name in ['p', 'div'] and
                    next_tag.get_text().strip().startswith('图') and
                    img_counter > 1
            ):
                caption_text = next_tag.get_text().replace(" ", "").strip().replace("\n", "").strip()
                caption_paragraph = doc.add_paragraph()
                caption_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                run = caption_paragraph.add_run(caption_text)
                run.font.name = 'SimSun'
                run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                run.font.size = Pt(9)
                processed_captions.add(next_tag)
        # 处理表格
        elif tag.name == 'table' or (tag.name == 'div' and tag.find('table')):
            # 增加表格计数器
            table_counter += 1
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

            # 检查是否是风险识别表
            is_risk_table = False
            risk_caption_para = None  # 存储风险识别表的标题段落（Word对象）
            risk_caption_text = ""

            # 新增：检查是否是施工计划表
            is_construction_table = False
            construction_caption_paragraph = None
            construction_caption_text = ""

            # 新增：检查是否是放线牵张力表
            is_tension_table = False
            tension_caption_paragraph = None
            tension_caption_text = ""

            # 新增：检查是否是计算相关表格（包含特定列）
            is_calculation_table = False
            calculation_special_cols = {
                "计算项目": -1,
                "参数名称": -1,
                "计算步骤": -1
            }

            # 查找表格前面的标题
            prev_tag = tag.find_previous_sibling()
            target_para = None  # 存储要设置格式的表格上方段落
            if prev_tag and prev_tag.name in ['p', 'div']:
                prev_text = prev_tag.get_text().strip()
                # 检查是否是风险识别表
                if "风险识别" in prev_text and prev_text.startswith('表'):
                    is_risk_table = True
                    risk_caption_text = prev_text
                    target_para = prev_tag
                    processed_tables.add(prev_tag)
                    # 查找该标题在Word文档中的对应段落（模糊匹配，避免索引问题）
                    for para in doc.paragraphs:
                        if para.text.strip() == prev_text:
                            risk_caption_para = para
                            break
                # 新增：检查是否是施工计划表
                if ("施工计划" in prev_text or "进度计划" in prev_text) and prev_text.startswith('表'):
                    is_construction_table = True
                    construction_caption_text = prev_text
                    construction_caption_paragraph = prev_tag
                    processed_tables.add(prev_tag)

                # 新增：检查是否是放线牵张力表
                if ("放线牵张力" in prev_text or "张力放线" in prev_text) and prev_text.startswith('表'):
                    is_tension_table = True
                    tension_caption_text = prev_text
                    tension_caption_paragraph = prev_tag
                    processed_tables.add(prev_tag)
                # 如果不是特定表格，但上方段落是表格标题格式（以"表"开头），也设置格式
                if not target_para and prev_text.startswith('表'):
                    target_para = prev_tag
            # 如果前面没找到，向上查找非空段落（跳过空行）
            if not target_para:
                temp_prev_tag = tag.find_previous_sibling()
                while temp_prev_tag is not None:
                    if temp_prev_tag.name in ['p', 'div']:
                        temp_text = temp_prev_tag.get_text().strip()
                        if temp_text:  # 找到非空段落
                            if temp_text.startswith('表'):
                                target_para = temp_prev_tag
                                # 如果是风险识别表，记录标题段落
                                if "风险识别" in temp_text:
                                    is_risk_table = True
                                    risk_caption_text = temp_text
                                    # 查找Word中的对应段落（模糊匹配）
                                    for para in doc.paragraphs:
                                        if para.text.strip() == temp_text:
                                            risk_caption_para = para
                                            break
                                break
                    temp_prev_tag = temp_prev_tag.find_previous_sibling()

            # 设置表格上方目标段落的文字格式为宋体五号（非风险识别表标题先处理）
            if target_para and not (is_risk_table and risk_caption_para):
                para_text = target_para.get_text().strip().replace("\n", "")

                # 查找该文本在文档中的位置
                found_para = None
                for para in doc.paragraphs:
                    if para.text.strip() == para_text:
                        found_para = para
                        break

                if found_para:
                    # 对已有段落设置格式
                    for run in found_para.runs:
                        run.font.name = 'SimSun'
                        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                        run.font.size = Pt(9)  # 五号字
                    found_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                else:
                    # 非风险识别表，正常插入标题
                    caption_para = doc.add_paragraph(para_text)
                    for run in caption_para.runs:
                        run.font.name = 'SimSun'
                        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                        run.font.size = Pt(9)  # 五号字
                    caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

                    # 移动到表格前面
                    if doc.tables:
                        table_element = doc.tables[-1]._element if doc.tables else None
                        if table_element:
                            parent = table_element.getparent()
                            caption_element = caption_para._element
                            parent.insert(parent.index(table_element), caption_element)

                print(f"已设置表格上方段落格式：宋体五号 - 内容：{para_text}")
                # 如果前面没有找到，检查后面的标题
            if not is_risk_table or not is_construction_table or not is_tension_table:
                next_tag = tag.find_next_sibling()
                if next_tag and next_tag.name in ['p', 'div']:
                    next_text = next_tag.get_text().strip()
                    if not is_risk_table and "风险识别" in next_text and next_text.startswith('表'):
                        is_risk_table = True
                        risk_caption_text = next_text

                    # 新增：检查是否是施工计划表
                    if not is_construction_table and (
                            "施工计划" in next_text or "进度计划" in next_text) and next_text.startswith('表'):
                        is_construction_table = True
                        construction_caption_text = next_text

                    # 新增：检查是否是放线牵张力表
                    if not is_tension_table and (
                            "放线牵张力" in next_text or "张力放线" in next_text) and next_text.startswith('表'):
                        is_tension_table = True
                        tension_caption_text = next_text

            # 判断是否为“勘察记录”下的表格（使用新增的标志）
            is_kcjl_table = is_following_kcjl

            # 新增：如果是勘察记录表，清除一级标题到表格之间的空行
            if is_kcjl_table and kcjl_title_pos is not None:
                current_pos = len(doc.paragraphs)
                # 遍历从标题位置到当前位置的段落，删除空段落
                paragraphs_to_remove = []
                for i in range(kcjl_title_pos, current_pos):
                    para = doc.paragraphs[i]
                    if not para.text.strip():  # 如果是空段落
                        paragraphs_to_remove.append(para)

                # 从后往前删除，避免索引问题
                for para in reversed(paragraphs_to_remove):
                    p = para._element
                    p.getparent().remove(p)

                print(f"已清除勘察记录标题到表格间的{len(paragraphs_to_remove)}个空行")

            # 处理风险识别表的页面设置
            original_section = None
            risk_section = None  # 存储横向节
            if is_risk_table:
                print("检测到风险识别表，设置为单独横向页面")

                # 保存原始页面设置
                original_section = doc.sections[-1]
                original_orientation = original_section.orientation
                original_page_width = original_section.page_width
                original_page_height = original_section.page_height

                # 添加分节符，开始新的一节
                risk_section = doc.add_section(WD_SECTION_START.NEW_PAGE)

                # 设置页面为横向
                risk_section.orientation = WD_ORIENT.LANDSCAPE

                # 交换页面宽度和高度以适应横向
                risk_section.page_width, risk_section.page_height = original_section.page_height, original_section.page_width

                # 调整边距
                risk_section.left_margin = Cm(2.8)
                risk_section.right_margin = Cm(2.6)
                risk_section.top_margin = Cm(2)
                risk_section.bottom_margin = Cm(3)

                # 如果有标题段落，重新添加到新节
                # if risk_caption_paragraph:
                #     # 创建标题段落
                #     caption_para = doc.add_paragraph()
                #     caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                #     # run = caption_para.add_run(risk_caption_text)
                #     run.font.name = 'SimSun'
                #     run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                #     run.font.size = Pt(9)
                if risk_caption_para:
                    # 2.1 从原位置删除标题段落（避免重复）
                    para_element = risk_caption_para._element
                    parent = para_element.getparent()
                    if parent is not None:  # 修复FutureWarning：使用is not None判断
                        parent.remove(para_element)
                        print(f"已从原位置移除风险识别表标题：{risk_caption_text}")

                    # 2.2 在横向页面创建新的标题段落（保留格式）
                    # 先添加到文档末尾，后续通过表格位置调整
                    new_caption_para = doc.add_paragraph()
                    new_caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    # 复制原标题的文本和格式
                    for run in risk_caption_para.runs:
                        new_run = new_caption_para.add_run(run.text)
                        new_run.font.name = run.font.name if run.font.name else 'SimSun'
                        new_run.font.size = run.font.size if run.font.size else Pt(9)
                        new_run.font.bold = run.font.bold
                        # 确保中文字体为宋体
                        new_run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

                    print(f"已创建风险识别表标题副本：{risk_caption_text}")
                else:
                    # 未找到标题，创建默认标题
                    default_caption_text = f"表{table_counter} 风险识别表"
                    new_caption_para = doc.add_paragraph(default_caption_text)
                    new_caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in new_caption_para.runs:
                        run.font.name = 'SimSun'
                        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                        run.font.size = Pt(9)
                    risk_caption_text = default_caption_text
                    print(f"未找到风险识别表标题，已创建默认标题：{default_caption_text}")

                # 步骤3：确保标题在表格上方（通过文档结构调整，不依赖Section XML）
                # 先记录当前文档状态，后续创建表格后调整位置
                caption_element = new_caption_para._element
            # 创建Word表格
            table = doc.add_table(rows=num_rows, cols=num_cols)
            table.style = 'Table Grid'
            table.autofit = True  # 启用自动适应
            table.allow_autofit = True  # 允许自动适应
            # 关键调整：如果是风险识别表，将标题移动到表格上方
            if is_risk_table and 'caption_element' in locals():
                # 获取表格的XML元素
                table_element = table._element
                # 获取表格的父元素（文档body或节body）
                parent = table_element.getparent()
                if parent is not None:
                    # 将标题元素插入到表格元素前面
                    parent.insert(parent.index(table_element), caption_element)
                    print(f"已将风险识别表标题移动到表格上方：{risk_caption_text}")
            # 对于现场勘察记录表格，不设置表头样式，保留原始样式
            if not is_kcjl_table:
                # 设置表头样式 - 只设置第一行（非勘察记录表）
                for cell in table.rows[0].cells:
                    tcPr = cell._element.tcPr
                    # 先移除所有已有的背景色
                    for shd in tcPr.xpath('.//w:shd'):
                        tcPr.remove(shd)
                    # 设置背景色
                    shd = OxmlElement('w:shd')
                    shd.set(qn('w:fill'), 'CCFFFF')  # RGB: 204,255,255
                    tcPr.append(shd)

            # 获取页面可用宽度（转换为Twips）
            section = doc.sections[-1]
            PAGE_WIDTH = int(section.page_width - section.left_margin - section.right_margin - Cm(1.5))
            MAX_COLUMN_WIDTH = int(PAGE_WIDTH * 0.3)
            MIN_COLUMN_WIDTH = int(Pt(36))
            AVG_CHAR_WIDTH = int(Pt(6))

            # 初始化列宽度和内容分析数据
            col_widths = [MIN_COLUMN_WIDTH] * num_cols
            col_content_types = ['text'] * num_cols
            col_max_lines = [1] * num_cols

            # 第一遍：分析表格内容和结构
            occupied = [[False] * num_cols for _ in range(num_rows)]
            cell_data = []

            # 风险识别表的预控措施列索引
            risk_prevention_col_index = -1

            # 新增：施工计划表的备注列索引
            construction_remark_col_index = -1

            # 新增：放线牵张力表的最后两列索引
            tension_last_two_cols = []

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
                        'images': cell_images,  # 存储单元格内的图片信息
                        'original_cell': cell,  # 保存原始单元格对象以便后续处理
                        'is_empty': len(cell_text.strip()) == 0,
                        # 新增：保存原始HTML样式
                        'style': cell.get('style', ''),
                        'class': cell.get('class', '')
                    })

                    # 对于风险识别表，查找"预控措施"列
                    if is_risk_table and row_idx == 0 and "预控措施" in cell_text:
                        risk_prevention_col_index = col_idx
                        # print(f"风险识别表中找到'预控措施'列，索引为: {risk_prevention_col_index}")

                    # 新增：对于施工计划表，查找"备注"列
                    if is_construction_table and row_idx == 0 and "备注" in cell_text:
                        construction_remark_col_index = col_idx
                        print(f"施工计划表中找到'备注'列，索引为: {construction_remark_col_index}")

                    # 新增：查找计算相关表格的特殊列
                    if row_idx == 0:  # 只在表头行查找
                        for col_name in calculation_special_cols.keys():
                            if col_name in cell_text:
                                calculation_special_cols[col_name] = col_idx
                                is_calculation_table = True  # 标记为计算相关表格

                    col_idx += colspan

            # 统计每列最大内容长度（含表头和内容）
            col_max_lens = [0] * num_cols
            for data in cell_data:
                for c in range(data['col'], data['col'] + data['colspan']):
                    col_max_lens[c] = max(col_max_lens[c], len(data['text']))

            # 特殊处理风险识别表的列宽
            if is_risk_table and risk_prevention_col_index != -1:

                # 预控措施列占页面宽度的40%
                prevention_width = int(PAGE_WIDTH * 0.4)
                # 剩余宽度由其他列分配
                remaining_width = PAGE_WIDTH - prevention_width

                # 计算其他列的总长度，用于按比例分配
                other_cols_total_length = sum(
                    col_max_lens[c] for c in range(num_cols) if c != risk_prevention_col_index)

                # 为每列设置宽度
                for c in range(num_cols):
                    if c == risk_prevention_col_index:
                        # 预控措施列设置为固定宽度
                        col_widths[c] = prevention_width
                        # print(f"设置预控措施列({c})宽度为: {prevention_width}")
                    else:
                        # 其他列按比例分配剩余宽度
                        if other_cols_total_length > 0:
                            col_widths[c] = int(remaining_width * (col_max_lens[c] / other_cols_total_length))
                        else:
                            col_widths[c] = int(remaining_width / (num_cols - 1))

                        # 确保不小于最小宽度
                        col_widths[c] = max(col_widths[c], MIN_COLUMN_WIDTH)
                        # print(f"设置列({c})宽度为: {col_widths[c]}")

                # 强制应用列宽（防止后续被覆盖）
                for i, col in enumerate(table.columns):
                    col.width = col_widths[i]
                    # print(f"强制应用列({i})宽度: {col_widths[i]}")

                # 额外添加表格布局锁定 - 增强版
                tblPr = table._element.tblPr

                # 1. 移除可能存在的旧布局设置
                for layout in tblPr.xpath('.//w:tblLayout'):
                    tblPr.remove(layout)

                # 2. 添加固定布局设置
                tblLayout = OxmlElement('w:tblLayout')
                tblLayout.set(qn('w:type'), 'fixed')  # 固定布局，防止自动调整
                tblPr.append(tblLayout)

                # 3. 锁定表格宽度
                for tblW in tblPr.xpath('.//w:tblW'):
                    tblPr.remove(tblW)
                tblW = OxmlElement('w:tblW')
                tblW.set(qn('w:w'), str(PAGE_WIDTH))
                tblW.set(qn('w:type'), 'dxa')
                tblPr.append(tblW)

                # 4. 记录表格信息，用于后续重新应用设置
                risk_tables_info.append({
                    'table_index': len(doc.tables) - 1,  # 当前表格索引
                    'prevention_col_index': risk_prevention_col_index,
                    'prevention_width': prevention_width,
                    'col_widths': col_widths.copy()
                })

            # 新增：特殊处理施工计划表的备注列宽
            elif is_construction_table and construction_remark_col_index != -1:
                # 备注列占页面宽度的30%
                remark_width = int(PAGE_WIDTH * 0.3)
                # 剩余宽度由其他列分配
                remaining_width = PAGE_WIDTH - remark_width
                # 计算其他列的总长度，用于按比例分配
                other_cols_total_length = sum(
                    col_max_lens[c] for c in range(num_cols) if c != construction_remark_col_index)

                # 为每列设置宽度
                for c in range(num_cols):
                    if c == construction_remark_col_index:
                        # 备注列设置为固定宽度
                        col_widths[c] = remark_width
                    else:
                        # 其他列按比例分配剩余宽度
                        if other_cols_total_length > 0:
                            col_widths[c] = int(remaining_width * (col_max_lens[c] / other_cols_total_length))
                        else:
                            col_widths[c] = int(remaining_width / (num_cols - 1))
                        # 确保不小于最小宽度
                        col_widths[c] = max(col_widths[c], MIN_COLUMN_WIDTH)

                # 强制应用列宽（防止后续被覆盖）
                for i, col in enumerate(table.columns):
                    col.width = col_widths[i]
                # 添加表格布局锁定
                tblPr = table._element.tblPr
                # 移除可能存在的旧布局设置
                for layout in tblPr.xpath('.//w:tblLayout'):
                    tblPr.remove(layout)

                # 添加固定布局设置
                tblLayout = OxmlElement('w:tblLayout')
                tblLayout.set(qn('w:type'), 'fixed')  # 固定布局，防止自动调整
                tblPr.append(tblLayout)

                # 锁定表格宽度
                for tblW in tblPr.xpath('.//w:tblW'):
                    tblPr.remove(tblW)
                tblW = OxmlElement('w:tblW')
                tblW.set(qn('w:w'), str(PAGE_WIDTH))
                tblW.set(qn('w:type'), 'dxa')
                tblPr.append(tblW)

                # 记录表格信息，用于后续重新应用设置
                construction_tables_info.append({
                    'table_index': len(doc.tables) - 1,  # 当前表格索引
                    'remark_col_index': construction_remark_col_index,
                    'remark_width': remark_width,
                    'col_widths': col_widths.copy()
                })

            # 新增：特殊处理放线牵张力表，固定最后两列宽度
            elif is_tension_table and num_cols >= 2:
                # 最后两列各占页面宽度的15%
                last_col_width = int(PAGE_WIDTH * 0.15)
                tension_last_two_cols = [num_cols - 2, num_cols - 1]  # 最后两列的索引

                # 剩余宽度由其他列分配
                remaining_width = PAGE_WIDTH - 2 * last_col_width
                # 计算其他列的总长度，用于按比例分配
                other_cols_total_length = sum(col_max_lens[c] for c in range(num_cols - 2))

                # 为每列设置宽度
                for c in range(num_cols):
                    if c in tension_last_two_cols:
                        # 最后两列设置为固定宽度
                        col_widths[c] = last_col_width
                    else:
                        # 其他列按比例分配剩余宽度
                        if other_cols_total_length > 0:
                            col_widths[c] = int(remaining_width * (col_max_lens[c] / other_cols_total_length))
                        else:
                            col_widths[c] = int(remaining_width / (num_cols - 2))
                        # 确保不小于最小宽度
                        col_widths[c] = max(col_widths[c], MIN_COLUMN_WIDTH)

                # 强制应用列宽（防止后续被覆盖）
                for i, col in enumerate(table.columns):
                    col.width = col_widths[i]
                # 添加表格布局锁定
                tblPr = table._element.tblPr
                # 移除可能存在的旧布局设置
                for layout in tblPr.xpath('.//w:tblLayout'):
                    tblPr.remove(layout)

                # 添加固定布局设置
                tblLayout = OxmlElement('w:tblLayout')
                tblLayout.set(qn('w:type'), 'fixed')  # 固定布局，防止自动调整
                tblPr.append(tblLayout)

                # 锁定表格宽度
                for tblW in tblPr.xpath('.//w:tblW'):
                    tblPr.remove(tblW)
                tblW = OxmlElement('w:tblW')
                tblW.set(qn('w:w'), str(PAGE_WIDTH))
                tblW.set(qn('w:type'), 'dxa')
                tblPr.append(tblW)

                # 记录表格信息，用于后续重新应用设置
                tension_tables_info.append({
                    'table_index': len(doc.tables) - 1,  # 当前表格索引
                    'last_two_cols': tension_last_two_cols,
                    'last_col_width': last_col_width,
                    'col_widths': col_widths.copy()
                })
                # print(f"已设置放线牵张力表最后两列宽度为固定值: {last_col_width}")

            # 新增：特殊处理计算相关表格，固定特定列宽度
            elif is_calculation_table:
                # 设置特定列的宽度（占页面宽度的比例）
                special_col_widths = {
                    "计算项目": 0.25,  # 占25%宽度
                    "参数名称": 0.25,  # 占25%宽度
                    "计算步骤": 0.4  # 占40%宽度（内容较多）
                }

                # 计算特殊列总宽度
                total_special_width = 0
                for col_name, idx in calculation_special_cols.items():
                    if idx != -1:
                        total_special_width += special_col_widths[col_name]

                # 计算普通列数量和剩余宽度比例
                normal_col_count = num_cols - sum(1 for idx in calculation_special_cols.values() if idx != -1)
                remaining_width_ratio = 1.0 - total_special_width
                normal_col_ratio = remaining_width_ratio / normal_col_count if normal_col_count > 0 else 0

                # 为每列设置宽度
                for c in range(num_cols):
                    # 检查是否是特殊列
                    special_col_name = None
                    for name, idx in calculation_special_cols.items():
                        if idx == c:
                            special_col_name = name
                            break

                    if special_col_name:
                        # 设置特殊列宽度
                        col_widths[c] = int(PAGE_WIDTH * special_col_widths[special_col_name])
                        # print(f"设置计算表格'{special_col_name}'列({c})宽度为: {col_widths[c]}")
                    else:
                        # 设置普通列宽度
                        col_widths[c] = int(PAGE_WIDTH * normal_col_ratio)
                        # 确保不小于最小宽度
                        col_widths[c] = max(col_widths[c], MIN_COLUMN_WIDTH)

                # 强制应用列宽（防止后续被覆盖）
                for i, col in enumerate(table.columns):
                    col.width = col_widths[i]

                # 添加表格布局锁定
                tblPr = table._element.tblPr
                # 移除可能存在的旧布局设置
                for layout in tblPr.xpath('.//w:tblLayout'):
                    tblPr.remove(layout)

                # 添加固定布局设置
                tblLayout = OxmlElement('w:tblLayout')
                tblLayout.set(qn('w:type'), 'fixed')  # 固定布局，防止自动调整
                tblPr.append(tblLayout)

                # 锁定表格宽度
                for tblW in tblPr.xpath('.//w:tblW'):
                    tblPr.remove(tblW)
                tblW = OxmlElement('w:tblW')
                tblW.set(qn('w:w'), str(PAGE_WIDTH))
                tblW.set(qn('w:type'), 'dxa')
                tblPr.append(tblW)

                # 记录表格信息，用于后续重新应用设置
                calculation_tables_info.append({
                    'table_index': len(doc.tables) - 1,  # 当前表格索引
                    'special_cols': calculation_special_cols,
                    'col_widths': col_widths.copy()
                })
                # print(f"已设置计算相关表格特殊列宽度")

            else:
                # 普通表格按最大内容长度分配列宽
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

                # 现场勘察记录表格保留原格式
                if is_kcjl_table:
                    # 清除单元格现有内容
                    cell.text = ''
                    # 获取原始HTML单元格中的所有子元素
                    original_cell = data['original_cell']
                    cell_elements = original_cell.contents
                    # 处理单元格内的所有元素（文本和标签）
                    current_paragraph = cell.add_paragraph()
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    for element in cell_elements:
                        # 处理文本节点
                        if isinstance(element, NavigableString):
                            text = str(element).strip()
                            if text:
                                run = current_paragraph.add_run(text)
                                # 应用默认样式
                                if data['is_header']:
                                    run.font.bold = True
                                    run.font.size = Pt(12)
                                else:
                                    run.font.bold = False
                                    run.font.size = Pt(10.5)
                                run.font.name = 'SimSun'
                                run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                        # 处理HTML标签元素
                        elif hasattr(element, 'name'):
                            tag_name = element.name
                            # 处理换行
                            if tag_name in ['br', 'p']:
                                current_paragraph = cell.add_paragraph()
                            # 处理加粗
                            elif tag_name == 'strong' or tag_name == 'b':
                                text = element.get_text().strip()
                                if text:
                                    run = current_paragraph.add_run(text)
                                    run.font.bold = True
                                    # 继承父元素样式
                                    if data['is_header']:
                                        run.font.size = Pt(12)
                                    else:
                                        run.font.size = Pt(10.5)
                                    run.font.name = 'SimSun'
                                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            # 处理带有样式的span标签
                            elif tag_name == 'span':
                                text = element.get_text().strip()
                                # 初始化styles字典，无论text是否为空
                                style_attr = element.get('style', '')
                                styles = {}
                                for style in style_attr.split(';'):
                                    if ':' in style:
                                        key, value = style.split(':', 1)
                                        styles[key.strip()] = value.strip()

                                if text:
                                    run = current_paragraph.add_run(text)
                                    # 解析style属性已在上方完成

                                    # 应用字体大小
                                    if 'font-size' in styles:
                                        size_str = styles['font-size']
                                        if 'px' in size_str:
                                            size_px = float(size_str.replace('px', ''))
                                            # 转换px到pt (1px ≈ 0.75pt)
                                            run.font.size = Pt(size_px * 0.75)
                                        elif 'pt' in size_str:
                                            run.font.size = Pt(float(size_str.replace('pt', '')))
                                else:
                                    # 即使文本为空，也使用已初始化的styles字典
                                    # 继承父元素样式
                                    if data['is_header']:
                                        run.font.size = Pt(12)
                                    else:
                                        run.font.size = Pt(10.5)
                                    # 应用字体样式（斜体）
                                    if 'font-style' in styles:
                                        run.font.italic = styles['font-style'] == 'italic'
                                    else:
                                        run.font.italic = False
                                    # 设置字体
                                    run.font.name = 'SimSun'
                                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            # 处理其他标签，仅提取文本
                            else:
                                text = element.get_text().strip()
                                if text:
                                    run = current_paragraph.add_run(text)
                                    # 继承父元素样式
                                    if data['is_header']:
                                        run.font.bold = True
                                        run.font.size = Pt(12)
                                    else:
                                        run.font.bold = False
                                        run.font.size = Pt(10.5)
                                    run.font.name = 'SimSun'
                                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                else:
                    # 处理普通表格文本内容
                    text = data['text']
                    max_lines = col_max_lines[data['col']]
                    lines = text.split('\n')
                    # 清除单元格现有内容
                    cell.text = ''

                    # 新增：处理sub标签（仅在附件二之后应用）
                    if after_attachment_two:
                        # 获取原始单元格内容
                        original_cell = data['original_cell']
                        # 添加段落
                        current_paragraph = cell.add_paragraph()

                        # 遍历单元格内所有子节点
                        for child in original_cell.contents:
                            if isinstance(child, NavigableString):
                                # 处理文本节点
                                text_content = str(child).strip()
                                if text_content:
                                    run = current_paragraph.add_run(text_content)
                                    if data['is_header']:
                                        run.font.bold = True
                                        run.font.size = Pt(12)
                                    else:
                                        run.font.bold = False
                                        run.font.size = Pt(10.5)
                                    run.font.name = 'SimSun'
                                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            elif child.name == 'sub':
                                # 处理sub标签（下标）
                                sub_text = child.get_text().strip()
                                if sub_text:
                                    run = current_paragraph.add_run(sub_text)
                                    if data['is_header']:
                                        run.font.bold = True
                                        run.font.size = Pt(12)
                                    else:
                                        run.font.bold = False
                                        run.font.size = Pt(10.5)
                                    run.font.name = 'SimSun'
                                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                                    # 设置为下标
                                    rPr = run._element.get_or_add_rPr()
                                    vertAlign = OxmlElement("w:vertAlign")
                                    vertAlign.set(qn("w:val"), "subscript")  # 下标
                                    rPr.append(vertAlign)
                            elif child.name in ['br', 'p']:
                                # 处理换行
                                current_paragraph = cell.add_paragraph()
                            else:
                                # 处理其他标签，提取文本
                                other_text = child.get_text().strip()
                                if other_text:
                                    run = current_paragraph.add_run(other_text)
                                    if data['is_header']:
                                        run.font.bold = True
                                        run.font.size = Pt(12)
                                    else:
                                        run.font.bold = False
                                        run.font.size = Pt(10.5)
                                    run.font.name = 'SimSun'
                                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    else:
                        # 不处理sub标签的情况，直接设置文本
                        cell.text = '\n'.join(lines)

                # 合并单元格
                if data['rowspan'] > 1 or data['colspan'] > 1:
                    end_cell = table.cell(
                        data['row'] + data['rowspan'] - 1,
                        data['col'] + data['colspan'] - 1
                    )
                    cell.merge(end_cell)

                # 处理单元格内的图片
                if data['images']:
                    # 清除之前设置的文本内容，重新处理
                    cell.text = ''

                    # 先添加文本内容
                    if data['text']:
                        paragraph = cell.paragraphs[0] if cell.paragraphs else cell.add_paragraph()
                        # 设置文本样式（非勘察记录表）
                        if not is_kcjl_table:
                            for run in paragraph.runs:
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
                                    img_path = os.path.join("/app/app", src_url.lstrip("/"))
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
                                    max_width_inch = min(col_widths[data['col']] / 914400, 4.0)  # 1英寸=914400 EMU，2英寸最大
                                    img_width_px, img_height_px = original_img.width, original_img.height
                                    # 计算原始宽高（英寸）
                                    orig_width_inch = img_width_px / 96 if img_width_px else 1.0
                                    orig_height_inch = img_height_px / 96 if img_height_px else 1.0
                                    print(
                                        f"表格图片原始尺寸计算: 宽度={orig_width_inch:.2f}英寸, 高度={orig_height_inch:.2f}英寸")
                                    # 缩放比例
                                    width_ratio = max_width_inch / orig_width_inch if orig_width_inch else 1.0
                                    # 计算目标宽高（英寸）
                                    target_width_inch = orig_width_inch * width_ratio
                                    target_height_inch = orig_height_inch * width_ratio
                                    # 最小高度1.5英寸
                                    min_height_inch = 1.5
                                    if orig_width_inch > 8:
                                        # min_height_inch = 4.0
                                        target_width_inch = 4.0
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
                                    print(f"表格内图片插入成功: {img_path}")
                                    # 设置段落行高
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

                    # 处理对齐方式 - 第一个表格左对齐，其他表格按原有逻辑
                    if table_counter == 1:  # 第一个表格
                        # 表头依然居中对齐，内容左对齐
                        if data['is_header']:
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                            pf.keep_with_next = True
                            # 只有不是勘察记录表才设置表头背景色
                            if data['row'] == 0 and not is_kcjl_table:
                                shd = OxmlElement('w:shd')
                                shd.set(qn('w:fill'), 'CCFFFF')  # RGB: 204,255,255
                                tcPr = cell._element.tcPr
                                tcPr.append(shd)
                        else:
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT  # 第一个表格内容左对齐
                    else:  # 其他表格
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
                                elif data['is_number']:
                                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
                                else:
                                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT

                # 对于现场勘察记录表格，尝试保留原始样式
                if is_kcjl_table:
                    # 从原始HTML样式中提取并应用样式
                    style = data['style']
                    if style:
                        # 处理文本对齐
                        if 'text-align: center' in style:
                            for para in cell.paragraphs:
                                para.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                        elif 'text-align: right' in style:
                            for para in cell.paragraphs:
                                para.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
                        elif 'text-align: left' in style:
                            for para in cell.paragraphs:
                                para.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT

                        # 处理字体粗细
                        if 'font-weight: bold' in style:
                            for para in cell.paragraphs:
                                for run in para.runs:
                                    run.font.bold = True

                        # 处理背景色
                        bg_match = re.search(r'background-color:\s*([^;]+)', style)
                        if bg_match:
                            color_code = bg_match.group(1).strip()
                            # 简单转换常见颜色代码为RGB
                            if color_code.startswith('#'):
                                # 处理#RGB格式
                                if len(color_code) == 4:
                                    r = int(color_code[1] * 2, 16)
                                    g = int(color_code[2] * 2, 16)
                                    b = int(color_code[3] * 2, 16)
                                # 处理#RRGGBB格式
                                elif len(color_code) == 7:
                                    r = int(color_code[1:3], 16)
                                    g = int(color_code[3:5], 16)
                                    b = int(color_code[5:7], 16)
                                else:
                                    r, g, b = 255, 255, 255  # 默认白色

                                # 应用背景色
                                shd = OxmlElement('w:shd')
                                shd.set(qn('w:fill'), f"{r:02X}{g:02X}{b:02X}")
                                tcPr = cell._element.tcPr
                                tcPr.append(shd)

                # 设置单元格文本样式（仅对非勘察记录表生效）
                elif not is_kcjl_table:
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
                            # 第一个表格设置为左对齐
                            if table_counter == 1:
                                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT
                            else:
                                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

            # 找到表格下方的段落并设置样式
            table_counter += 1
            next_tag = tag.find_next_sibling()
            # 循环跳过空行标签
            while next_tag is not None:
                # 检查是否为空行（仅包含空白字符）
                if not next_tag.get_text().strip() or next_tag.get_text().strip() == "":  # 如果是空行
                    next_tag = next_tag.find_next_sibling()  # 继续查找下一个标签
                else:
                    break  # 找到非空标签，退出循环
            if (
                    next_tag is not None and
                    next_tag.name in ['p', 'div'] and
                    next_tag.get_text().strip().startswith('表') and
                    table_counter > 1 and
                    not (is_risk_table and "风险识别" in next_tag.get_text().strip()) and
                    not (is_construction_table and (
                            "施工计划" in next_tag.get_text().strip() or "进度计划" in next_tag.get_text().strip())) and
                    not (is_tension_table and (
                            "放线牵张力" in next_tag.get_text().strip() or "张力放线" in next_tag.get_text().strip())) and
                    not (is_calculation_table and any(
                        col in next_tag.get_text().strip() for col in calculation_special_cols.keys()))
            ):
                caption_text = next_tag.get_text().replace("\n", "").strip()
                # caption_paragraph = doc.add_paragraph()
                # caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                # run = caption_paragraph.add_run(caption_text)
                # # 表格标题设置为宋体五号
                # run.font.name = 'SimSun'
                # run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                # run.font.size = Pt(9)  # 五号字
                # processed_tables.add(next_tag)

                # 确保表格和标题在同一页 - 修复错误部分
                table_parent = table._element.getparent()
                if table_parent is not None:
                    prev_element = table_parent.getprevious()
                    # 检查前一个元素是否存在且是段落
                    if prev_element is not None and hasattr(prev_element, 'paragraph_format'):
                        prev_element.paragraph_format.keep_with_next = True
                    else:
                        # 备选方案：如果找不到前一个段落，直接设置表格所在段落
                        table_paragraph = table._element.getparent()
                        if hasattr(table_paragraph, 'paragraph_format'):
                            table_paragraph.paragraph_format.keep_with_next = True

                # caption_paragraph.paragraph_format.keep_with_previous = True

            # 如果是风险识别表，添加表格标题并恢复页面设置
            if is_risk_table:
                # 如果标题在表格后面，添加它
                # if risk_caption_paragraph is None and risk_caption_text:
                #     caption_para = doc.add_paragraph()
                #     caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                #     run = caption_para.add_run(risk_caption_text)
                #     run.font.name = 'SimSun'
                #     run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                #     run.font.size = Pt(9)
                #     processed_tables.add(next_tag)

                # 添加分页符确保风险识别表单独占一页
                para = doc.add_paragraph()
                para.add_run().add_break(WD_BREAK.PAGE)

                # 恢复页面设置为纵向
                new_section = doc.add_section(WD_SECTION_START.NEW_PAGE)
                if original_section:
                    new_section.orientation = original_orientation
                    new_section.page_width = original_page_width
                    new_section.page_height = original_page_height
                    new_section.left_margin = original_section.left_margin
                    new_section.right_margin = original_section.right_margin
                    new_section.top_margin = original_section.top_margin
                    new_section.bottom_margin = original_section.bottom_margin
                else:
                    new_section.orientation = WD_ORIENT.PORTRAIT

            # 新增：如果是施工计划表，添加表格标题
            if is_construction_table:
                # 如果标题在表格后面，添加它
                if construction_caption_paragraph is None and construction_caption_text:
                    caption_para = doc.add_paragraph()
                    caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    run = caption_para.add_run(construction_caption_text)
                    run.font.name = 'SimSun'
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    run.font.size = Pt(9)
                    processed_tables.add(next_tag)

            # 新增：如果是放线牵张力表，添加表格标题
            if is_tension_table:
                # 如果标题在表格后面，添加它
                if tension_caption_paragraph is None and tension_caption_text:
                    caption_para = doc.add_paragraph()
                    caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    run = caption_para.add_run(tension_caption_text)
                    run.font.name = 'SimSun'
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    run.font.size = Pt(9)
                    processed_tables.add(next_tag)

            # 新增：如果是计算相关表格，添加表格标题
            if is_calculation_table:
                # 如果标题在表格后面，添加它
                caption_text = ""
                if next_tag and next_tag.name in ['p', 'div']:
                    caption_text = next_tag.get_text().strip()
                if caption_text and caption_text.startswith('表'):
                    caption_para = doc.add_paragraph()
                    caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    run = caption_para.add_run(caption_text)
                    run.font.name = 'SimSun'
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    run.font.size = Pt(9)
                    processed_tables.add(next_tag)

        # 处理标题（h1-h3）
        elif tag.name in ['h1', 'h2', 'h3']:
            level = tag.name[1]
            text_title(doc, tag, level)

    print("=============处理html完成=============")
    doc.save(out_path)
    print(f"Word文档已保存为: {out_path}")
    # # 先删除已有的纯文本书目录
    # remove_existing_text_toc(out_path)
    # 添加节
    add_sections(out_path)
    set_page_header_from_page5(out_path, soup)
    add_toc_with_libreoffice_final(out_path)
    # update_pages(out_path)
    update_toc_with_libreoffice_final(out_path)

    set_pages_margin(out_path)
    update_toc_with_libreoffice_final(out_path)
    # 目录更新后重新应用表格宽度设置
    # reapply_special_table_settings(out_path)


def add_sections(out_path):
    insert_section_before_text(out_path, out_path, '目录')
    insert_section_before_text(out_path, out_path, '编审批页')
    insert_section_before_text(out_path, out_path, '编制说明')


def is_section_break(paragraph):
    """检查段落是否为分节符"""
    try:
        # 方法1: 检查段落是否包含分节符
        if paragraph._element.xpath('.//w:sectPr'):
            return True

        # 方法2: 检查段落样式是否为分节符相关样式
        if hasattr(paragraph, 'style') and paragraph.style and \
                'section' in paragraph.style.name.lower():
            return True

        # 方法3: 检查段落文本内容是否表示分节符
        if paragraph.text and any(keyword in paragraph.text.lower()
                                  for keyword in ['section', '分节', '分页', 'page break']):
            return True

    except Exception:
        pass

    return False


def is_paragraph_in_landscape_page(paragraph, document):
    """检查段落是否在横向页面上"""
    try:
        # 方法1: 通过段落所在的节判断页面方向
        section = get_paragraph_section(paragraph, document)
        if section and hasattr(section, 'orientation'):
            return section.orientation == 2  # 2表示横向

        # 方法2: 通过页面设置判断
        if section and hasattr(section, 'page_width') and hasattr(section, 'page_height'):
            # 如果页面宽度大于高度，则为横向
            return section.page_width > section.page_height

    except Exception as e:
        print(f"检查页面方向时出错: {e}")

    return False


def get_paragraph_section(paragraph, document):
    """获取段落所在的节"""
    try:
        # 获取段落元素
        p_element = paragraph._element

        # 遍历所有节，找到包含该段落的节
        for section in document.sections:
            # 这里需要根据实际文档结构调整判断逻辑
            # 简化的方法：检查段落是否在节的起始位置之后
            sect_pr = section._sectPr
            if sect_pr is not None:
                # 获取节的起始元素，进行比较
                # 这需要更精确的文档结构分析
                pass

    except Exception as e:
        print(f"获取段落所在节时出错: {e}")

    return None


def clean_empty_paragraphs(doc):
    """清理文档中的空段落（双击才能选中的无效空行）"""
    paragraphs_to_remove = []
    for i, para in enumerate(doc.paragraphs):
        if "编制说明" in para.text and para.style.name.startswith("Heading"):
            # 判断是否为空段落（无文本+无隐藏内容）
            if is_empty_paragraph(para) and not has_hidden_content(para) and not is_paragraph_in_landscape_page(para,
                                                                                                                doc):
                paragraphs_to_remove.append(i)

    # 从后往前删除，避免索引混乱
    for i in sorted(paragraphs_to_remove, reverse=True):
        if i < len(doc.paragraphs):
            p_element = doc.paragraphs[i]._element
            p_element.getparent().remove(p_element)

    return doc


def is_empty_paragraph(paragraph):
    """判断段落是否为空（仅含空白字符）"""
    return len(paragraph.text.strip()) == 0


def has_hidden_content(paragraph):
    """排除含分节符、图片的'假空段落'"""
    # 含分节符的段落不删
    if paragraph._element.xpath('.//w:sectPr'):
        return True
    # 含图片的段落不删
    if paragraph._element.xpath('.//w:drawing'):
        return True
    return False


def insert_section_before_text(doc_path, output_path, target_text):
    """
    在包含特定文本的段落前插入连续分节符
    """
    doc = Document(doc_path)
    headings = []
    for style in doc.styles:
        if style.type == WD_STYLE_TYPE.PARAGRAPH and style.name in ['Heading 1', 'Heading 2', 'Heading 3']:
            headings.append(style)

    if not headings:
        print("未找到标题样式，可能文档中没有使用指定标题样式")
        return

    # 收集所有段落并移除标题前后的空行
    paras = list(doc.paragraphs)
    for i, para in enumerate(paras):
        if para.style in headings:  # 检查是否属于任一标题样式
            # 设置标题段落格式：段前0磅
            paragraph_format = para.paragraph_format
            paragraph_format.space_before = Pt(0)
            paragraph_format.space_after = Pt(0)  # 如果需要也可以设置段后为0磅

    # 获取所有标题样式（Heading 1到3）
    heading_styles = []
    heading3_styles = []
    for style in doc.styles:
        if style.type == WD_STYLE_TYPE.PARAGRAPH and style.name in ['Heading 1', 'Heading 2']:
            heading_styles.append(style)
        if style.type == WD_STYLE_TYPE.PARAGRAPH and style.name in ['Heading 3']:
            heading3_styles.append(style)
    if not heading_styles:
        print("未找到一二标题样式，可能文档中没有使用指定标题样式")
        return
    if not heading3_styles:
        print("未找到三级标题样式，可能文档中没有使用指定标题样式")
        return
    # 收集所有段落并移除标题前后的空行
    paragraphs = list(doc.paragraphs)
    paragraphs_to_remove = []
    paragraphs_tree_remove = []
    for i, para in enumerate(paragraphs):
        if para.style in heading_styles:  # 检查是否属于任一标题样式
            # if "附件一" in para.text:
            #     continue
            # 检查前面的段落是否为空行
            if i > 0 and is_empty_paragraph(paragraphs[i - 1]):
                paragraphs_to_remove.append(i - 1)

            # 检查后面的段落是否为空行
            if i < len(paragraphs) - 1 and is_empty_paragraph(paragraphs[i + 1]):
                paragraphs_to_remove.append(i + 1)

    # 按逆序删除空行
    for index in sorted(set(paragraphs_to_remove), reverse=True):
        if 0 <= index < len(paragraphs):
            p_element = paragraphs[index]._element
            p_element.getparent().remove(p_element)

    for i, para in enumerate(paragraphs):
        if "附件一" in para.text and para.style.name.startswith("Heading"):
            # 在附件标题前添加分页符
            page_break_para = para.insert_paragraph_before()
            page_break_para.add_run().add_break(WD_BREAK.PAGE)
            para.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT  # 附件标题左对齐
        if "附件二" in para.text and para.style.name.startswith("Heading"):
            # 在附件标题前添加分页符
            page_break_para = para.insert_paragraph_before()
            page_break_para.add_run().add_break(WD_BREAK.PAGE)
            para.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT  # 附件标题左对齐
        if para.style in heading3_styles:  # 检查是否属于三级标题样式
            # 检查前面的段落是否为空行
            if i > 0 and is_empty_paragraph(paragraphs[i - 1]):
                # 检查前面的段落是否为分节符
                if is_section_break(paragraphs[i - 1]):
                    continue  # 如果是分节符，跳过不删除

                # 检查段落所在页面是否为横向
                if is_paragraph_in_landscape_page(para, doc):
                    continue  # 如果在横向页面，跳过不删除

                # paragraphs_tree_remove.append(i-1)
                paragraphs_tree_remove.append(i - 1)
                # 按逆序删除空行
    for index in sorted(set(paragraphs_tree_remove), reverse=True):
        if 0 <= index < len(paragraphs):
            p_element = paragraphs[index]._element
            try:
                parent = p_element.getparent()
                if parent is not None:
                    parent.remove(p_element)
            except AttributeError as e:
                print(f"移除元素时出错: {e}")
                continue  # 继续处理其他元素
    clean_empty_paragraphs(doc)
    found = False
    for i, paragraph in enumerate(doc.paragraphs):

        if target_text == "编制说明" and paragraph.style.name == "Heading 1":
            new_paragraph = paragraph.insert_paragraph_before()
            new_paragraph.add_run().add_break(WD_BREAK.PAGE)
            # clean_empty_lines(doc_path, output_path)

        if paragraph.text.replace(" ", "").strip().endswith(target_text):
            # 创建连续分节符
            section_break_xml = '''
                <w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                    <w:pPr>
                        <w:sectPr>
                            <w:type w:val="continuous"/>
                        </w:sectPr>
                    </w:pPr>
                </w:p>
            '''
            section_element = parse_xml(section_break_xml)
            paragraph._p.addprevious(section_element)

            print(f"连续分节符已插入在 '{target_text}' 前（第 {i} 段）")
            found = True
            break

    if not found:
        print(f"未找到文本 '{target_text}'")

    doc.save(output_path)


def reapply_special_table_settings(docx_path):
    """在目录更新后重新应用特殊表格（风险识别表和施工计划表）的列宽设置"""
    global risk_tables_info, construction_tables_info

    try:
        doc = Document(docx_path)

        # 重新应用风险识别表设置
        if risk_tables_info:
            for table_info in risk_tables_info:
                table_index = table_info['table_index']
                prevention_col_index = table_info['prevention_col_index']
                prevention_width = table_info['prevention_width']
                col_widths = table_info['col_widths']

                if table_index < len(doc.tables):
                    table = doc.tables[table_index]
                    # 重新锁定表格布局
                    tblPr = table._element.tblPr
                    # 添加固定布局
                    tblLayout = OxmlElement('w:tblLayout')
                    tblLayout.set(qn('w:type'), 'fixed')
                    tblPr.append(tblLayout)

                    # 重新应用列宽
                    for i, col in enumerate(table.columns):
                        if i < len(col_widths):
                            col.width = col_widths[i]
            print("风险识别表列宽设置已重新应用")

        # 新增：重新应用施工计划表设置
        if construction_tables_info:
            for table_info in construction_tables_info:
                table_index = table_info['table_index']
                remark_col_index = table_info['remark_col_index']
                remark_width = table_info['remark_width']
                col_widths = table_info['col_widths']

                if table_index < len(doc.tables):
                    table = doc.tables[table_index]
                    # 重新锁定表格布局
                    tblPr = table._element.tblPr
                    # 添加固定布局
                    tblLayout = OxmlElement('w:tblLayout')
                    tblLayout.set(qn('w:type'), 'fixed')
                    tblPr.append(tblLayout)

                    # 重新应用列宽
                    for i, col in enumerate(table.columns):
                        if i < len(col_widths):
                            col.width = col_widths[i]
            print("施工计划表备注列宽设置已重新应用")

        doc.save(docx_path)

    except Exception as e:
        print(f"重新应用特殊表格设置时出错: {e}")
        traceback.print_exc()


def find_last_with_page_service(doc, search_text):
    """
    使用页面编号服务获取准确的页码
    """
    search_desc = doc.createSearchDescriptor()
    search_desc.setSearchString(search_text)

    found = doc.findFirst(search_desc)
    last_found = None

    while found:
        last_found = found
        found = doc.findNext(found.getEnd(), search_desc)

    if not last_found:
        return 0

    try:
        # 获取页面编号服务
        page_numbering = doc.getCurrentController().getFrame().getContainerWindow().getAccessibleContext()

        # 备选方案：通过视图光标但使用更稳定的方法
        controller = doc.getCurrentController()
        view_cursor = controller.getViewCursor()

        # 先移动到文档开头，然后逐步定位
        view_cursor.gotoStart(False)

        # 创建一个文本光标在目标位置
        text = last_found.getText()
        target_cursor = text.createTextCursorByRange(last_found.getStart())

        # 通过比较位置来估算页码
        view_cursor.gotoRange(target_cursor.getStart(), False)

        # 执行页面计算
        doc.calculateLayout()  # 强制重新计算布局

        # 获取页码
        page_num = view_cursor.getPage()

        return page_num

    except Exception as e:
        print(f"使用页面服务时出错: {e}")
        # 回退到基本方法
        controller = doc.getCurrentController()
        view_cursor = controller.getViewCursor()
        view_cursor.gotoRange(last_found.getStart(), False)
        return view_cursor.getPage()


def insert_book_marks(doc_path):
    try:
        import uno
        from com.sun.star.beans import PropertyValue

        # 检查端口是否可用
        def is_port_available(port):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(2)
                    result = s.connect_ex(('localhost', port))
                    return result != 0  # 端口未被占用则返回True
            except Exception:
                return False

        # 连接到LibreOffice服务
        localContext = uno.getComponentContext()
        resolver = localContext.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", localContext)

        # 尝试连接到可用端口，扩展端口范围
        ports = [2002, 2003, 2004, 2005, 2006]
        context = None
        connected_port = None

        for port in ports:
            try:
                if not is_port_available(port):
                    print(f"端口 {port} 已被占用，尝试下一个端口")
                    continue

                context = resolver.resolve(f"uno:socket,host=localhost,port={port};urp;StarOffice.ComponentContext")
                connected_port = port
                print(f"成功连接到端口 {port}")
                break
            except Exception as e:
                print(f"端口 {port} 连接失败: {str(e)}")
                continue

        # 如果没有找到可用连接，尝试启动新实例
        if not context:
            print("无法连接到现有LibreOffice服务，尝试启动新实例")

            # 找到第一个可用端口
            available_port = None
            for port in ports:
                if is_port_available(port):
                    available_port = port
                    break

            if not available_port:
                print("所有端口都被占用，无法启动LibreOffice服务")
                return False

            # 先确保没有残留的LibreOffice进程
            try:
                if subprocess.run(["pgrep", "soffice"], capture_output=True, text=True).returncode == 0:
                    print("检测到残留的LibreOffice进程，尝试终止它们")
                    subprocess.run(["pkill", "soffice"], timeout=10)
                    time.sleep(5)
            except Exception as e:
                print(f"终止残留进程时出错: {e}")

            # 启动新的LibreOffice实例
            try:
                subprocess.Popen([
                    'soffice',
                    '--headless',
                    f'--accept=socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext',
                    '--nofirststartwizard',
                    '--norestore',  # 不恢复上次会话
                    '--nologo'  # 不显示启动logo
                ])

                # 等待服务启动
                max_attempts = 10
                attempt = 0
                while attempt < max_attempts:
                    time.sleep(2)
                    attempt += 1
                    try:
                        context = resolver.resolve(
                            f"uno:socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext")
                        connected_port = available_port
                        print(f"成功启动并连接到端口 {available_port}")
                        break
                    except:
                        print(f"等待服务启动... ({attempt}/{max_attempts})")

                if not context:
                    print("启动LibreOffice服务失败")
                    return False

            except Exception as e:
                print(f"启动LibreOffice服务时出错: {e}")
                return False

        desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
        print(f"成功连接到LibreOffice (端口 {connected_port})，开始更新目录")

        # 准备文件URL
        url = uno.systemPathToFileUrl(str(doc_path))

        # 设置打开文档的属性
        props = []
        prop = PropertyValue()
        prop.Name = "Hidden"
        prop.Value = True
        props.append(prop)

        # 打开文档
        doc = desktop.loadComponentFromURL(url, "_blank", 0, tuple(props))
        # 结尾插入标签
        text = doc.getText()
        cursor = text.createTextCursor()
        cursor.gotoEnd(False)
        new_bookmark = doc.createInstance("com.sun.star.text.Bookmark")
        new_bookmark.setName("EndSign")
        text.insertTextContent(cursor, new_bookmark, False)
        doc.store()
        doc.close(True)

        # 尝试优雅地关闭LibreOffice服务
        try:
            if connected_port:
                print(f"尝试关闭端口 {connected_port} 上的LibreOffice服务")
                ctx = resolver.resolve(
                    f"uno:socket,host=localhost,port={connected_port};urp;StarOffice.ComponentContext")
                manager = ctx.ServiceManager
                desktop = manager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
                desktop.terminate()
        except Exception as e:
            print(f"关闭服务时出错: {e}")

    except Exception as e:
        traceback.print_exc()
        return 0


def update_pages(out_path):
    """使用书签的方式更新页码"""
    insert_book_marks(out_path)
    print("尾部书签已插入")


def is_empty_paragraph(paragraph):
    """判断段落是否为空行"""
    # 检查段落文本是否为空且没有复杂内容
    return len(paragraph.text.strip()) == 0 and not paragraph._element.xpath(".//w:drawing")


def set_pages_margin(out_path):
    # 确保正确创建或打开文档
    doc = Document(out_path)

    # 设置所有节的页边距
    for section in doc.sections:
        # 明确设置节的起始类型（可选，但有时能解决问题）
        section.start_type = 2  # 2 表示连续分节

        # 设置页边距
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(3)
        section.left_margin = Cm(2.8)
        section.right_margin = Cm(2.6)
        section.header_distance = Cm(0.8)  # 新增：设置页眉上边距为 0.8cm
        # 设置页脚距离
        section.footer_distance = Cm(2.2)
    # 关键：确保正确保存文档
    doc.save(out_path)


def set_page_header_from_page5(out_path, soup):
    doc = Document(out_path)

    # 辅助函数：智能换行处理（基于字符数简单判断）
    def smart_text_wrap(text, max_chars):
        if len(text) <= max_chars:
            return text, False

        # 简单按字符数换行
        lines = []
        current_line = ""
        for char in text:
            current_line += char
            # 如果达到最大字符数，强制换行
            if len(current_line) >= max_chars:
                # 尝试在标点符号处换行
                if char in ['，', '。', '；', '、', '：', '）', '》', '」', '』', '）', '，', '。', ' ', '；']:
                    lines.append(current_line)
                    current_line = ""
                else:
                    # 如果没有标点，强制换行
                    lines.append(current_line)
                    current_line = char
        if current_line:
            lines.append(current_line)
        # 最多允许2行
        if len(lines) > 2:
            # 如果超过2行，合并前两行或截断
            if len(lines[0]) + len(lines[1]) <= max_chars * 1.3:
                lines = [lines[0] + lines[1]] + lines[2:]
            else:
                lines = lines[:2]
        #                # 如果第二行太长，适当截断
        #                if len(lines[1]) > max_chars:
        #                    lines[1] = lines[1][:max_chars-3] + "..."
        return '\n'.join(lines), len(lines) > 1

    # 处理文档节的页眉页脚
    sections = doc.sections

    # 第一节：无页眉页脚
    if sections:
        first_section = sections[0]
        first_header = first_section.header
        first_header.is_linked_to_previous = False
        for paragraph in first_header.paragraphs:
            paragraph.clear()

        first_footer = first_section.footer
        first_footer.is_linked_to_previous = False
        for paragraph in first_footer.paragraphs:
            paragraph.clear()

    for i in range(1, len(sections)):
        section = sections[i]
        header = section.header
        header.is_linked_to_previous = False

        footer = section.footer
        footer.is_linked_to_previous = False

        # 设置页眉内容 - 先清除所有现有段落
        for paragraph in header.paragraphs:
            p = paragraph._element
            p.getparent().remove(p)

        # 创建新的页眉段落
        header_paragraph = header.add_paragraph()

        # 获取页眉文本
        p_tags = soup.select('p:nth-of-type(1), p:nth-of-type(3)')
        if p_tags and "方案" in p_tags[-1].text:
            text1 = p_tags[-1].text.replace("\n", "").strip().replace(" ", "").strip()
        elif p_tags:
            text1 = p_tags[-1].text.replace("\n", "").strip().replace(" ", "").strip()
        else:
            text1 = "默认页眉"
        text2 = p_tags[0].text.replace("\n", "").strip().replace(" ", "").strip() if p_tags else ""
        # 更可靠的页面方向判断方法
        is_landscape = False

        try:
            # 方法1：直接检查XML中的页面方向属性
            sectPr = section._sectPr
            pgSz = sectPr.xpath('.//w:pgSz')[0]
            orient = pgSz.get(qn('w:orient'))

            if orient and orient == 'landscape':
                is_landscape = True
            else:
                # 方法2：通过页面尺寸数值判断
                page_width = section.page_width
                page_height = section.page_height

                # 如果页面尺寸有效，使用尺寸判断
                if page_width is not None and page_height is not None:
                    # 标准A4纵向：宽8.27英寸，高11.69英寸
                    # 标准A4横向：宽11.69英寸，高8.27英寸
                    if page_width > page_height:
                        is_landscape = True
                        print(f"Section {i}: 通过页面尺寸判断为横向 ({page_width} > {page_height})")
                    else:
                        print(f"Section {i}: 判断为纵向 ({page_width} <= {page_height})")
                else:
                    # 方法3：默认假设为纵向，但检查是否有明显的横向特征
                    # 检查页面宽度是否大于某个阈值
                    try:
                        width_attr = pgSz.get(qn('w:w'))
                        height_attr = pgSz.get(qn('w:h'))
                        if width_attr and height_attr:
                            width_val = int(width_attr) / 1440  # 转换为英寸
                            height_val = int(height_attr) / 1440
                            if width_val > height_val:
                                is_landscape = True
                            else:
                                print(f"Section {i}: 判断为纵向 ({width_val} <= {height_val})")
                        else:
                            print(f"Section {i}: 使用默认纵向（无法确定页面方向）")
                    except:
                        print(f"Section {i}: 使用默认纵向（解析失败）")

        except Exception as e:
            print(f"Section {i}: 页面方向判断失败，使用默认纵向 - {e}")

        # 根据页面方向设置参数
        if is_landscape:
            # 横向页面：使用更大的留白区域
            text1_max_chars = 25  # text1最大允许字符数
            # 横向页面制表位设置 - 大幅增加中间留白
            left_tab_pos = Inches(0.5)  # text2左对齐位置
            center_tab_pos = Inches(8.0)  # 中间留白位置（大幅增加）
            right_tab_pos = Inches(5.5)  # text1右对齐位置
        else:
            # 纵向页面：正常参数
            text1_max_chars = 30  # text1最大允许字符数
            #            if len(text1) > 25:
            #                # 纵向页面制表位设置
            #                left_tab_pos = Inches(0)    # text2左对齐位置
            #                center_tab_pos = Inches(4.0)  # 中间留白位置
            #                right_tab_pos = Inches(5.5)   # text1右对齐位置
            #            elif len(text1) < 15:
            #                # 纵向页面制表位设置
            #                left_tab_pos = Inches(0)    # text2左对齐位置
            #                center_tab_pos = Inches(6.0)  # 中间留白位置
            #                right_tab_pos = Inches(5.5)   # text1右对齐位置
            #            else:
            # 纵向页面制表位设置
            left_tab_pos = Inches(0)  # text2左对齐位置
            center_tab_pos = Inches(4.5)  # 中间留白位置
            right_tab_pos = Inches(5.5)  # text1右对齐位置

        # 对text1进行换行处理
        text1_wrapped, needs_wrap = smart_text_wrap(text1, text1_max_chars)

        # 清除并重新设置制表位
        tab_stops = header_paragraph.paragraph_format.tab_stops
        for tab in list(tab_stops):
            tab_stops.remove(tab)

        # 纵向页面：正常制表位
        tab_stops.add_tab_stop(left_tab_pos, WD_TAB_ALIGNMENT.LEFT)
        tab_stops.add_tab_stop(center_tab_pos, WD_TAB_ALIGNMENT.CENTER)
        tab_stops.add_tab_stop(right_tab_pos, WD_TAB_ALIGNMENT.RIGHT)

        # 构建制表符字符串
        tabs = '\t' * 2

        print("使用单行显示模式")
        # 单行显示：text2左对齐 + 中间留白 + text1右对齐
        header_paragraph.text = f'{text2}{tabs}{text1_wrapped}'

        # 添加页眉分割线
        pPr = header_paragraph._element.get_or_add_pPr()
        pBdr = OxmlElement('w:pBdr')
        bottom_bdr = OxmlElement('w:bottom')
        bottom_bdr.set(qn('w:val'), 'single')
        bottom_bdr.set(qn('w:sz'), '4')
        bottom_bdr.set(qn('w:space'), '1')
        bottom_bdr.set(qn('w:color'), '000000')
        pBdr.append(bottom_bdr)
        pPr.append(pBdr)

        # 设置段落格式
        header_paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        header_paragraph.paragraph_format.left_indent = Inches(0)
        header_paragraph.paragraph_format.first_line_indent = Inches(0)
        header_paragraph.paragraph_format.space_after = Pt(0)
        header_paragraph.paragraph_format.space_before = Pt(0)
        header_paragraph.paragraph_format.line_spacing = 1.0

        # 设置字体
        for run in header_paragraph.runs:
            run.font.name = 'SimSun'
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            run.font.size = Pt(10.5)

        # 前两节不设置页脚
        if i < 3:
            continue

        # 设置页脚（第X页 / 共Y页）
        for paragraph in footer.paragraphs:
            p = paragraph._element
            p.getparent().remove(p)

        footer_paragraph = footer.add_paragraph()
        footer_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

        # 添加页脚上方分割线
        pPr_footer = footer_paragraph._element.get_or_add_pPr()
        pBdr_footer = OxmlElement('w:pBdr')
        top = OxmlElement('w:top')
        top.set(qn('w:val'), 'single')
        top.set(qn('w:sz'), '4')
        top.set(qn('w:space'), '1')
        top.set(qn('w:color'), '000000')
        pBdr_footer.append(top)
        pPr_footer.append(pBdr_footer)

        # 添加页码字段（当前页）
        footer_paragraph.add_run("第")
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

        footer_paragraph.add_run("页 / 共")

        # 添加总页数字段
        run = footer_paragraph.add_run()
        fldChar = OxmlElement('w:fldChar')
        fldChar.set(qn('w:fldCharType'), 'begin')
        run._element.append(fldChar)
        instrText = OxmlElement('w:instrText')
        instrText.set(qn('xml:space'), 'preserve')
        instrText.text = ' PAGEREF EndSign '
        run._element.append(instrText)
        fldChar = OxmlElement('w:fldChar')
        fldChar.set(qn('w:fldCharType'), 'end')
        run._element.append(fldChar)
        footer_paragraph.add_run("页")

        # 设置页脚字体
        for run in footer_paragraph.runs:
            run.font.name = 'SimSun'
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            run.font.size = Pt(10.5)

        # 第四节开始页码从1计数
        if i == 3:
            sectPr = section._sectPr
            pgNumType = OxmlElement('w:pgNumType')
            pgNumType.set(qn('w:start'), '1')
            sectPr.append(pgNumType)

    doc.save(out_path)


def set_page_header_from_page15(out_path, soup):
    doc = Document(out_path)
    # 核心常量
    MAX_INT32 = 2147483647  # 32位整数最大值
    tab_index = None
    default_tab_pos = 0

    # 辅助函数：严格控制换行，优先单行显示
    def chinese_friendly_wrap(text, max_chars):
        # 大幅提高换行阈值，优先在一行显示
        if len(text) <= max_chars * 1.2:  # 允许超出字符限制50%再换行
            return text

        lines = []
        current_line = ""

        for char in text:
            # 仅在接近最大字符数且遇到标点时才换行
            if char in ['，', '。', '；', '、', '：'] and len(current_line) + 1 >= max_chars * 1.2:
                lines.append(current_line + char)
                current_line = ""
                continue

            # 只有当字符数远超限制时才强制换行
            if len(current_line) >= max_chars * 1.2:
                lines.append(current_line)
                current_line = char
            else:
                current_line += char

        if current_line:
            lines.append(current_line)

        # 最多允许2行，但优先保持单行
        return '\n'.join(lines[:2])

    # 处理文档节的页眉页脚
    sections = doc.sections

    # 第一节：无页眉页脚
    if sections:
        first_section = sections[0]
        first_header = first_section.header
        first_header.is_linked_to_previous = False
        for paragraph in first_header.paragraphs:
            paragraph.clear()

        first_footer = first_section.footer
        first_footer.is_linked_to_previous = False
        for paragraph in first_footer.paragraphs:
            paragraph.clear()

    for i in range(1, len(sections)):
        section = sections[i]
        header = section.header
        header.is_linked_to_previous = False

        footer = section.footer
        footer.is_linked_to_previous = False

        # 设置页眉内容
        header.paragraphs[0].clear() if header.paragraphs else None
        header_paragraph = header.paragraphs[0] if header.paragraphs else header.add_paragraph()

        # 获取页眉文本
        p_tags = soup.select('p:nth-of-type(1), p:nth-of-type(3)')
        if p_tags and "方案" in p_tags[-1].text:
            text1 = p_tags[-1].text.replace("\n", "").strip().replace(" ", "").strip()
        elif p_tags:
            text1 = p_tags[-1].text.replace("\n", "").strip().replace(" ", "").strip()
        else:
            text1 = "默认页眉"
        text2 = p_tags[0].text.replace("\n", "").strip().replace(" ", "").strip() if p_tags else ""

        # # 清除段落原有内容
        header_paragraph.clear()

        # 页面方向判断
        is_landscape = section.orientation == 2
        # 设置制表位（确保右侧有足够空间）
        tab_stops = header_paragraph.paragraph_format.tab_stops
        # 清除旧制表位
        for tab in list(tab_stops):
            tab_stops.remove(tab)
        # 关键调整：增大每行允许的最大字符数，减少换行概率
        if is_landscape:
            tab_index = '\t\t'
            default_tab_pos = Inches(7.5)  # 制表位右移，增加右侧空间
        else:
            tab_index = '\t'
            default_tab_pos = Inches(5.3)  # 制表位右移
        tab_stops.add_tab_stop(Twips(default_tab_pos), WD_TAB_ALIGNMENT.RIGHT)

        header_paragraph.text = f'{text2}{tab_index}{text1}'

        # 段落格式优化：禁止自动分页和不必要的换行
        header_paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        header_paragraph.paragraph_format.wrap_text = True
        header_paragraph.paragraph_format.allow_auto_hyphenation = False  # 禁止自动断字
        header_paragraph.paragraph_format.line_spacing = 1.0
        # 设置字体
        for run in header_paragraph.runs:
            run.font.name = 'SimSun'
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            run.font.size = Pt(10.5)
            # 强制横向显示
            rPr = run._element.get_or_add_rPr()
            text_dir = OxmlElement('w:textDirection')
            text_dir.set(qn('w:val'), 'lrTb')
            rPr.append(text_dir)

        # 添加页眉分割线
        pPr = header_paragraph._element.get_or_add_pPr()
        pBdr = OxmlElement('w:pBdr')
        bottom_bdr = OxmlElement('w:bottom')
        bottom_bdr.set(qn('w:val'), 'single')
        bottom_bdr.set(qn('w:sz'), '4')
        bottom_bdr.set(qn('w:space'), '1')
        bottom_bdr.set(qn('w:color'), '000000')
        pBdr.append(bottom_bdr)
        pPr.append(pBdr)

        # 前两节不设置页脚
        if i < 3:
            continue

        # 设置页脚（第X页 / 共Y页）
        if footer.paragraphs:
            footer_paragraph = footer.paragraphs[0]
            footer_paragraph.clear()
        else:
            footer_paragraph = footer.add_paragraph()
        footer_paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

        # 添加页脚上方分割线
        pPr_footer = footer_paragraph._element.get_or_add_pPr()
        pBdr_footer = OxmlElement('w:pBdr')
        top = OxmlElement('w:top')
        top.set(qn('w:val'), 'single')
        top.set(qn('w:sz'), '4')
        top.set(qn('w:space'), '1')
        top.set(qn('w:color'), '000000')
        pBdr_footer.append(top)
        pPr_footer.append(pBdr_footer)

        # 添加页码字段（当前页）
        footer_paragraph.add_run("第")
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

        footer_paragraph.add_run("页 / 共")

        # 添加总页数字段
        run = footer_paragraph.add_run()
        fldChar = OxmlElement('w:fldChar')
        fldChar.set(qn('w:fldCharType'), 'begin')
        run._element.append(fldChar)
        instrText = OxmlElement('w:instrText')
        instrText.set(qn('xml:space'), 'preserve')
        instrText.text = ' PAGEREF EndSign '
        run._element.append(instrText)
        fldChar = OxmlElement('w:fldChar')
        fldChar.set(qn('w:fldCharType'), 'end')
        run._element.append(fldChar)
        footer_paragraph.add_run("页")

        # 设置页脚字体
        for run in footer_paragraph.runs:
            run.font.name = 'SimSun'
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            run.font.size = Pt(10.5)

        # 第四节开始页码从1计数
        if i == 3:
            sectPr = section._sectPr
            pgNumType = OxmlElement('w:pgNumType')
            pgNumType.set(qn('w:start'), '1')
            sectPr.append(pgNumType)

    # 清理最后一个空白段落
    if doc.paragraphs and not doc.paragraphs[-1].text.strip():
        doc.paragraphs[-1]._element.getparent().remove(doc.paragraphs[-1]._element)

    doc.save(out_path)


def text_alignment_normal(style_list, paragraph):
    """设置段落对齐方式，确保正文两端对齐"""
    if "text-align: center" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
    elif "text-align: right" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.JUSTIFY
    elif "text-align: justify" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.JUSTIFY
    else:  # 默认设置为两端对齐
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.JUSTIFY


def text_title(doc, tag, level):
    """设置标题样式（固定28磅行距+首行缩进）"""
    paragraph = doc.add_paragraph()
    title = doc.add_heading(level=int(level))
    set_fixed_line_spacing(title)
    run = title.add_run(tag.get_text().replace("\n", "").strip())
    # if "附件一" in tag.get_text():
    #     # 在附件标题前添加分页符
    #     page_break_para = paragraph.insert_paragraph_before()
    #     page_break_para.add_run().add_break(WD_BREAK.PAGE)
    #     paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT  # 附件标题左对齐
    # if "附件二" in tag.get_text():
    #     # 在附件标题前添加分页符
    #     page_break_para = paragraph.insert_paragraph_before()
    #     page_break_para.add_run().add_break(WD_BREAK.PAGE)
    #     paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT  # 附件标题左对齐
    # 添加适当的段后间距
    # paragraph.paragraph_format.space_after = Pt(12)
    title.paragraph_format.first_line_indent = Pt(28)
    # 关键修改：确保标题后没有额外间距
    title.paragraph_format.space_after = Pt(0)

    set_font_style(run, level=str(level))


def set_font_style(run, level=None):
    if level == '1':
        run.font.bold = True
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run.font.size = Pt(16)  # 3号字
    elif level == '2':
        run.font.bold = True
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run.font.size = Pt(14)  # 4号字
    elif level == '3':
        run.font.bold = True
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run.font.size = Pt(14)  # 4号字
    else:
        run.font.bold = False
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

        # 目录标题模式（匹配"目录"或"目  录"）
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
                start = toc_start_idx + 1
                end = first_heading_idx - 1

                # print(f"删除目录范围: 第{start + 1}段到第{end + 1}段")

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

            # print(f"替代方案 - 删除目录范围: 第{start + 1}段到第{end + 1}段")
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


def update_toc_with_libreoffice_final(docx_path):
    """增强版：确保目录正确更新"""
    try:
        pf = platform.system()

        if "Linux" in pf:
            print("正在使用LibreOffice处理目录...")

            # 确保目录正确更新
            if ensure_toc_updated(docx_path):
                print("目录添加并更新成功")
            else:
                print("目录添加成功，但更新可能不完整")

        # 插入目录后，插入分页符
        insert_page_break_after_toc_break(docx_path)
        return True

    except Exception as e:
        print(f"处理目录失败: {e}")
        traceback.print_exc()
        return False


def add_toc_with_libreoffice_final(docx_path):
    """增强版：添加并确保目录正确更新"""
    try:
        pf = platform.system()

        if "Windows" in pf:
            print("当前系统是Windows，尝试使用Word COM接口更新目录")
            # Windows系统下使用pywin32直接调用Word的COM接口
            try:
                import win32com.client
                import pythoncom

                # 初始化COM
                pythoncom.CoInitialize()

                # 创建Word应用实例
                word = win32com.client.Dispatch("Word.Application")
                word.Visible = False  # 后台运行，不显示窗口
                word.DisplayAlerts = False  # 禁用警告

                try:
                    # 打开文档
                    doc = word.Documents.Open(str(docx_path))

                    # 查找目录位置
                    toc_range = None
                    for para in doc.Paragraphs:
                        if re.match(r"^目\s*录$", para.Range.Text.strip()):
                            # 移动到目录标题之后
                            para.Range.Collapse(1)  # 1 = wdCollapseEnd
                            toc_range = para.Range
                            break

                    # 如果找到目录位置，添加目录
                    if toc_range:
                        print("在文档中找到目录标题，准备添加目录")
                        # 添加目录
                        toc = doc.TablesOfContents.Add(
                            Range=toc_range,
                            UseFields=True,
                            UseHeadingStyles=True,
                            UpperHeadingLevel=1,
                            LowerHeadingLevel=3,
                            IncludePageNumbers=True,
                            RightAlignPageNumbers=True
                        )
                        print("目录添加成功")
                    else:
                        print("未找到目录标题，在文档开头添加目录")
                        # 在文档开头添加目录
                        toc = doc.TablesOfContents.Add(
                            Range=doc.Range(0, 0),
                            UseFields=True,
                            UseHeadingStyles=True,
                            UpperHeadingLevel=1,
                            LowerHeadingLevel=3,
                            IncludePageNumbers=True,
                            RightAlignPageNumbers=True
                        )

                except Exception as e:
                    print(f"添加目录时出错: {e}")
                    traceback.print_exc()

                try:
                    # 强制更新所有目录
                    print("强制更新所有目录...")
                    for toc in doc.TablesOfContents:
                        toc.Update()

                    # 强制更新所有字段（包括页码）
                    print("更新所有文档字段...")
                    doc.Fields.Update()

                    # 保存更改
                    print("保存文档更改...")
                    doc.Save()

                    print("Windows系统下使用Word成功更新目录")
                    return True
                except Exception as e:
                    print(f"更新目录时出错: {e}")
                    traceback.print_exc()
                finally:
                    # 关闭文档和Word应用
                    if 'doc' in locals():
                        doc.Close()
                    word.Quit()
                    # 释放COM资源
                    pythoncom.CoUninitialize()

            except ImportError:
                print("未安装pywin32库，无法使用Word COM接口，请安装pywin32")
                return False
            except Exception as e:
                print(f"Windows系统更新目录失败: {e}")
                traceback.print_exc()
                return False

        elif "Linux" in pf:
            print("正在使用LibreOffice处理目录...")
            # 先删除已有的纯文本书目录
            remove_existing_text_toc(docx_path)
            # 添加新目录
            add_table_of_contents(docx_path)

            # 确保目录正确更新
            if ensure_toc_updated(docx_path):
                print("目录添加并更新成功")
            else:
                print("目录添加成功，但更新可能不完整")

        # 插入目录后，插入分页符
        insert_page_break_after_toc_break(docx_path)
        return True

    except Exception as e:
        print(f"处理目录失败: {e}")
        traceback.print_exc()
        return False


def add_table_of_contents(doc_path):
    try:
        import uno
        from com.sun.star.connection import NoConnectException

        # 检查端口是否可用
        def is_port_available(port):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(2)
                    result = s.connect_ex(('localhost', port))
                    return result != 0  # 端口未被占用则返回True
            except Exception:
                return False

        # 尝试连接到可用端口
        ports = [2002, 2003, 2004, 2005, 2006]
        context = None
        connected_port = None
        localContext = uno.getComponentContext()
        resolver = localContext.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", localContext)

        # 尝试不同的端口
        for port in ports:
            try:
                context = resolver.resolve(f"uno:socket,host=localhost,port={port};urp;StarOffice.ComponentContext")
                print(f"成功连接到端口 {port}")
                break
            except NoConnectException:
                continue

        if not context:
            print("无法连接到LibreOffice/OpenOffice服务，尝试启动新实例")
            # 找到第一个可用端口
            available_port = None
            for port in ports:
                if is_port_available(port):
                    available_port = port
                    break

            if not available_port:
                print("所有端口都被占用，无法启动LibreOffice服务")
                return False

            # 先确保没有残留的LibreOffice进程
            try:
                if subprocess.run(["pgrep", "soffice"], capture_output=True, text=True).returncode == 0:
                    print("检测到残留的LibreOffice进程，尝试终止它们")
                    subprocess.run(["pkill", "soffice"], timeout=10)
                    time.sleep(5)
            except Exception as e:
                print(f"终止残留进程时出错: {e}")

            # 启动新的LibreOffice实例
            try:
                subprocess.Popen([
                    'soffice',
                    '--headless',
                    f'--accept=socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext',
                    '--nofirststartwizard',
                    '--norestore',  # 不恢复上次会话
                    '--nologo'  # 不显示启动logo
                ])

                # 等待服务启动
                max_attempts = 10
                attempt = 0
                while attempt < max_attempts:
                    time.sleep(2)
                    attempt += 1
                    try:
                        context = resolver.resolve(
                            f"uno:socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext")
                        connected_port = available_port
                        print(f"成功启动并连接到端口 {available_port}")
                        break
                    except:
                        print(f"等待服务启动... ({attempt}/{max_attempts})")

                if not context:
                    print("启动LibreOffice服务失败")
                    return False

            except Exception as e:
                print(f"启动LibreOffice服务时出错: {e}")
                return False

        desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
        print("连接成功，开始添加目录")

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
                if "目录" in para_text or "目  录" in para_text:
                    cursor.gotoRange(para.End, False)
                    text.insertTextContent(cursor, toc, False)
                    found = True
                    break

        if not found:
            print("未找到“目录”段落，目录未插入。")

        # 设置目录样式字体
        styles = doc.StyleFamilies.getByName("ParagraphStyles")
        for i in range(1, 10):
            style_name = f"Contents {i}"
            if styles.hasByName(style_name):
                style = styles.getByName(style_name)
                style.CharFontName = "SimSun"
                style.CharHeight = 14
                style.CharFontNameAsian = "SimSun"
                style.CharHeightAsian = 14

        # 递归设置内容字体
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
            index.update()

        doc.store()
        doc.close(True)
        print("目录添加成功")

    except Exception as e:
        traceback.print_exc()
        print(f"添加目录时出错: {e}")
        try:
            if 'doc' in locals():
                doc.close(False)
        except:
            pass


def ensure_toc_updated(docx_path):
    """
    确保目录被正确更新的综合方法
    结合多种更新策略，最大限度保证成功率
    """
    # 先尝试API方法更新
    if update_table_of_contents(docx_path):
        return True

    # 如果API方法失败，尝试命令行转换方法
    print("尝试使用命令行方法更新目录")
    try:
        # 创建临时文件用于转换
        temp_dir = tempfile.mkdtemp()
        file_name = os.path.basename(docx_path)
        temp_output = os.path.join(temp_dir, file_name)

        # 使用LibreOffice命令行转换来触发更新
        cmd = [
            'soffice',
            '--headless',
            '--norestore',
            '--nologo',
            f'--convert-to', 'docx',
            '--outdir', temp_dir,
            docx_path
        ]

        # 第一次转换
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            text=True
        )

        # 第二次转换确保更新生效
        if result.returncode == 0:
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=120,
                text=True
            )

        if result.returncode == 0 and os.path.exists(temp_output):
            # 替换原文件
            os.replace(temp_output, docx_path)
            print("通过命令行转换成功更新目录")
            return True
        else:
            print(f"命令行转换失败: {result.stderr}")
            return False

    except Exception as e:
        print(f"命令行更新方法失败: {e}")
        return False
    finally:
        # 清理临时文件
        try:
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)
        except:
            pass


def update_table_of_contents(doc_path):
    """
    使用LibreOffice API强制更新文档中的所有目录，修复连接问题
    """
    try:
        import uno
        from com.sun.star.beans import PropertyValue

        # 检查端口是否可用
        def is_port_available(port):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(2)
                    result = s.connect_ex(('localhost', port))
                    return result != 0  # 端口未被占用则返回True
            except Exception:
                return False

        # 连接到LibreOffice服务
        localContext = uno.getComponentContext()
        resolver = localContext.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", localContext)

        # 尝试连接到可用端口，扩展端口范围
        ports = [2002, 2003, 2004, 2005, 2006]
        context = None
        connected_port = None

        for port in ports:
            try:
                if not is_port_available(port):
                    print(f"端口 {port} 已被占用，尝试下一个端口")
                    continue

                context = resolver.resolve(f"uno:socket,host=localhost,port={port};urp;StarOffice.ComponentContext")
                connected_port = port
                print(f"成功连接到端口 {port}")
                break
            except Exception as e:
                print(f"端口 {port} 连接失败: {str(e)}")
                continue

        # 如果没有找到可用连接，尝试启动新实例
        if not context:
            print("无法连接到现有LibreOffice服务，尝试启动新实例")

            # 找到第一个可用端口
            available_port = None
            for port in ports:
                if is_port_available(port):
                    available_port = port
                    break

            if not available_port:
                print("所有端口都被占用，无法启动LibreOffice服务")
                return False

            # 先确保没有残留的LibreOffice进程
            try:
                if subprocess.run(["pgrep", "soffice"], capture_output=True, text=True).returncode == 0:
                    print("检测到残留的LibreOffice进程，尝试终止它们")
                    subprocess.run(["pkill", "soffice"], timeout=10)
                    time.sleep(5)
            except Exception as e:
                print(f"终止残留进程时出错: {e}")

            # 启动新的LibreOffice实例
            try:
                subprocess.Popen([
                    'soffice',
                    '--headless',
                    f'--accept=socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext',
                    '--nofirststartwizard',
                    '--norestore',  # 不恢复上次会话
                    '--nologo'  # 不显示启动logo
                ])

                # 等待服务启动
                max_attempts = 10
                attempt = 0
                while attempt < max_attempts:
                    time.sleep(2)
                    attempt += 1
                    try:
                        context = resolver.resolve(
                            f"uno:socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext")
                        connected_port = available_port
                        print(f"成功启动并连接到端口 {available_port}")
                        break
                    except:
                        print(f"等待服务启动... ({attempt}/{max_attempts})")

                if not context:
                    print("启动LibreOffice服务失败")
                    return False

            except Exception as e:
                print(f"启动LibreOffice服务时出错: {e}")
                return False

        desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
        print(f"成功连接到LibreOffice (端口 {connected_port})，开始更新目录")

        # 准备文件URL
        url = uno.systemPathToFileUrl(str(doc_path))

        # 设置打开文档的属性
        load_props = []
        prop = PropertyValue()
        prop.Name = "Hidden"
        prop.Value = True
        load_props.append(prop)

        # 打开文档
        doc = desktop.loadComponentFromURL(url, "_blank", 0, load_props)

        if not doc.supportsService("com.sun.star.text.TextDocument"):
            print("不是Writer文档，无法更新目录")
            doc.close(True)
            return False

        text = doc.getText()
        cursor = text.createTextCursor()
        cursor.gotoEnd(False)
        new_bookmark = doc.createInstance("com.sun.star.text.Bookmark")
        new_bookmark.setName("EndSign")
        text.insertTextContent(cursor, new_bookmark, False)

        # 尝试多种方式更新目录
        success = False
        retry_count = 3

        for attempt in range(retry_count):
            try:
                # print(f"更新目录，尝试 {attempt + 1}/{retry_count}")

                # 方法1：更新所有目录索引
                indexes = doc.getDocumentIndexes()
                if indexes.hasElements():
                    for index in indexes:
                        # 强制更新目录
                        index.update()
                        print("已更新目录内容和页码")

                # 方法2：更新所有字段（包括页码）
                docFields = doc.getTextFields()
                if docFields.hasElements():
                    enum = docFields.createEnumeration()
                    while enum.hasMoreElements():
                        field = enum.nextElement()
                        field.update()
                        if hasattr(field, "refresh"):
                            field.refresh()
                    print("已更新所有文档字段")

                # 方法3：刷新整个文档
                doc.refresh()
                print("已刷新整个文档")

                # 保存更改
                doc.store()
                success = True
                break

            except Exception as e:
                print(f"第 {attempt + 1} 次尝试失败: {e}")
                if attempt < retry_count - 1:
                    time.sleep(2)  # 等待后重试

        # 关闭文档
        doc.close(True)

        # 尝试优雅地关闭LibreOffice服务
        try:
            if connected_port:
                print(f"尝试关闭端口 {connected_port} 上的LibreOffice服务")
                ctx = resolver.resolve(
                    f"uno:socket,host=localhost,port={connected_port};urp;StarOffice.ComponentContext")
                manager = ctx.ServiceManager
                desktop = manager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
                desktop.terminate()
        except Exception as e:
            print(f"关闭服务时出错: {e}")

        if success:
            print("目录更新成功")
            return True
        else:
            print("所有更新尝试都失败")
            return False

    except Exception as e:
        traceback.print_exc()
        print(f"更新目录时发生错误: {e}")
        return False


def update_toc_with_libreoffice_cli(docx_path):
    """
    使用LibreOffice命令行直接更新目录
    原理：让LibreOffice完整打开文档并保存，触发自动更新
    """
    if not os.path.exists(docx_path):
        raise FileNotFoundError(f"文档不存在: {docx_path}")

    # 创建临时文件用于输出
    temp_dir = tempfile.mkdtemp()
    file_name = os.path.basename(docx_path)
    temp_output = os.path.join(temp_dir, file_name)

    # 构建LibreOffice命令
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
        # 若分节也被删除,再新增一个分节符
    if len(doc.sections) < 6:
        for i, paragraph in enumerate(doc.paragraphs):
            if "编制说明" in paragraph.text:
                print(f"分节变少，插入新的分节符2")
                # 创建连续分节符
                section_break_xml = '''
                    <w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                        <w:pPr>
                            <w:sectPr>
                                <w:type w:val="continuous"/>
                            </w:sectPr>
                        </w:pPr>
                    </w:p>
                '''
                section_element = parse_xml(section_break_xml)
                paragraph._p.addprevious(section_element)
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
    docx_name_prefix = '1.跨越高速公路模版（参数标注版）V3-1118'
    html_path = Path(f'static/test1/', f'{docx_name_prefix}.html').resolve()
    images_dir = Path(f"app/static/images/", docx_name_prefix).resolve()
    img_dir = "http://120.26.193.92:90/data/draw/"
    img_dict = {"static": images_dir, "draw": img_dir}
    docx_path = Path(f'static/test1/', f'{docx_name_prefix}_{str(uuid.uuid4())}.docx').resolve()

    # 打开并读取HTML文件
    with open(html_path, 'r', encoding='utf-8') as file:
        content = file.read()
        for key, val in data.items():
            content = content.replace('${%s}' % key, val)
    print(images_dir, img_dir)
    html_to_word(docx_path, content, img_dict)

    # 确保目录已更新
    # add_toc_with_libreoffice_final(docx_path)  
