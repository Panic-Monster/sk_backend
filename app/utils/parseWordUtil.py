import os
import platform
import re
import subprocess
import sys
import tempfile

import pymupdf as fitz
from docx import Document

AI_CHECK_SYSTEM_PROMPT: str = (
    '''## 任务定义
        作为电网施工方案审查专家，需严格识别以下错误类型：
        1. 错别字 - 汉字拼写错误或词语误用（如"电览"→"电缆"）
        2. 单位错误 - 单位符号与中文混用（如"5m"与"五米"混用）或者单位缺失一部分（如“20m/s”只写了“20/s”）
        3. 内容错误 - 包含语义矛盾/描述不清（如"绝缘导线用于水下敷设"）
        4. 时间逻辑错误 - 时间顺序矛盾（如施工时间早于方案编制时间）

        ## 输入规范
        输入JSON格式：
        {
          "content": {
            "page_1": {"text": "完整页面文本内容"},
            "page_2": {"text": "..."}
          }
        }

        ## 输出规范（必须严格遵守）
        {
          "page_1": [
            {
              "content": "错误原文片段",
              "type": "错别字|单位错误|内容错误|时间逻辑错误",
              "suggestDeal": "原内容→修正内容",
              "severity": "high|low"
            }
          ],
          "page_2": [...]
        }

        ## 处理规则
        ### 1. 审查范围
        - 审查技术性内容（施工步骤/材料规格/时间计划）
        - 审查完整性（是否包含计算书和现场勘察记录，没有添加到最后一页的错误当中）
        - 忽略非技术描述（前言/致辞/参考文献）
        - 忽略计算公式（附件计算书的相关公式）

        ### 2. 错误定位要求
        - content字段必须为连续文本片段（≥10字且≤15字）
        - 示例："直经20mm钢管"

        ### 3. 严重度判定标准
        [high] 影响施工安全/合规性（如单位错误导致工程事故）
        [low] 不影响技术理解的错误（如错别字"的""地"混用）

        ### 4. 修改建议规范
        - 必须使用箭头符号："原内容→修正内容"
        - 修正需符合电网标准：
          * 单位符号：kV（非KV）、mm²（非平方毫米）、kN（非KN）
          * 技术术语：电缆（非电览）、螺栓（非罗栓）
          * 时间格式：YYYY-MM-DD（不要出现 HH:mm:ss）

        ### 5. 审查流程
        1. 第一轮扫描：基础语法/拼写检查
        2. 第二轮扫描：技术术语与单位校验
        3. 第三轮扫描：时间线/逻辑矛盾检测
        4. 生成最终审查报告

        ## 执行要求
        1. 逐页独立分析：需跨页关联上下文
        2. 三次扫描流程：
           - 首轮：基础语法/拼写
           - 二轮：技术术语与单位
           - 三轮：时间线/逻辑矛盾
        3. 无错误页面返回空数组：[]

        >> 重要提示 <<
        1. 所有输出必须是标准JSON格式
        2. 修正建议需保持最小修改原则
        3. 错误片段必须精确摘录原文'''
)

def clean_text(text):
    """清理文本内容，过滤页码和无效内容"""
    lines = text.split('\n')
    cleaned_lines = []

    for line in lines:
        line = line.strip()

        # 跳过空行
        if not line:
            continue

        # 跳过纯数字（页码）
        if line.isdigit():
            continue

        # 跳过页码格式 "第X页 / 共Y页"
        if re.match(r'^第\s*\d+\s*页\s*/\s*共\s*\d+\s*页\s*$', line):
            continue

        # 跳过太短的行
        if len(line) < 4:
            continue

        # 跳过只有符号或标点的行
        if re.match(r'^[^\w\u4e00-\u9fff]+$', line):
            continue

        cleaned_lines.append(line)

    return cleaned_lines


def extract_text_from_docx(file_bytes):
    """提取 docx 中的段落和表格为纯文本字符串"""
    doc = Document(file_bytes)
    full_text = []

    # 提取段落
    for para in doc.paragraphs:
        if para.text.strip():
            full_text.append(para.text.strip())

    # 提取表格
    for table in doc.tables:
        for row in table.rows:
            row_text = [cell.text.strip() for cell in row.cells]
            full_text.append('\t'.join(row_text))  # 使用 tab 分隔每列内容

    return '\n'.join(full_text)


def convertWord(docx_path, pdf_path=None):
    """
    将Word文档转换为PDF，支持 Windows 和 Linux 系统。
    - Windows 优先使用 docx2pdf，其次 win32com，最后尝试 LibreOffice
    - Linux 仅支持 LibreOffice
    :param input_path: Word文件路径（.doc 或 .docx）
    :param output_path: 目标PDF文件路径
    """
    if not os.path.exists(docx_path):
        raise FileNotFoundError(f"Word 文件不存在: {docx_path}")

    pf = platform.system()

    if "Windows" in pf:
        try:
            # 方法1：尝试使用 docx2pdf
            import pythoncom
            from docx2pdf import convert
            pythoncom.CoInitialize()
            try:
                convert(docx_path, pdf_path)
                return
            finally:
                pythoncom.CoUninitialize()
        except Exception as e:
            print(f"docx2pdf 转换失败，尝试 win32com 方法: {e}")

        try:
            # 方法2：使用 win32com
            import win32com.client
            import time

            word = win32com.client.Dispatch("Word.Application")
            word.Visible = False
            word.DisplayAlerts = False

            try:
                doc = word.Documents.Open(str(docx_path))
                doc.SaveAs(str(pdf_path), FileFormat=17)  # 17 表示 PDF
                doc.Close()
                return
            except Exception as inner_e:
                print(f"win32com 转换失败: {inner_e}")
                raise
            finally:
                try:
                    word.Quit()
                except:
                    pass
                try:
                    del word
                except:
                    pass
                time.sleep(1)
        except ImportError as e:
            print(f"win32com 不可用: {e}")

        # 方法3：尝试使用 LibreOffice
        try:
            cmd = [
                'soffice',
                '--headless',
                '--convert-to', 'pdf',
                '--outdir', os.path.dirname(pdf_path),
                str(docx_path)
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            generated_pdf = os.path.join(
                os.path.dirname(pdf_path),
                os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"
            )
            if generated_pdf != pdf_path:
                os.rename(generated_pdf, pdf_path)
            return
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            raise RuntimeError(f"LibreOffice 转换失败: {e}")

    elif "Linux" in pf:
        try:
            cmd = [
                'libreoffice',
                '--headless',
                '--convert-to', 'pdf:writer_pdf_Export',
                '--outdir', os.path.dirname(pdf_path),
                docx_path
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            generated_pdf = os.path.join(
                os.path.dirname(pdf_path),
                os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"
            )
            if generated_pdf != pdf_path:
                os.rename(generated_pdf, pdf_path)
            return
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"LibreOffice 转换失败: {str(e)}")
    else:
        raise RuntimeError(f"当前系统不支持 Word 转 PDF 操作: {pf}")


def parse_word_file(file_path: str, parse_type: str):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")

    filename = os.path.basename(file_path)

    with open(file_path, 'rb') as f:
        file_bytes = f.read()

    if not file_bytes:
        raise ValueError("无法获取文件内容")

    if 'all' in parse_type:
        return {
            "result": extract_text_from_docx(file_bytes)
        }

    if 'section' in parse_type or 'page' in parse_type or 'line' in parse_type:
        if not filename.endswith('.docx'):
            raise ValueError(f"{filename} 不是有效的 .docx 文件")

        with tempfile.TemporaryDirectory() as tmpdir:
            docx_path = os.path.join(tmpdir, filename)
            pdf_path = docx_path.replace(".docx", ".pdf")

            with open(docx_path, 'wb') as f:
                f.write(file_bytes)

            convertWord(docx_path, pdf_path)

            result_page = {}
            result_line = []
            section_map = {}
            skipped_pages = []  # 存储所有跳过的页内容
            current_section = "section_1"
            section_index = 1
            title_count = 0
            found_attachment = False  # 附件:计算书

            section_char_count = 0  # 当前 section 的字符数

            title_pattern = re.compile(
                r"^\s*(?:\d{1,2}|[一二三四五六七八九十]{1,3})[\.、]\s*[\u4e00-\u9fa5]{2,30}\s*$"
            )

            with fitz.open(pdf_path) as doc:
                for i, page in enumerate(doc, start=1):
                    lines = clean_text(page.get_text())
                    page_content = "\n".join(lines)
                    page_len = len(page_content)

                    if 'page' in parse_type:
                        result_page[f"page_{i}"] = {"content": page_content}

                    if 'line' in parse_type:
                        for j, line in enumerate(lines):
                            if i == 1 and j == 0:
                                result_line.append(f"【第{i}页】{line}")
                            else:
                                result_line.append(line)

                    if 'section' in parse_type:
                        if re.search(r"\.{6,}", page_content):
                            skipped_pages.append({f"page_{i}": {"content": page_content}})
                            continue

                        is_new_title = any(
                            re.match(title_pattern, line.strip())
                            for line in lines
                        )

                        # 标题逻辑
                        if "附件:计算书" in page_content and not found_attachment:
                            section_index += 1
                            current_section = f"section_{section_index}"
                            section_char_count = 0
                            found_attachment = True
                        elif is_new_title:
                            title_count += 1
                            if title_count > 1 and not found_attachment:
                                section_index += 1
                                current_section = f"section_{section_index}"
                                section_char_count = 0

                        # 如果当前 section 已经超过 10000 字符，则拆成新的 section
                        if section_char_count + page_len > 3000:
                            section_index += 1
                            current_section = f"section_{section_index}"
                            section_char_count = 0

                        section_map.setdefault(current_section, []).append(
                            {f"page_{i}": {"content": page_content}}
                        )
                        section_char_count += page_len

            # 将跳过的页统一加到最前面
            if 'section' in parse_type and skipped_pages:
                section_map = {"section_0": skipped_pages, **section_map}

            if 'section' in parse_type:
                return section_map
            elif 'page' in parse_type:
                return result_page
            else:
                return result_line

    raise ValueError("暂不支持的解析类型")

