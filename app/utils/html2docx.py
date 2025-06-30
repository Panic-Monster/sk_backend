import os
from pathlib import Path
import uuid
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
from io import BytesIO
from docx.opc.exceptions import PackageNotFoundError
import comtypes.client
import fitz  # PyMuPDF
from docx.text.paragraph import Paragraph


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
                    # paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER  # 居中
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
                    [new_paragraph := paragraph.insert_paragraph_before() for _ in range(13)]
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
                #     run.font.name = "SimSun"
                #     run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                #     run.font.size = Pt(10.5)  # 5号字
                #     run.font.bold = True
                #     # 保持原有的对齐方式
                #     text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                else:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    # set_font_style(run, level=None)

                if "审批页" in text or "目  录" in text or "目录" in text:
                    new_paragraph = paragraph.insert_paragraph_before()
                    new_paragraph.add_run().add_break(WD_BREAK.PAGE)
                    run.add_break(WD_BREAK.LINE)
                if "目  录" in text or "目录" in text or "审批页" in text:
                    run.font.name = "SimSun"
                    run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(16)  # 小二
                    run.font.bold = True  # 不加粗
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER  # 居中
                    # run.add_break(WD_BREAK.LINE)
                    # paragraph.add_run().add_break(WD_BREAK.LINE)
            elif tag.name == 'div':
                # 获取段落字体设置
                # font_name = '宋体'
                # font_size = Pt(12)
                # # 创建新段落
                # paragraph = doc.add_paragraph()
                # 设置段落格式 - 使用制表位实现点状填充
                tab_stop = paragraph.paragraph_format.tab_stops.add_tab_stop(
                    doc.sections[0].page_width - doc.sections[0].right_margin - Pt(50),  # 右侧留50磅空白
                    alignment=WD_TAB_ALIGNMENT.RIGHT,
                    leader=WD_TAB_LEADER.DOTS
                )

                # 分割文本（假设最后一个单词是页码）
                words = text.split()
                if len(words) > 1:
                    title_part = "".join(words[0])
                    page_part = words[-1]
                else:
                    title_part = text
                    page_part = ""

                # 添加内容到段落
                run = paragraph.add_run(title_part)
                run.font.name = "SimSun"
                run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                # 添加制表符和页码
                if page_part:
                    run = paragraph.add_run("\t" + page_part)  # 制表符触发点状填充
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

                # 设置特殊格式
                if text.count('.') == 1 or "：" in text:
                    for run in paragraph.runs:
                        run.bold = True
                        run.font.size = Pt(14)
                elif text.count('.') == 2:
                    for run in paragraph.runs:
                        run.font.size = Pt(13)
                    paragraph.paragraph_format.left_indent = Inches(0.2)
                else:
                    for run in paragraph.runs:
                        run.font.size = Pt(12)
                    paragraph.paragraph_format.left_indent = Inches(0.4)

                # 检查是否是最后一个div标签
                next_tag = tag.find_next_sibling()
                if next_tag is None or next_tag.name != 'div':
                    # 添加分页符
                    paragraph.add_run().add_break(WD_BREAK.PAGE)
                    # 添加分节符
                    # doc.add_section(WD_SECTION_START.NEW_PAGE)
                # if "附录" in text:
                #     paragraph.add_run().add_break(WD_BREAK.LINE)
                #     # 添加一个分节符
                #     doc.add_section()
                # run = paragraph.add_run("".join(text.split(" ")[:-1]) + "."*30 + text.split(" ")[-1])
                # continue
        # elif tag.name == 'h1':
        #     run = paragraph.add_run(text)
        #     text = tag.get_text().strip()
        #     if "编制说明" in text:
        #         # new_paragraph = .insert_paragraph_before()
        #         paragraph.add_run().add_break(WD_BREAK.PAGE)
        # run.add_break(WD_BREAK.LINE)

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
        elif tag.name == 'table':
            # 查找表格上方的段落并设置样式
            if len(doc.paragraphs) > 0:
                prev_paragraph = doc.paragraphs[-1]
                for run in prev_paragraph.runs:
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(10.5)  # 5号字
                    run.font.bold = True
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

            # 设置表头样式 - 只设置第一行
            for cell in table.rows[0].cells:
                tcPr = cell._element.tcPr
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
                        'is_number': is_number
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
            tblPr.append(OxmlElement('w:tblStyleRowBandSize'))
            tblPr.append(OxmlElement('w:tblStyleColBandSize'))
            tblpPr = OxmlElement('w:tblpPr')
            tblpPr.set(qn('w:vertAnchor'), 'text')
            tblpPr.set(qn('w:horzAnchor'), 'margin')
            tblpPr.set(qn('w:tblpXSpec'), 'center')
            tblpPr.set(qn('w:tblpYSpec'), 'top')
            tblpPr.set(qn('w:tblpX'), '0')
            tblpPr.set(qn('w:tblpY'), '0')
            tblPr.append(tblpPr)
            # 设置表格行不分页
            for row in table.rows:
                tr = row._tr
                trPr = tr.get_or_add_trPr()
                cantSplit = OxmlElement('w:cantSplit')
                trPr.append(cantSplit)
                tblHeader = OxmlElement('w:tblHeader')
                trPr.append(tblHeader)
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

                for paragraph in cell.paragraphs:
                    pf = paragraph.paragraph_format
                    pf.left_indent = Pt(0)
                    pf.first_line_indent = Pt(0)
                    pf.space_before = Pt(0)
                    pf.space_after = Pt(0)

                    # 设置固定行高为12磅
                    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
                    pf.line_spacing = Pt(12)

                    pf.keep_together = True
                    pf.keep_with_next = True
                    pf.widow_control = True

                    if data['is_header']:
                        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                        # 设置表头背景色为浅蓝色 - 只对第一行设置
                        if data['row'] == 0:
                            shd = OxmlElement('w:shd')
                            shd.set(qn('w:fill'), 'CCFFFF')  # RGB: 204,255,255
                            tcPr = cell._element.tcPr
                            tcPr.append(shd)
                    elif data['is_number']:
                        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
                    else:
                        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT

                    for run in paragraph.runs:
                        if data['is_header']:
                            # 表头样式：方正仿宋_GBK、小四(12磅)、加粗、居中
                            run.font.name = 'SimSun'
                            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            # run.font.name = 'FZFangSong-Z02'
                            # run._element.rPr.rFonts.set(qn('w:eastAsia'), '方正仿宋_GBK')
                            run.font.size = Pt(12)  # 小四
                            run.font.bold = True
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                        else:
                            # 内容样式：方正仿宋_GBK、五号(10.5磅)、不加粗、左对齐
                            run.font.name = 'SimSun'
                            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            # run.font.name = 'FZFangSong-Z02'
                            # run._element.rPr.rFonts.set(qn('w:eastAsia'), '方正仿宋_GBK')
                            run.font.size = Pt(10.5)  # 五号
                            run.font.bold = False
                            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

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
    if doc.paragraphs and not doc.paragraphs[-1].text.strip():
        doc.paragraphs[-1]._element.getparent().remove(doc.paragraphs[-1]._element)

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
    first_section = sections[0]  # 前4页
    second_section = sections[-1]  # 第5页及之后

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
    instrText.text = 'SECTIONPAGES'  # 使用SECTIONPAGES计算当前节的页数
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


def word_to_pdf(input_path, output_path):
    """
    将Word文档转换为PDF
    :param input_path: Word文件路径
    :param output_path: PDF输出路径
    """
    try:
        # 初始化COM对象
        word = comtypes.client.CreateObject('Word.Application')
        word.Visible = False

        # 打开Word文档
        doc = word.Documents.Open(input_path)

        # 保存为PDF
        doc.SaveAs(output_path, FileFormat=17)  # 17代表PDF格式

        # 关闭文档和Word应用
        doc.Close()
        word.Quit()
    except Exception as e:
        print(f"Word转PDF失败: {e}")
        raise


def extract_headings_from_docx(docx_path):
    """
    从Word文档中提取一二级标题，先删除目录内容
    :param docx_path: Word文件路径
    :return: 标题列表，每个标题是(级别, 文本)的元组
    """
    try:
        doc = Document(docx_path)
        headings = []
        paragraphs = doc.paragraphs
        # 提取一二级标题
        for paragraph in paragraphs:
            if paragraph.style.name.startswith('Heading'):
                level = int(paragraph.style.name.split()[-1])
                if level <= 2:  # 只提取一级和二级标题
                    headings.append((level, paragraph.text))
        return headings
    except PackageNotFoundError:
        print("无法打开Word文档，请检查路径是否正确")
        raise
    except Exception as e:
        print(f"提取标题失败: {e}")
        raise


def find_page_numbers(pdf_path, headings):
    """
    在PDF中查找标题对应的页码
    :param pdf_path: PDF文件路径
    :param headings: 标题列表
    :return: 带页码的标题列表，每个元素是(级别, 文本, 页码)的元组
    """
    try:
        doc = fitz.open(pdf_path)
        headings_with_pages = []

        for level, text in headings:
            found = False
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                if text in page.get_text():
                    headings_with_pages.append((level, text, page_num + 1))  # 页码从1开始
                    found = True
                    break

            if not found:
                headings_with_pages.append((level, text, -1))  # 未找到标记为-1

        doc.close()
        return headings_with_pages
    except Exception as e:
        print(f"查找页码失败: {e}")
        raise


def save_headings_to_file(headings_with_pages, output_file):
    """
    将标题和页码保存到文件
    :param headings_with_pages: 带页码的标题列表
    :param output_file: 输出文件路径
    """
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            for level, text, page in headings_with_pages:
                indent = '\t' * (level - 1)
                f.write(f"{indent}{text} (第{page}页)\n")
        print(f"标题和页码已保存到: {output_file}")
    except Exception as e:
        print(f"保存文件失败: {e}")
        raise


def insert_paragraph_after(paragraph, text=None, style=None):
    new_p = OxmlElement("w:p")
    paragraph._element.addnext(new_p)
    new_para = Paragraph(new_p, paragraph._parent)
    if text:
        new_para.add_run(text)
    if style is not None:
        new_para.style = style
    return new_para


def insert_headings_to_docx(docx_path, headings_with_pages):
    """
    将标题和页码插入到Word文档目录段落下方，并在后面加分页符
    :param docx_path: Word文件路径
    :param headings_with_pages: [(level, text, page), ...]
    """
    doc = Document(docx_path)
    # 找到"目录"段落
    len_headings = len(headings_with_pages)
    offset = len_headings / 23
    offset = int(str(offset).split(".")[0]) + 1
    insert_idx = None
    for i, p in enumerate(doc.paragraphs):
        if '目录' in p.text or "目  录" in p.text:
            insert_idx = i
            break
    if insert_idx is None:
        print('未找到"目录"段落，未插入目录内容')
        return
    current_para = doc.paragraphs[insert_idx]
    for level, text, page in headings_with_pages:
        para = insert_paragraph_after(current_para)
        # 设置右对齐制表位，带虚线
        tab_stops = para.paragraph_format.tab_stops
        tab_stops.add_tab_stop(Inches(6.0), alignment=WD_TAB_ALIGNMENT.RIGHT, leader=WD_TAB_LEADER.DOTS)
        # 设置行间距为28磅
        para.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        para.paragraph_format.line_spacing = Pt(28)

        # 设置样式
        indent = ''
        if level == 2:
            indent = '　　'  # 两个全角空格
        run = para.add_run(indent + text + '\t' + str(page + offset))
        run.font.name = "宋体"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        if level == 1:
            run.font.size = Pt(14)
            run.bold = True
        elif level == 2:
            run.font.size = Pt(13)
            run.bold = False

        current_para = para
    current_para.add_run().add_break(WD_BREAK.PAGE)
    doc.save(docx_path)


def main(docx_path, output_dir=None):
    """
    主函数
    :param docx_path: Word文件路径
    :param output_dir: 输出目录(可选)
    """
    try:
        # 设置输出目录
        if output_dir is None:
            output_dir = os.path.dirname(docx_path)

        # 生成输出文件路径
        base_name = os.path.splitext(os.path.basename(docx_path))[0]
        pdf_path = os.path.join(output_dir, f"{base_name}.pdf")
        # headings_file = os.path.join(output_dir, f"{base_name}_headings.txt")

        # 执行转换和处理
        print("正在将Word转换为PDF...")
        word_to_pdf(docx_path, pdf_path)

        print("正在提取标题...")
        headings = extract_headings_from_docx(docx_path)

        print("正在查找标题对应的页码...")
        headings_with_pages = find_page_numbers(pdf_path, headings)

        # print("正在保存结果...")
        # save_headings_to_file(headings_with_pages, headings_file)

        print("正在插入目录内容到Word...")
        insert_headings_to_docx(docx_path, headings_with_pages)

        print("处理完成!")
        # 删除生成的PDF文件
        if os.path.exists(pdf_path):
            os.remove(pdf_path)
            print(f"已删除PDF文件: {pdf_path}")
    except Exception as e:
        print(f"处理过程中出错: {e}")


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
    docx_name_prefix = '跨高速617'
    html_path = Path('static/test1/', f'{docx_name_prefix}.html').resolve()
    images_dir = Path('static/test1/images').resolve()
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
    output_directory = None  # 设置为None则使用Word文件所在目录
    main(docx_path, output_directory)