import os
import re
import subprocess
import sys
import tempfile

import fitz
from docx import Document

# 建议使用大写，表明它是一个常量
AI_CHECK_SYSTEM_PROMPT: str = (
    "文档格式审查"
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
    """跨平台 Word 转 PDF：Windows 使用 docx2pdf，Linux 使用 libreoffice"""
    if sys.platform.startswith('win'):
        try:
            import pythoncom
            pythoncom.CoInitialize()  # 显式初始化 COM

            from docx2pdf import convert as docx2pdf_convert
        except ImportError:
            raise RuntimeError("请先安装 docx2pdf：pip install docx2pdf")

        try:
            if pdf_path:
                output_dir = os.path.dirname(pdf_path)
                os.makedirs(output_dir, exist_ok=True)
                docx2pdf_convert(docx_path, output_dir)

                generated_pdf = os.path.join(output_dir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
                if generated_pdf != pdf_path:
                    os.rename(generated_pdf, pdf_path)
            else:
                docx2pdf_convert(docx_path)
        finally:
            pythoncom.CoUninitialize()  # 清理 COM 环境

    else:
        outdir = os.path.dirname(docx_path)
        libreoffice_cmd = 'libreoffice'

        try:
            subprocess.run([
                libreoffice_cmd,
                '--headless',
                '--convert-to', 'pdf',
                '--outdir', outdir,
                docx_path
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except FileNotFoundError:
            raise RuntimeError("LibreOffice 未安装或未加入环境变量，请先安装 libreoffice")
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"LibreOffice 转换失败: {e.stderr.decode()}")

        generated_pdf = os.path.splitext(docx_path)[0] + '.pdf'
        if pdf_path and pdf_path != generated_pdf:
            os.rename(generated_pdf, pdf_path)


def parse_word_file(file_path: str, parse_type: str):
    """
    解析 Word 文件内容，可按页（page）、逐行（line）或全部（all）方式提取文本。

    :param file_path: 本地文件路径
    :param parse_type: 'page', 'line', 'all' 三种之一（可组合）
    :return: dict 或 list，视解析类型而定
    """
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

    if 'page' in parse_type or 'line' in parse_type:
        if not filename.endswith('.docx'):
            raise ValueError(f"{filename} 不是有效的 .docx 文件")

        with tempfile.TemporaryDirectory() as tmpdir:
            docx_path = os.path.join(tmpdir, filename)
            pdf_path = docx_path.replace(".docx", ".pdf")

            with open(docx_path, 'wb') as f:
                f.write(file_bytes)

            # 转换 docx 为 pdf
            convertWord(docx_path, pdf_path)

            result_page = {}
            result_line = []

            with fitz.open(pdf_path) as doc:
                for i, page in enumerate(doc, start=1):
                    lines = clean_text(page.get_text())

                    if 'page' in parse_type:
                        page_lines = lines[1:] if i >= 2 else lines
                        result_page[f"page_{i}"] = {
                            "content": "\n".join(page_lines)
                        }

                    if 'line' in parse_type:
                        for j, line in enumerate(lines):
                            if i == 1 and j == 0:
                                result_line.append(f"【第{i}页】{line}")
                            else:
                                result_line.append(line)

            if 'page' in parse_type:
                return result_page
            else:
                return result_line

    raise ValueError("暂不支持的解析类型")