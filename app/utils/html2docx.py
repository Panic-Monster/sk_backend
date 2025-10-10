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
from bs4 import BeautifulSoup
from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor, Twips
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT, WD_LINE_SPACING, WD_BREAK, WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml.shared import OxmlElement
from docx.enum.section import WD_SECTION_START, WD_ORIENT
from docx.oxml.ns import qn
import requests
from io import BytesIO
from docx.opc.exceptions import PackageNotFoundError
import platform

# 全局变量用于跟踪需要特殊处理的表格
risk_tables_info = []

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

def insert_image_to_paragraph(paragraph, img_path, max_width, is_first_image=False):
    """将图片插入到指定段落中，并设置合适的尺寸"""
    try:
        # 导入所需模块
        from PIL import Image
        from io import BytesIO
        from docx.shared import Inches
        import requests  # 用于下载远程图片
        
        # 设定最小尺寸阈值（英寸），可根据需求调整
        MIN_WIDTH = Inches(2.0)   # 最小宽度
        MIN_HEIGHT = Inches(1.5)  # 最小高度
        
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
        
        # 计算图片原始尺寸（直接得到英寸数值）
        orig_width_in = img.width / 62  # float类型
        orig_height_in = img.height / 62  # float类型
        
        # 处理max_width的类型兼容（可能是int/float或Length对象）
        if hasattr(max_width, 'inches'):
            max_width_in = max_width.inches  # 如果是Length对象，取其英寸值
        else:
            max_width_in = float(max_width)  # 如果是int/float，直接转换为float
        
        # 计算缩小比例
        width_ratio = max_width_in / orig_width_in
        # 处理高度限制（确保使用数值计算）
        max_height_in = Inches(6).inches * 0.6  # 转换为数值
        height_ratio = max_height_in / orig_height_in
        scale_ratio = min(width_ratio, height_ratio)
        
        # 计算放大比例
        min_width_ratio = MIN_WIDTH.inches / orig_width_in
        min_height_ratio = MIN_HEIGHT.inches / orig_height_in
        min_scale_ratio = max(min_width_ratio, min_height_ratio)
        
        # 最终缩放比例
        final_scale_ratio = max(scale_ratio, min_scale_ratio)
        
        # 新增逻辑：如果缩放比例超过0.6，固定为0.55
        if final_scale_ratio > 0.6:
            final_scale_ratio = 0.55
        
        # 首张图片特殊处理
        if is_first_image:
            final_scale_ratio = final_scale_ratio / 2
        
        # 计算最终尺寸（转换回Length对象）
        final_width = Inches(orig_width_in * final_scale_ratio)
        final_height = Inches(orig_height_in * final_scale_ratio)
        
        # 插入图片
        run = paragraph.add_run()
        if img_path.startswith('http'):
            img_byte_arr = BytesIO()
            img.save(img_byte_arr, format=img.format)
            img_byte_arr.seek(0)
            run.add_picture(img_byte_arr, width=final_width)
        else:
            run.add_picture(img_path, width=final_width)
        
        # 输出处理信息
        print(f"图片处理完成 - 原始尺寸: {orig_width_in:.2f}x{orig_height_in:.2f}英寸, "
              f"缩放比例: {final_scale_ratio:.2f}, "
              f"最终尺寸: {final_width.inches:.2f}x{final_height.inches:.2f}英寸")
        return True
    except Exception as e:
        print(f"图片插入失败: {e}")
        return False

def html_to_word(out_path, file_content, img_dict):
    """将HTML内容转换为Word文档（图片上下环绕+首行缩进28磅）"""
    global risk_tables_info
    risk_tables_info = []  # 重置全局变量
    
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
    table_counter = 0  # 添加表格计数器，用于识别第一个表格
    processed_tables = set()  # 用于记录已处理的表格说明段落
    # 保存原始页面设置，用于恢复
    original_orientation = None
    original_page_width = None
    original_page_height = None
    
    for tag in soup.find_all():
      # 新增：处理图片容器（并排显示的图片）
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
            for i, item in enumerate(image_items):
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
                cell = table.cell(0, i)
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
            para.paragraph_format.space_before = Pt(6)
            para.paragraph_format.space_after = Pt(6)
            
            # 处理完图片容器后继续处理其他标签
            continue

        # 跳过已处理的图片
        if tag.name == 'img' and tag.get('processed') == 'true':
            continue
            
        # 以下是原有的其他内容处理逻辑...
        if tag.name == 'title':
            doc_title_name = tag.text.strip()
            continue

        # 处理段落（p、div等非表格/标题内容）
        if tag.name in ['p', 'div'] and not tag.find('img'):
            # 检查是否已被作为图片说明处理过
            if tag in processed_captions:
                continue
            # 检查是否已被作为图片说明处理过
            if tag in processed_tables:
                continue
            text = tag.get_text().strip()
            if text:
                last_text = text  # 记录上一个非空文本段落内容
            if not text:
                continue  # 跳过空内容
            paragraph = doc.add_paragraph()
            set_fixed_line_spacing(paragraph)
            # 检查是否是标题后的第一个段落
            if len(doc.paragraphs) > 1 and doc.paragraphs[-2].style.name.startswith("Heading"):
                paragraph.paragraph_format.space_before = Pt(0)
            if tag.name == 'p':
                p_counter += 1  # 每次遇到p标签计数器加1
                # 如果是第一个p标签且尚未处理
                if not first_p_processed:
                    [new_paragraph := paragraph.insert_paragraph_before() for _ in range(2)]
                    run = paragraph.add_run(text)
                    # 设置第一个p标签的特殊样式
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)  # 二号字对应22磅
                    run.font.bold = False   # 不加粗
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
                    run.font.bold = True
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
                    run.font.size = Pt(18)  # 二号字对应22磅
                    run.font.bold = False   # 不加粗
                    [new_paragraph := paragraph.insert_paragraph_before() for _ in range(10)]
                elif p_counter == 5:
                    run = paragraph.add_run(text)
                    set_font_style(run, level=None)
                    text_alignment_normal(tag.get('style', '').split(";"), paragraph)
                    run.font.name = "SimSun"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(18)  # 二号字对应22磅
                    run.font.bold = False   # 不加粗
                    # 添加连续分节符
                    section = doc.add_section(WD_SECTION_START.CONTINUOUS)
                elif "日期" in text and "年" in text and "月" in text:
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
                    pgMar.set(qn("w:left"), "720")   # 1英寸左边距
                    pgMar.set(qn("w:right"), "720")  # 1英寸右边距
                    sectPr.append(pgMar)

                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER  # 居中
                    [new_paragraph := paragraph.insert_paragraph_before() for _ in range(3)]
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
                    run.font.bold = True   # 不加粗
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER  # 居中
                    # 插入唯一标识的空段落，便于后续插入分页符
                    toc_break_paragraph = doc.add_paragraph("__TOC_BREAK__")
            
        # 处理图片（div下有img）
        elif (tag.name == 'div' or tag.name == 'p') and tag.find('img'):
            # 检查是否是图片容器内的图片（已处理）
            if tag.find_parent('div', class_='image-container'):
                continue
                
            img_tag = tag.find('img')
            # 检查是否已处理
            if img_tag.get('processed') == 'true':
                continue
                
            src_url = img_tag.get("src")
            PAGE_MAX_WIDTH = Cm(14.5)
            PAGE_MAX_HEIGHT = Cm(22.5)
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
            paragraph_format = paragraph.paragraph_format
            paragraph_format.keep_together = True
            paragraph_format.keep_with_next = True
            paragraph_format.page_break_before = False
            paragraph_format.widow_control = True
            img_path = ""
            for key,value in img_dict.items():
                if key in src_url:
                    img_path = os.path.join(value,src_url.split("/")[-1])
            print("图片地址：",img_path)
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
            risk_caption_paragraph = None
            risk_caption_text = ""
            
            # 查找表格前面的标题
            prev_tag = tag.find_previous_sibling()
            if prev_tag and prev_tag.name in ['p', 'div']:
                prev_text = prev_tag.get_text().strip()
                if "风险识别" in prev_text and prev_text.startswith('表'):
                    is_risk_table = True
                    risk_caption_text = prev_text
                    risk_caption_paragraph = prev_tag
                    processed_tables.add(prev_tag)
            
            # 如果前面没有找到，检查后面的标题
            if not is_risk_table:
                next_tag = tag.find_next_sibling()
                if next_tag and next_tag.name in ['p', 'div']:
                    next_text = next_tag.get_text().strip()
                    if "风险识别" in next_text and next_text.startswith('表'):
                        is_risk_table = True
                        risk_caption_text = next_text
            
            # 处理风险识别表的页面设置
            original_section = None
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
                risk_section.left_margin = Cm(2)
                risk_section.right_margin = Cm(2)
                risk_section.top_margin = Cm(2)
                risk_section.bottom_margin = Cm(2)
                
                # 如果有标题段落，重新添加到新节
                if risk_caption_paragraph:
                    # 创建标题段落
                    caption_para = doc.add_paragraph()
                    caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    # run = caption_para.add_run(risk_caption_text)
                    run.font.name = 'SimSun'
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    run.font.size = Pt(10.5)
            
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
            section = doc.sections[-1]
            PAGE_WIDTH = int(section.page_width - section.left_margin - section.right_margin)
            MAX_COLUMN_WIDTH = int(PAGE_WIDTH * 0.3)
            MIN_COLUMN_WIDTH = int(Pt(36))
            AVG_CHAR_WIDTH = int(Pt(6))

            # 初始化列宽和内容分析数据
            col_widths = [MIN_COLUMN_WIDTH] * num_cols
            col_content_types = ['text'] * num_cols
            col_max_lines = [1] * num_cols

            # 第一遍：分析表格内容和结构
            occupied = [[False]*num_cols for _ in range(num_rows)]
            cell_data = []
            
            # 风险识别表的预控措施列索引
            risk_prevention_col_index = -1
            
            for row_idx, row in enumerate(rows):
                col_idx = 0
                for cell in row.find_all(['td', 'th']):
                    while col_idx < num_cols and occupied[row_idx][col_idx]:
                        col_idx += 1
                    if col_idx >= num_cols:
                        break

                    colspan = min(int(cell.get('colspan', 1)), num_cols-col_idx)
                    rowspan = min(int(cell.get('rowspan', 1)), num_rows-row_idx)
                    
                    for r in range(row_idx, row_idx+rowspan):
                        for c in range(col_idx, col_idx+colspan):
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
                    
                    for c in range(col_idx, col_idx+colspan):
                        if is_number:
                            if col_content_types[c] == 'text':
                                col_content_types[c] = 'mixed'
                        else:
                            if col_content_types[c] == 'number':
                                col_content_types[c] = 'mixed'
                    
                    for c in range(col_idx, col_idx+colspan):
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
                        'is_empty': len(cell_text.strip()) == 0
                    })
                    
                    # 对于风险识别表，查找"预控措施"列
                    if is_risk_table and row_idx == 0 and "预控措施" in cell_text:
                        risk_prevention_col_index = col_idx
                        # print(f"风险识别表中找到'预控措施'列，索引为: {risk_prevention_col_index}")
                    
                    col_idx += colspan
            
            # 统计每列最大内容长度（含表头和内容）
            col_max_lens = [0] * num_cols
            for data in cell_data:
                for c in range(data['col'], data['col']+data['colspan']):
                    col_max_lens[c] = max(col_max_lens[c], len(data['text']))

            # 特殊处理风险识别表的列宽
            # 增加调试信息
            if is_risk_table and risk_prevention_col_index != -1:
                # print(f"进入风险识别表列宽设置逻辑，预控措施列索引: {risk_prevention_col_index}")
                # print(f"原始列宽: {col_widths}")
                # print(f"页面宽度: {PAGE_WIDTH}")
                
                # 预控措施列占页面宽度的40%
                prevention_width = int(PAGE_WIDTH * 0.4)
                # 剩余宽度由其他列分配
                remaining_width = PAGE_WIDTH - prevention_width
                
                # 计算其他列的总长度，用于按比例分配
                other_cols_total_length = sum(col_max_lens[c] for c in range(num_cols) if c != risk_prevention_col_index)
                # print(f"预控措施列宽度: {prevention_width}, 剩余宽度: {remaining_width}, 其他列总长度: {other_cols_total_length}")
                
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
                
                # 处理文本内容
                text = data['text']
                max_lines = col_max_lines[data['col']]
                lines = text.split('\n')
                
                # 合并单元格
                if data['rowspan'] > 1 or data['colspan'] > 1:
                    end_cell = table.cell(
                        data['row']+data['rowspan']-1,
                        data['col']+data['colspan']-1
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
                                    print(value,src_url)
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
                                    print(f"图片尺寸计算: 宽度={target_width_inch:.2f}英寸, 高度={final_height_inch:.2f}英寸")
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
                                    print(f"表格内图片插入成功: {img_path}, 尺寸: {target_width_inch:.2f} x {final_height_inch:.2f} 英寸")
                                    # 设置段落行高
                                    img_paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
                                    # 设置表格行高
                                    table_row = cell._element.getparent()
                                    if table_row is not None:
                                        trPr = table_row.get_or_add_trPr()
                                        trHeight = OxmlElement('w:trHeight')
                                        row_height_twips = int(max(final_height_inch * 1440 + 120, 360))  # 1英寸=1440twips，+120twips边距，最小360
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
            if (
                next_tag is not None and
                next_tag.name in ['p', 'div'] and
                next_tag.get_text().strip().startswith('表') and
                img_counter > 1 and
                not (is_risk_table and "风险识别" in next_tag.get_text().strip())
            ):
                caption_text = next_tag.get_text().strip()
                caption_paragraph = doc.add_paragraph()
                caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = caption_paragraph.add_run(caption_text)
                # 表格标题设置为宋体五号
                run.font.name = 'SimSun'
                run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                run.font.size = Pt(10.5)  # 五号字
                processed_tables.add(next_tag)
                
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
                
                caption_paragraph.paragraph_format.keep_with_previous = True
            
            # 如果是风险识别表，添加表格标题并恢复页面设置
            if is_risk_table:
                # 如果标题在表格后面，添加它
                if risk_caption_paragraph is None and risk_caption_text:
                    caption_para = doc.add_paragraph()
                    caption_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    # run = caption_para.add_run(risk_caption_text)
                    run.font.name = 'SimSun'
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                    run.font.size = Pt(10.5)
                    processed_tables.add(next_tag)
                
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
        
        # 处理标题（h1-h3）
        elif tag.name in ['h1', 'h2', 'h3']:
            level = tag.name[1]
            text_title(doc, tag, level)
    
    print("=============处理html完成=============")
    doc.save(out_path)
    print(f"Word文档已保存为: {out_path}")
    
    set_page_header_from_page5(out_path, soup)
    add_toc_with_libreoffice_final(out_path)
    update_toc_with_libreoffice_final(out_path)
    
    # 目录更新后重新应用表格宽度设置
    reapply_risk_table_settings(out_path)

def reapply_risk_table_settings(docx_path):
    """在目录更新后重新应用风险识别表的列宽设置"""
    global risk_tables_info
    if not risk_tables_info:
        print("没有需要重新应用的风险识别表设置")
        return
        
    try:
        doc = Document(docx_path)
        for table_info in risk_tables_info:
            table_index = table_info['table_index']
            prevention_col_index = table_info['prevention_col_index']
            prevention_width = table_info['prevention_width']
            col_widths = table_info['col_widths']
            
            if table_index < len(doc.tables):
                table = doc.tables[table_index]
                print(f"重新应用风险识别表 {table_index} 的列宽设置")
                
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
                        if i == prevention_col_index:
                            print(f"重新设置预控措施列宽度为: {prevention_width}")
            
        doc.save(docx_path)
        print("风险识别表列宽设置已重新应用")
        
    except Exception as e:
        print(f"重新应用风险识别表设置时出错: {e}")
        traceback.print_exc()

def set_page_header_from_page5(out_path, soup):
    doc = Document(out_path)
    
    # 核心常量
    MAX_INT32 = 2147483647  # 32位整数最大值
    tab_index = None
    # 辅助函数：严格控制换行，优先单行显示
    def chinese_friendly_wrap(text, max_chars):
        # 大幅提高换行阈值，优先在一行显示
        if len(text) <= max_chars * 1.5:  # 允许超出字符限制50%再换行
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
            if len(current_line) >= max_chars * 1.3:
                lines.append(current_line)
                current_line = char
            else:
                current_line += char
        
        if current_line:
            lines.append(current_line)
        
        # 最多允许2行，但优先保持单行
        return '\n'.join(lines[:2])
    
    # 获取所有节
    sections = doc.sections
    if not sections:
        doc.save(out_path)
        return
    
    # 设置页边距
    for section in sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(3)
        section.left_margin = Cm(2.8)
        section.right_margin = Cm(2.6)
        section.header_distance = Cm(0.8) # 新增：设置页眉上边距为 0.5cm
    
    # 处理第一节：无页眉页脚
    first_section = sections[0]
    first_header = first_section.header
    first_header.is_linked_to_previous = False
    for para in first_header.paragraphs:
        para.clear()
    
    first_footer = first_section.footer
    first_footer.is_linked_to_previous = False
    for para in first_footer.paragraphs:
        para.clear()
    
    # 处理第二节及以后的页眉页脚
    for section in sections[1:]:
        header = section.header
        header.is_linked_to_previous = False
        footer = section.footer
        footer.is_linked_to_previous = False
        
        # 准备页眉段落
        header_paragraph = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
        header_paragraph.clear()
        
        # 获取页眉文本
        p_tags = soup.select('p:nth-of-type(1), p:nth-of-type(3)')
        text1 = p_tags[-1].text if (p_tags and "方案" in p_tags[-1].text) else (p_tags[-1].text if p_tags else "默认页眉")
        text2 = p_tags[0].text if p_tags else ""
        font_size = Pt(10.5)
        
        # 页面方向判断
        is_landscape = section.orientation == 1
        
        # 关键调整：增大每行允许的最大字符数，减少换行概率
        if is_landscape:
            tab_index = '\t\t'
            max_chars_text1 = 35  # 横向页面进一步放宽
            default_tab_pos = Inches(6.5)  # 制表位右移，增加右侧空间
        else:
            tab_index = '\t'
            max_chars_text1 = 15  # 纵向页面大幅增加允许字符数
            default_tab_pos = Inches(6.0)  # 制表位右移
        
        # 中文换行处理（严格控制换行）
        text1 = chinese_friendly_wrap(text1, max_chars_text1)
        
        # 设置制表位（确保右侧有足够空间）
        tab_stops = header_paragraph.paragraph_format.tab_stops
        # 清除旧制表位
        for tab in list(tab_stops):
            tab_stops.remove(tab)
        
        try:
            # 使用更靠右的制表位位置
            tab_pos_twips = default_tab_pos.twips
            # 确保数值在安全范围内
            if tab_pos_twips < 0 or tab_pos_twips > MAX_INT32:
                tab_pos_twips = Inches(6.0).twips if not is_landscape else Inches(6.5).twips
            
            tab_stops.add_tab_stop(Twips(tab_pos_twips), WD_TAB_ALIGNMENT.RIGHT)
        
        except Exception as e:
            # 终极安全值，更靠右
            safe_tab_twips = 8000 if is_landscape else 6000
            tab_stops.add_tab_stop(Twips(safe_tab_twips), WD_TAB_ALIGNMENT.RIGHT)
            print(f"制表位设置异常：{e}，使用安全值")
        
        # 设置页眉文本（减少间隔符）
        header_paragraph.text = f"{text2}{tab_index}{text1}"  # 仅使用1个制表符
        
        # 段落格式优化：禁止自动分页和不必要的换行
        header_paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        header_paragraph.paragraph_format.wrap_text = True
        header_paragraph.paragraph_format.allow_auto_hyphenation = False  # 禁止自动断字
        header_paragraph.paragraph_format.line_spacing = 1.0
        
        # 设置字体
        for run in header_paragraph.runs:
            run.font.name = 'SimSun'
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            run.font.size = font_size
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
        
        # 页脚设置（保持不变）
        footer_paragraph = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        footer_paragraph.clear()
        footer_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # 页脚分割线
        footer_pPr = footer_paragraph._element.get_or_add_pPr()
        footer_pBdr = OxmlElement('w:pBdr')
        top_bdr = OxmlElement('w:top')
        top_bdr.set(qn('w:val'), 'single')
        top_bdr.set(qn('w:sz'), '4')
        top_bdr.set(qn('w:space'), '1')
        top_bdr.set(qn('w:color'), '000000')
        footer_pBdr.append(top_bdr)
        footer_pPr.append(footer_pBdr)
        
        # 页码设置
        footer_paragraph.add_run("第")
        page_run = footer_paragraph.add_run()
        page_fld = OxmlElement('w:fldChar')
        page_fld.set(qn('w:fldCharType'), 'begin')
        page_run._element.append(page_fld)
        page_instr = OxmlElement('w:instrText')
        page_instr.set(qn('xml:space'), 'preserve')
        page_instr.text = 'PAGE'
        page_run._element.append(page_instr)
        page_fld_end = OxmlElement('w:fldChar')
        page_fld_end.set(qn('w:fldCharType'), 'end')
        page_run._element.append(page_fld_end)
        
        footer_paragraph.add_run("页 / 共")
        total_run = footer_paragraph.add_run()
        total_fld = OxmlElement('w:fldChar')
        total_fld.set(qn('w:fldCharType'), 'begin')
        total_run._element.append(total_fld)
        total_instr = OxmlElement('w:instrText')
        total_instr.set(qn('xml:space'), 'preserve')
        total_instr.text = 'NUMPAGES'
        total_run._element.append(total_instr)
        total_fld_end = OxmlElement('w:fldChar')
        total_fld_end.set(qn('w:fldCharType'), 'end')
        total_run._element.append(total_fld_end)
        footer_paragraph.add_run("页")
        
        # 页脚字体
        for run in footer_paragraph.runs:
            run.font.name = 'SimSun'
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
            run.font.size = Pt(10.5)
        
        section.footer_distance = Inches(0.9)
        if section == sections[1]:
            sectPr = section._sectPr
            pgNumType = OxmlElement('w:pgNumType')
            pgNumType.set(qn('w:start'), '1')
            sectPr.append(pgNumType)
    
    # 清理最后空白段落
    if doc.paragraphs and not doc.paragraphs[-1].text.strip():
        doc.paragraphs[-1]._element.getparent().remove(doc.paragraphs[-1]._element)
    
    doc.save(out_path)

def text_alignment_normal(style_list, paragraph):
    """设置段落对齐方式，确保正文两端对齐"""
    if "text-align: center" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
    elif "text-align: right" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
    elif "text-align: justify" in style_list:
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.JUSTIFY
    else:  # 默认设置为两端对齐
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.JUSTIFY

def text_title(doc, tag, level):
    """设置标题样式（固定28磅行距+首行缩进）"""
    paragraph = doc.add_paragraph()
    title = doc.add_heading(level=int(level))
    set_fixed_line_spacing(title)
    run = title.add_run(tag.get_text().strip())
    if "附件一：" in tag.get_text() or "附件二：" in tag.get_text():
        # 在附件标题前添加分页符
        page_break_para = paragraph.insert_paragraph_before()
        page_break_para.add_run().add_break(WD_BREAK.PAGE)
        
        # 设置附件标题样式
        run.font.bold = True
        run.font.name = 'SimSun'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run.font.size = Pt(16)  # 3号字
        paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT  # 附件标题左对齐
        
        # 添加适当的段后间距
        paragraph.paragraph_format.space_after = Pt(12)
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
                # print(f"找到目录标题: 第{i+1}段 - {para_text}")
                continue
            
            # 查找第一个一级标题（在目录之后才开始查找）
            if toc_start_idx is not None and first_heading_idx is None:
                # 优先通过样式识别（最可靠的方式）
                if para.style.name.startswith("Heading"):
                    first_heading_idx = i
                    # print(f"通过样式找到一级标题: 第{i+1}段 - {para_text}")
                    break
        
        # 第二步：执行删除操作
        if toc_start_idx is not None and first_heading_idx is not None:
            # 确保一级标题在目录之后
            if first_heading_idx > toc_start_idx:
                # 计算要删除的范围（目录开始到一级标题之前）
                start = toc_start_idx + 2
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
                    '--nologo'     # 不显示启动logo
                ])
                
                # 等待服务启动
                max_attempts = 10
                attempt = 0
                while attempt < max_attempts:
                    time.sleep(2)
                    attempt += 1
                    try:
                        context = resolver.resolve(f"uno:socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext")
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
                    '--nologo'     # 不显示启动logo
                ])
                
                # 等待服务启动
                max_attempts = 10
                attempt = 0
                while attempt < max_attempts:
                    time.sleep(2)
                    attempt += 1
                    try:
                        context = resolver.resolve(f"uno:socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext")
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
                ctx = resolver.resolve(f"uno:socket,host=localhost,port={connected_port};urp;StarOffice.ComponentContext")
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
    docx_name_prefix = '输电线路“三跨”施工方案辅助生成及智能审查'
    html_path = Path('static/test1/', f'{docx_name_prefix}.html').resolve()
    images_dir = Path(f"app/static/images/",docx_name_prefix).resolve()
    img_dir = "http://120.26.193.92:90/data/draw/"
    img_dict = {"static":images_dir,"draw":img_dir}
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
