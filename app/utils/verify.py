from importlib.resources import contents
from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor, Cm, Inches
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT, WD_TAB_ALIGNMENT
from docx.oxml.ns import qn
from docx.opc.exceptions import PackageNotFoundError
import platform
import subprocess
import os, json
from docx2pdf import convert
import pymupdf as fitz  # PyMuPDF - this is the correct import


def get_skip_paragraph_indices(doc):
    """返回需要跳过检查的段落索引：图片下一行和表格上一行（兼容各种图片结构）"""
    skip_indices = set()
    picture_indices = set()

    def is_picture_run(run):
        for child in run._element.iter():
            if any(tag in child.tag for tag in ['drawing', 'graphic', 'pict']):
                return True
        return False

    for para_idx, para in enumerate(doc.paragraphs):
        for run in para.runs:
            if is_picture_run(run):
                picture_indices.add(para_idx)
                if para_idx + 1 < len(doc.paragraphs):
                    skip_indices.add(para_idx + 1)
                break
    # 表格上方文字（遍历doc.element.body更准确）
    body_elements = list(doc.element.body)
    for idx, element in enumerate(body_elements):
        if element.tag.endswith('tbl') and idx > 0:
            prev_element = body_elements[idx - 1]
            if prev_element.tag.endswith('p'):
                for para_idx, para in enumerate(doc.paragraphs):
                    if para._element == prev_element:
                        skip_indices.add(para_idx)
                        break
    # print(f"检测到图片段落索引: {sorted(picture_indices)}")
    # print(f"将跳过检查的段落索引: {sorted(skip_indices)}")
    return skip_indices


def check_headings_and_text_format(doc):
    """检查标题和正文格式，返回问题列表，每个问题包含原文片段和描述"""
    styles = {
        'heading1': {'name': '一级标题', 'font_cn': '宋体',
                     'size': Pt(16), 'bold': True, 'color': None},
        'heading2': {'name': '二级标题', 'font_cn': '宋体',
                     'size': Pt(14), 'bold': True, 'color': None},
        'heading3': {'name': '三级标题', 'font_cn': '宋体',
                     'size': Pt(14), 'bold': True, 'color': None},
        'body': {'name': '正文', 'font_cn': '宋体',
                 'size': Pt(14), 'bold': False, 'color': None},
    }
    problems = []
    skip_indices = get_skip_paragraph_indices(doc)
    first_heading_idx = None
    for i, para in enumerate(doc.paragraphs):
        if para.style.name.startswith('Heading 1'):
            first_heading_idx = i
            break
    if first_heading_idx is None:
        return []
    for i, para in enumerate(doc.paragraphs[first_heading_idx:], start=first_heading_idx):
        if i in skip_indices:
            continue
        if not para.text.strip():
            continue
        style_type = None
        if para.style.name.startswith('Heading 1'):
            style_type = 'heading1'
        elif para.style.name.startswith('Heading 2'):
            style_type = 'heading2'
        elif para.style.name.startswith('Heading 3'):
            style_type = 'heading3'
        else:
            style_type = 'body'
        style = styles[style_type]
        # 在 Linux 下同一段落常被拆成多个 runs，逐 run 直接追加会重复。
        # 这里按段落聚合一次性输出每类问题。
        font_mismatch = False
        size_mismatch = None  # 记录一个代表性的实际字号
        bold_missing = False
        bold_unexpected = False
        for run in para.runs:
            font = run.font
            actual_font_cn = get_chinese_font(run)
            if actual_font_cn and actual_font_cn != style['font_cn']:
                font_mismatch = True
            if font.size and abs(font.size.pt - style['size'].pt) > 0.1:
                if size_mismatch is None:
                    size_mismatch = font.size.pt
            if style['bold'] and not font.bold:
                bold_missing = True
            elif not style['bold'] and font.bold:
                bold_unexpected = True
        if font_mismatch:
            problems.append({
                'text': para.text[:30],
                'desc': f"{style['name']}段落 {i + 1} 中文字体应为{style['font_cn']}"
            })
        if size_mismatch is not None:
            problems.append({
                'text': para.text[:30],
                'desc': f"{style['name']}段落 {i + 1} 字号不正确(应为{style['size'].pt}磅)，实际为: {size_mismatch}磅"
            })
        if bold_missing:
            problems.append({
                'text': para.text[:30],
                'desc': f"{style['name']}段落 {i + 1} 应为加粗"
            })
        if bold_unexpected:
            problems.append({
                'text': para.text[:30],
                'desc': f"{style['name']}段落 {i + 1} 不应为加粗"
            })
    return problems


def check_image_captions(doc):
    """检查图片说明格式(图片下一行应为宋体五号加粗，图片通过tag查找)"""
    expected_style = {
        'font_cn': '宋体',
        'font_en': 'Times New Roman',
        'size': Pt(10.5),  # 五号
        'bold': True
    }
    problems = []

    def is_picture_run(run):
        for child in run._element.iter():
            if any(tag in child.tag for tag in ['drawing', 'graphic', 'pict']):
                return True
        return False

    # 查找所有包含图片的段落
    for i, para in enumerate(doc.paragraphs):
        if any(is_picture_run(run) for run in para.runs):
            next_para = doc.paragraphs[i + 1] if i + 1 < len(doc.paragraphs) else None
            if next_para and next_para.text.strip():
                font_mismatch = False
                size_mismatch = None
                bold_missing = False
                for run in next_para.runs:
                    font = run.font
                    actual_font_cn = get_chinese_font(run)
                    if actual_font_cn and actual_font_cn != expected_style['font_cn']:
                        font_mismatch = True
                    if font.size and abs(font.size.pt - expected_style['size'].pt) > 0.1:
                        if size_mismatch is None:
                            size_mismatch = font.size.pt
                    if not font.bold:
                        bold_missing = True
                if font_mismatch:
                    problems.append({
                        'text': f"{next_para.text.strip()}",
                        'desc': f"字体应为宋体"
                    })
                if size_mismatch is not None:
                    problems.append({
                        'text': f"{next_para.text.strip()}",
                        'desc': f"字号应为五号(10.5磅)，实际为: {size_mismatch}"
                    })
                if bold_missing:
                    problems.append({
                        'text': f"{next_para.text.strip()}",
                        'desc': f"应为加粗"
                    })
    return problems


def check_table_formats(doc):
    """检查表格格式，返回问题列表，每个问题包含原文片段和描述"""
    problems = []
    table_caption_style = {
        'font_cn': '宋体',
        'font_en': 'Times New Roman',
        'size': Pt(10.5),  # 五号
        'bold': True
    }
    header_style = {
        'font_cn': '宋体',
        'font_en': 'Times New Roman',
        'size': Pt(12),  # 小四
        'bold': True,
        'alignment': WD_PARAGRAPH_ALIGNMENT.CENTER,
        'bg_color': 'CCFFFF'  # 浅蓝色背景
    }
    cell_style = {
        'font_cn': '宋体',
        'font_en': 'Times New Roman',
        'size': Pt(10.5),  # 五号
        'alignment': WD_PARAGRAPH_ALIGNMENT.CENTER
    }
    table_caption_pairs = []  # (table, caption_para)
    body_elements = list(doc.element.body)
    para_map = {id(p._element): p for p in doc.paragraphs}
    table_map = {id(t._element): t for t in doc.tables}
    prev_para = None
    for el in body_elements:
        if el.tag.endswith('p'):
            prev_para = para_map.get(id(el), None)
        elif el.tag.endswith('tbl'):
            table = table_map.get(id(el), None)
            if table is not None:
                table_caption_pairs.append((table, prev_para))
    for i, (table, prev_para) in enumerate(table_caption_pairs):
        caption = prev_para.text.strip() if prev_para and prev_para.text else ''
        # 检查表格上方文字
        if prev_para and prev_para.text.strip():
            font_mismatch = False
            size_mismatch = None
            bold_missing = False
            for run in prev_para.runs:
                font = run.font
                actual_font_cn = get_chinese_font(run)
                if actual_font_cn and actual_font_cn != table_caption_style['font_cn']:
                    font_mismatch = True
                if font.size and abs(font.size.pt - table_caption_style['size'].pt) > 0.1:
                    if size_mismatch is None:
                        size_mismatch = font.size.pt
                if not font.bold:
                    bold_missing = True
            if font_mismatch:
                problems.append({
                    'text': f"{caption} 上方文字 {prev_para.text.strip()}",
                    'desc': f"字体应为宋体"
                })
            if size_mismatch is not None:
                problems.append({
                    'text': f"{caption} 上方文字 {prev_para.text.strip()}",
                    'desc': f"字号应为五号(10.5磅)，实际为: {size_mismatch}磅"
                })
            if bold_missing:
                problems.append({
                    'text': f"{caption} 上方文字 {prev_para.text.strip()}",
                    'desc': f"应为加粗"
                })
        header_rows = set()
        max_header_rows = min(3, len(table.rows))
        for row_idx in range(max_header_rows):
            row = table.rows[row_idx]
            header_format_count = 0
            total_cells_with_content = 0
            for cell in row.cells:
                if not cell.text.strip():
                    continue
                total_cells_with_content += 1
                header_score = 0
                for para in cell.paragraphs:
                    if not para.text.strip():
                        continue
                    for run in para.runs:
                        font = run.font
                        if font.bold:
                            header_score += 1
                        if font.size and abs(font.size.pt - header_style['size'].pt) <= 0.1:
                            header_score += 1
                    if para.alignment == header_style['alignment']:
                        header_score += 1
                shading = cell._element.tcPr.find(qn('w:shd'))
                if shading is not None and shading.get(qn('w:fill')) == header_style['bg_color']:
                    header_score += 1
                if header_score >= 3:
                    header_format_count += 1
            if total_cells_with_content > 0 and header_format_count >= total_cells_with_content * 0.6:
                header_rows.add(row_idx)
            else:
                break
        if not header_rows and len(table.rows) > 0:
            header_rows.add(0)
        checked_cells = set()
        for row_idx in header_rows:
            row = table.rows[row_idx]
            for col_idx, cell in enumerate(row.cells):
                cell_tc = cell._tc
                cell_id = f"{row_idx}_{col_idx}_{id(cell_tc)}"
                if cell_id in checked_cells:
                    continue
                checked_cells.add(cell_id)
                if not cell.text.strip():
                    continue
                for para in cell.paragraphs:
                    if not para.text.strip():
                        continue
                    font_mismatch = False
                    size_mismatch = None
                    bold_missing = False
                    for run in para.runs:
                        font = run.font
                        actual_font_cn = get_chinese_font(run)
                        if actual_font_cn and actual_font_cn != header_style['font_cn']:
                            font_mismatch = True
                        if font.size and abs(font.size.pt - header_style['size'].pt) > 0.1:
                            if size_mismatch is None:
                                size_mismatch = font.size.pt
                        if not font.bold:
                            bold_missing = True
                    if font_mismatch:
                        problems.append({
                            'text': f"{caption} 第{row_idx + 1}行第{col_idx + 1}列 {para.text.strip()}",
                            'desc': f"中文字体应为宋体"
                        })
                    if size_mismatch is not None:
                        problems.append({
                            'text': f"{caption} 第{row_idx + 1}行第{col_idx + 1}列 {para.text.strip()}",
                            'desc': f"字号应为小四(12磅)，实际为: {size_mismatch}磅"
                        })
                    if not bold_missing:
                        pass
                    else:
                        problems.append({
                            'text': f"{caption} 第{row_idx + 1}行第{col_idx + 1}列 {para.text.strip()}",
                            'desc': f"应为加粗"
                        })
                        # if para.alignment != header_style['alignment']:
                        #     problems.append({
                        #         'text': f"{caption} 第{row_idx+1}行第{col_idx+1}列 {para.text.strip()}",
                        #         'desc': f"应为居中"
                        #     })
                    shading = cell._element.tcPr.find(qn('w:shd'))
                    if shading is None or shading.get(qn('w:fill')) != header_style['bg_color']:
                        problems.append({
                            'text': f"{caption} 第{row_idx + 1}行第{col_idx + 1}列 {para.text.strip()}",
                            'desc': f"背景色应为浅蓝色(CCFFFF)"
                        })
        for row_idx, row in enumerate(table.rows):
            if row_idx in header_rows:
                continue
            for col_idx, cell in enumerate(row.cells):
                cell_tc = cell._tc
                cell_id = f"{row_idx}_{col_idx}_{id(cell_tc)}"
                if cell_id in checked_cells:
                    continue
                is_header_cell = False
                vMerge = cell_tc.tcPr.find(qn('w:vMerge'))
                if vMerge is not None:
                    for check_row_idx in range(row_idx - 1, -1, -1):
                        if check_row_idx in header_rows:
                            if col_idx < len(table.rows[check_row_idx].cells):
                                prev_cell = table.rows[check_row_idx].cells[col_idx]
                                prev_vMerge = prev_cell._tc.tcPr.find(qn('w:vMerge'))
                                if prev_vMerge is not None and prev_vMerge.get(qn('w:val')) == 'restart':
                                    is_header_cell = True
                                    break
                if is_header_cell:
                    checked_cells.add(cell_id)
                    continue
                checked_cells.add(cell_id)
                if not cell.text.strip():
                    continue
                for para in cell.paragraphs:
                    if not para.text.strip():
                        continue
                    font_mismatch = False
                    size_mismatch = None
                    for run in para.runs:
                        font = run.font
                        actual_font_cn = get_chinese_font(run)
                        if actual_font_cn and actual_font_cn != cell_style['font_cn']:
                            font_mismatch = True
                        if font.size and abs(font.size.pt - cell_style['size'].pt) > 0.1:
                            if size_mismatch is None:
                                size_mismatch = font.size.pt
                    if font_mismatch:
                        problems.append({
                            'text': f"{caption} 第{row_idx + 1}行第{col_idx + 1}列 {para.text.strip()}",
                            'desc': f"字体应为宋体"
                        })
                    if size_mismatch is not None:
                        problems.append({
                            'text': f"{caption} 第{row_idx + 1}行第{col_idx + 1}列 {para.text.strip()}",
                            'desc': f"字号应为五号(10.5磅)，实际为: {size_mismatch}磅"
                        })
                    # if para.alignment != cell_style['alignment']:
                    #     problems.append({
                    #         'text': f"{caption} 第{row_idx+1}行第{col_idx+1}列 {para.text.strip()}",
                    #         'desc': f"应为居中"
                    #     })
                grid_span = cell_tc.tcPr.find(qn('w:gridSpan'))
                if grid_span is not None:
                    span = int(grid_span.get(qn('w:val')))
                    for span_col in range(col_idx + 1, col_idx + span):
                        span_cell_id = f"{row_idx}_{span_col}_{id(cell_tc)}"
                        checked_cells.add(span_cell_id)
    return problems


def check_headers_and_footers(doc):
    """检查页眉页脚格式(从第二页开始)"""
    problems = []
    expected_style = {
        'font_cn': '宋体',
        'font_en': 'Times New Roman',
        'size': Pt(10.5),  # 五号
        'alignment': WD_PARAGRAPH_ALIGNMENT.CENTER
    }

    # 检查页眉
    for section in doc.sections[1:]:  # 从第二页开始
        if section.header is not None:
            for para in section.header.paragraphs:
                for run in para.runs:
                    font = run.font

                    # 检查中文字体
                    actual_font_cn = get_chinese_font(run)
                    if actual_font_cn and actual_font_cn != expected_style['font_cn']:
                        problems.append({
                            'text': f"页眉 {para.text.strip()}",
                            'desc': f"字体应为宋体，实际为: {actual_font_cn}"
                        })
                        # contents += f"页眉 ('{para.text[:20]}...') 字体应为宋体，实际为: {actual_font_cn} \n"

                    # 检查字号
                    if font.size and abs(font.size.pt - expected_style['size'].pt) > 0.1:
                        problems.append({
                            'text': f"页眉 {para.text.strip()}",
                            'desc': f"字号应为五号(10.5磅)，实际为: {font.size.pt}磅"
                        })
                        # contents += f"页眉 ('{para.text[:20]}...') 字号应为五号(10.5磅)，实际为: {font.size.pt}磅 \n"

                # 检查对齐方式
                if para.alignment != expected_style['alignment']:
                    if para.text.strip() == "":
                        problems.append({
                            'text': f"页眉 {para.text.strip()}",
                            'desc': f"没有页眉"
                        })
                    # else:
                    #     problems.append({
                    #             'text': f"页眉 {para.text.strip()}",
                    #             'desc': f"应为居中"
                    #         })
                    # contents += f"页眉 ('{para.text[:20]}...') 应为居中 \n"

    # 检查页脚
    for section in doc.sections[1:]:  # 从第二页开始
        if section.footer is not None:
            for para in section.footer.paragraphs:
                for run in para.runs:
                    font = run.font
                    # 检查中文字体
                    actual_font_cn = get_chinese_font(run)
                    if actual_font_cn and actual_font_cn != expected_style['font_cn']:
                        problems.append({
                            'text': f"页脚 {para.text.strip()}",
                            'desc': f"字体应为宋体，实际为: {actual_font_cn}"
                        })
                        # contents += f"页脚 ('{para.text[:20]}...') 字体应为宋体，实际为: {actual_font_cn} \n"

                    # 检查字号
                    if font.size and abs(font.size.pt - expected_style['size'].pt) > 0.1:
                        problems.append({
                            'text': f"页脚 {para.text.strip()}",
                            'desc': f"字号应为五号(10.5磅)，实际为: {font.size.pt}磅"
                        })
                        # contents += f"页脚 ('{para.text[:20]}...') 字号应为五号(10.5磅)，实际为: {font.size.pt}磅 \n"
                if para.text.strip() is None:
                    problems.append({
                        'text': f"页脚 {para.text.strip()}",
                        'desc': f"没有页脚"
                    })
                # 检查对齐方式
                if para.alignment != expected_style['alignment']:
                    if para.text.strip() == "":
                        problems.append({
                            'text': f"页脚 {para.text.strip()}",
                            'desc': f"没有页脚"
                        })
                    # else:
                    #     problems.append({
                    #             'text': f"页脚 {para.text.strip()}",
                    #             'desc': f"应为居中"
                    #         })
                    # contents += f"页脚 ('{para.text[:20]}...') 应为居中 \n"
    return problems


def check_page_margins(doc):
    """检查页面边距"""
    problems = []
    expected_margins = {
        'top': Cm(2),
        'bottom': Cm(3),
        'left': Cm(2.8),
        'right': Cm(2.6)
    }
    section = doc.sections
    # for i, section in enumerate():
    actual_margins = {
        'top': section[-1].top_margin,
        'bottom': section[-1].bottom_margin,
        'left': section[-1].left_margin,
        'right': section[-1].right_margin
    }
    for side, expected in expected_margins.items():
        actual = actual_margins[side]
        if abs(actual.cm - expected.cm) > 0.1:
            problems.append({
                'text': f"页面边距 {side}",
                'desc': f"应为{expected.cm}cm，实际为{actual.cm}cm"
            })
    return problems


def get_chinese_font(run):
    """获取中文字体"""
    rPr = run._element.rPr
    if rPr is None:
        return None

    rFonts = rPr.rFonts
    if rFonts is None:
        return None

    return rFonts.attrib.get(qn('w:eastAsia'), None)


def check_toc_format(doc):
    """
    检查目录内容格式：
    - 只检查目录段落下方、连续的带有页码制表符的段落
    - 一级目录：宋体四号加粗
    - 二级目录：宋体四号，缩进两个全角字符
    - 页码格式：右侧页码，前有虚线
    """
    # 找到"目录"段落
    toc_idx = None
    for i, para in enumerate(doc.paragraphs):
        if '目  录' in para.text:
            toc_idx = i
            break
    if toc_idx is None:
        print("未找到'目录'段落，跳过目录内容检查")
        return
    # 只检查目录段落下方，连续的带有\t的段落
    for i in range(toc_idx + 1, len(doc.paragraphs)):
        para = doc.paragraphs[i]
        text = para.text.strip()
        if not text:
            break  # 空行视为目录结束
        if '\t' not in text:
            break  # 不带页码制表符的段落视为目录结束
        title_part, page_part = text.rsplit('\t', 1)
        # 优先用段落缩进判断目录级别
        indent = para.paragraph_format.first_line_indent
        left_indent = para.paragraph_format.left_indent
        is_level2 = False
        if indent and indent.pt >= 14:  # 约等于一个汉字宽度
            is_level2 = True
        elif left_indent and left_indent.pt >= 14:
            is_level2 = True
        elif title_part.startswith('　　') or title_part.startswith('  '):
            is_level2 = True
        # 目录样式检查
        for run in para.runs:
            font = run.font
            actual_font_cn = get_chinese_font(run)
            # 一级目录：宋体四号加粗
            if not is_level2:
                if actual_font_cn and actual_font_cn != '宋体':
                    print(f"目录一级 ('{text[:20]}...') 中文字体不是宋体，实际为: {actual_font_cn}")
                if font.size and abs(font.size.pt - 14) > 0.1:
                    print(f"目录一级 ('{text[:20]}...') 字号不是四号(14磅)，实际为: {font.size.pt}磅")
                if not font.bold:
                    print(f"目录一级 ('{text[:20]}...') 应为加粗")
            # 二级目录：宋体四号，缩进两个全角字符
            else:
                if actual_font_cn and actual_font_cn != '宋体':
                    print(f"目录二级 ('{text[:20]}...') 中文字体不是宋体，实际为: {actual_font_cn}")
                if font.size and abs(font.size.pt - 14) > 0.1:
                    print(f"目录二级 ('{text[:20]}...') 字号不是四号(14磅)，实际为: {font.size.pt}磅")
                if font.bold:
                    print(f"目录二级 ('{text[:20]}...') 不应为加粗")
                # 缩进辅助提示
                if not (title_part.startswith('　　') or title_part.startswith('  ') or (indent and indent.pt >= 14) or (
                        left_indent and left_indent.pt >= 14)):
                    print(f"目录二级 ('{text[:20]}...') 建议缩进两个全角字符或设置段落缩进")
        # 检查页码部分是否为数字
        if not page_part.strip().isdigit():
            print(f"目录第{i + 1}段 ('{text[:20]}...') 页码格式异常，应为数字，实际为: {page_part.strip()}")


def word_to_pdf(input_path, output_path):
    """
    将Word文档转换为PDF
    :param input_path: Word文件路径
    :param output_path: PDF输出路径
    """
    try:
        pf = platform.system()
        if "Windows" in pf:
            # 使用更稳定的方法进行转换
            try:
                # 方法1: 尝试使用 docx2pdf
                convert(input_path, output_path)
            except Exception as e:
                print(f"docx2pdf 转换失败，尝试备用方法: {e}")
                # 方法2: 使用 win32com 直接操作 Word
                try:
                    import win32com.client
                    import pythoncom
                    import time

                    # 在当前线程初始化COM，避免“尚未调用 CoInitialize”错误
                    pythoncom.CoInitialize()
                    # 创建 Word 应用程序对象
                    word = win32com.client.Dispatch("Word.Application")
                    word.Visible = False
                    word.DisplayAlerts = False

                    try:
                        # 打开文档
                        doc = word.Documents.Open(str(input_path))

                        # 转换为 PDF
                        doc.SaveAs(str(output_path), FileFormat=17)  # 17 = PDF format

                        # 关闭文档
                        doc.Close()

                    except Exception as inner_e:
                        print(f"Word COM 转换失败: {inner_e}")
                        raise
                    finally:
                        # 确保 Word 应用程序被正确关闭
                        try:
                            word.Quit()
                        except:
                            pass
                        # 强制释放 COM 对象
                        try:
                            del word
                        except:
                            pass
                        # 反初始化当前线程的COM
                        try:
                            pythoncom.CoUninitialize()
                        except:
                            pass
                        # 给系统一些时间来清理
                        time.sleep(1)

                except ImportError:
                    print("win32com 不可用，尝试使用 LibreOffice")
                    # 方法3: 尝试使用 LibreOffice (如果安装了)
                    try:
                        cmd = [
                            'soffice',
                            '--headless',
                            '--convert-to', 'pdf',
                            '--outdir', os.path.dirname(output_path),
                            str(input_path)
                        ]
                        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                        # LibreOffice 输出文件名可能不同，需要重命名
                        libreoffice_output = str(input_path).replace('.docx', '.pdf')
                        if os.path.exists(libreoffice_output) and libreoffice_output != output_path:
                            os.rename(libreoffice_output, output_path)
                    except (subprocess.CalledProcessError, FileNotFoundError):
                        raise RuntimeError("所有转换方法都失败了，请确保安装了 Microsoft Word 或 LibreOffice")

        elif "Linux" in pf:
            try:
                output_dir = os.path.dirname(output_path)
                cmd = [
                    'libreoffice',
                    '--headless',
                    '--convert-to', 'pdf:writer_pdf_Export',
                    '--outdir', output_dir,
                    input_path
                ]
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except subprocess.CalledProcessError as e:
                raise RuntimeError(f"LibreOffice 转换失败: {str(e)}")

    except Exception as e:
        print(f"Word转PDF失败: {e}")
        raise


def find_page_numbers(pdf_path, headings):
    """
    在PDF中查找标题或内容对应的页码，查找时去除空格和换行，提升匹配率
    :param pdf_path: PDF文件路径
    :param headings: 标题或内容列表 [(0, text), ...]
    :return: 带页码的标题列表，每个元素是(级别, 文本, 页码)的元组
    """
    try:
        doc = fitz.Document(pdf_path)
        headings_with_pages = []
        for level, text in headings:
            found = False
            # 尝试多种匹配策略
            search_variants = []

            # 原始文本
            search_variants.append(text)

            # 去除空格和换行
            text_clean = text.replace(' ', '').replace('\n', '')
            search_variants.append(text_clean)

            # 对于表格标题，尝试提取关键部分
            if '表' in text and ('-' in text or '：' in text):
                # 提取表格编号和名称
                if ' ' in text:
                    parts = text.split(' ', 1)
                    if len(parts) > 1:
                        search_variants.append(parts[0])  # 表格编号
                        search_variants.append(parts[1])  # 表格名称
                        # 组合编号和名称（去除空格）
                        search_variants.append(parts[0] + parts[1])

            # 在每一页中搜索
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                page_text = page.get_text()
                page_text_clean = page_text.replace(' ', '').replace('\n', '')

                # 尝试所有搜索变体
                for variant in search_variants:
                    if variant in page_text or variant in page_text_clean:
                        headings_with_pages.append((level, text, page_num + 1))
                        found = True
                        break

                if found:
                    break

            if not found:
                headings_with_pages.append((level, text, -1))

        doc.close()
        # 删除生成的PDF文件
        if os.path.exists(pdf_path):
            os.remove(pdf_path)
            print(f"已删除PDF文件: {pdf_path}")
        return headings_with_pages
    except Exception as e:
        print(f"查找页码失败: {e}")
        raise


def check_document_format_with_page(doc_path):
    """
    检查Word文档格式，输出带页码的问题列表
    """
    doc = Document(doc_path)
    all_problems = []
    all_problems += check_headings_and_text_format(doc)
    # 其它检查函数可仿照上面，返回问题列表并加入all_problems
    all_problems += check_image_captions(doc)
    all_problems += check_table_formats(doc)
    all_problems += check_headers_and_footers(doc)
    all_problems += check_page_margins(doc)

    # print(all_problems)
    # 1. Word转PDF
    pdf_path = str(doc_path).replace('.docx', '.pdf')
    text2page = {}

    try:
        word_to_pdf(str(doc_path), pdf_path)
        # 2. 批量查找页码
        # 改进：提取更有意义的搜索文本
        unique_texts = []
        for p in all_problems:
            if p['text'].strip():
                # 对于表格问题，提取表格标题
                if "第" in p['text'] and "行第" in p['text'] and "列" in p['text']:
                    # 表格格式：提取表格标题部分
                    parts = p['text'].split(" 第")
                    if len(parts) > 1:
                        table_title = parts[0].strip()
                        unique_texts.append(table_title)
                else:
                    # 其他格式：如果文本包含空格，取第二部分；否则使用整个文本
                    text_parts = p['text'].split(" ", 1)
                    if len(text_parts) > 1:
                        unique_texts.append(text_parts[1])
                    else:
                        unique_texts.append(text_parts[0])

        unique_texts = list(set(unique_texts))  # 去重
        if unique_texts:
            # print(unique_texts)
            # find_page_numbers参数格式[(0, text), ...]
            page_results = find_page_numbers(pdf_path, [(0, t) for t in unique_texts])
            # print(page_results)
            for _, text, page in page_results:
                text2page[text] = page
    except Exception as e:
        print(f"PDF转换或页码查找失败: {e}")
        print("将返回不带页码的格式检查结果")
        # 如果PDF转换失败，仍然返回格式检查结果，但所有页码都设为-1

    # 3. 输出带页码的结果
    result_dict = {}
    for p in all_problems:
        # 改进：提取更有意义的搜索文本
        if "第" in p['text'] and "行第" in p['text'] and "列" in p['text']:
            # 表格格式：提取表格标题部分
            parts = p['text'].split(" 第")
            if len(parts) > 1:
                search_text = parts[0].strip()
            else:
                search_text = p['text']
        else:
            # 其他格式：如果文本包含空格，取第二部分；否则使用整个文本
            text_parts = p['text'].split(" ", 1)
            if len(text_parts) > 1:
                search_text = text_parts[1]
                if search_text:
                    search_text = search_text.split(" ")[0]
            else:
                search_text = text_parts[0]

        page = text2page.get(search_text, -1)
        page_key = f"page_{page}" if page > 0 else "page_-1"
        # print(p['text'])
        err_type = "格式错误"
        suggest = p['desc']
        item = {
            "content": p['text'],
            "type": err_type,
            "suggestDeal": suggest
        }
        if page_key not in result_dict:
            result_dict[page_key] = []
        result_dict[page_key].append(item)
        # result += f"第{page}页：{p['desc']}（内容片段：{p['text']}）\n"
    return json.dumps(result_dict, ensure_ascii=False, indent=2)
    # return result


if __name__ == "__main__":
    docx_name_prefix = '1.跨越运行输电线路施工方案模板（标注版）-20250901_384922fe-ccb9-441e-b535-d18de28010cf'
    # docx_name_prefix = '高速公路专项施工方案'
    docx_path = Path(f'static/test1/', f'{docx_name_prefix}.docx').resolve()
    result = check_document_format_with_page(docx_path)
    print(result)