import os
import platform
import re
import subprocess
import sys
import tempfile
import time
import signal
import psutil
import logging
import io
from contextlib import contextmanager

import pymupdf as fitz
from docx import Document

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class DocxParserTimeoutError(Exception):
    """文档解析超时异常"""
    pass


class DocxParserMemoryError(Exception):
    """文档解析内存不足异常"""
    pass


@contextmanager
def timeout_context(seconds: int):
    """超时上下文管理器"""

    def timeout_handler(signum, frame):
        raise DocxParserTimeoutError(f"操作超时: {seconds}秒")

    # 设置信号处理器
    old_handler = signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(seconds)

    try:
        yield
    finally:
        # 恢复原来的信号处理器
        signal.signal(signal.SIGALRM, old_handler)
        signal.alarm(0)


def check_system_resources():
    """检查系统资源"""
    try:
        memory = psutil.virtual_memory()
        if memory.available < 1024 * 1024 * 1024:  # 小于1GB可用内存
            raise DocxParserMemoryError(f"可用内存不足: {memory.available / 1024 / 1024:.1f}MB")

        cpu_percent = psutil.cpu_percent(interval=1)
        if cpu_percent > 90:
            logger.warning(f"CPU使用率过高: {cpu_percent}%")
    except ImportError:
        logger.warning("psutil未安装，跳过系统资源检查")


AI_CHECK_SYSTEM_PROMPT: str = (
    '''## 任务定义
        你是电网施工方案审查专家，只负责结构化审查文档内容中存在的问题，必须严格识别并返回以下4类错误：
        1. 错别字：汉字拼写错误或词语误用（如 "电览" → "电缆"）
        2. 单位错误：单位不符合约定规则（详见单位规则）
        3. 内容错误：语义矛盾、描述不清、不合逻辑（如“绝缘导线用于水下敷设”）
        4. 时间逻辑错误：时间顺序存在明显矛盾
           - 情况①：正文出现的施工计划和作业节点的时间不能早于方案编制时间（正确的编制时间为${startTime}）
           - 情况②：结束时间不能早于开始时间（例如：2025年9月15日-2025年9月1日是错误的）

        ##  单位规则（必须严格执行）

        【长度单位】
        - 米（m）：档距、高度、距离等（如跨越档档距482m）
        - 厘米（cm）：钢管外径（如48.3cm）
        - 毫米（mm）：钢管壁厚、插销厚度（如3.2mm，≥8mm）

        【重量/力单位】
        - 吨（t 或 T）：牵引力、承载力（如3.5T、10T）
        - 千牛顿（kN）：载荷（如58kN）
        - 牛顿（N）：导线单位重量、张力（如91392.8N）
        - 千克（kg）：单位重量（如4.949kg/km）

        【其他单位】
        - 度（°）：角度
        - 千伏（kV）：电压等级
        - 米每秒（m/s）：风速
        - 平方毫米（mm²）：截面积
        - 小时、天：用于设备寿命和工期
        - 毫米（mm）：覆冰厚度
        - 流明（lm）：光通量

        ## 输入格式（严格遵守）

        输入结构为：
        {
            "page_1": { "text": "完整页面文本内容" },
            "page_2": { "text": "..." }
        }

        ## 输出格式（必须完全符合）

        输出结构为：
        {
          "page_1": [
            {
              "content": "错误原文片段",
              "type": "错别字|单位错误|内容错误|时间逻辑错误",
              "suggestDeal": "原内容→修正内容(原因)",
              "severity": "high|low"
            }
          ],
          "page_2": [...]
        }

         严格限制输出内容：只能返回指定结构的JSON，不能解释、不能发挥、不能添加多余信息。

        ## 审查规则与要求

        1. 仅审查正文内容（忽略前言、致谢、参考文献、公式）
        2. 错误片段必须是原文中连续的一段话（10～15字）
        3. 严重度判定标准：
           - high：影响施工安全或合规性（单位错误、时间错误）
           - low：不影响技术理解（错别字、语义不清）

        4. 修改建议格式：
           - 原内容→修正内容
           - 时间逻辑错误两类固定建议：
             - 情况①：此时间早于方案编制时间(此时间[xxxx年xx月xx日]早于方案编制时间；方案编制时间为提示词上文中的正确的编制时间,此时间为审查出错误的时间)
             - 情况②：开始时间不能早于结束时间

        5. 审查流程：
           - 第一轮：请仔细进行拼写检查
           - 第二轮：请仔细进行单位校验
           - 第三轮：请仔细进行时间线逻辑检查
           - 第四轮：请仔细进行内容语义检查
           - 第五轮：生成JSON格式的审查报告

        ## 执行约束

        - 每页独立分析，输出以 page_x 为键
        - 无错误页面必须输出："page_x": []
        - 不得打断句子语义
        - 不允许输出非JSON格式内容
        - 不允许推测、生成或添加原文中不存在的内容
        - 不允许出现修正内容与原内容一致的情况，如原内容为‘覆冰15mm’，修正内容也为‘覆冰15mm’，必须有可见的区别
        - 公式以及相关计算过程和结果禁止审查
        - 处理内容为文档分段后的一个片段，可能存在上下文缺失，所以遇到结构不完整、逻辑中断、上下文不连贯等情况时，不要直接判定为错误，应优先认为是“跨片段断裂”，跳过此类片段，不做错误识别特别是：
          ①表格/列表不完整时不要判错'''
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
    # python-docx 需要文件路径或具有 seek/read 的类文件对象
    doc = Document(io.BytesIO(file_bytes))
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


def convertWord(docx_path, pdf_path=None, timeout=300):
    """
    将Word文档转换为PDF，支持 Windows 和 Linux 系统。
    - Windows 优先使用 docx2pdf，其次 win32com，最后尝试 LibreOffice
    - Linux 仅支持 LibreOffice
    :param docx_path: Word文件路径（.doc 或 .docx）
    :param pdf_path: 目标PDF文件路径
    :param timeout: 超时时间（秒）
    """
    if not os.path.exists(docx_path):
        raise FileNotFoundError(f"Word 文件不存在: {docx_path}")

    # 检查系统资源
    check_system_resources()

    pf = platform.system()
    logger.info(f"开始转换文档: {docx_path} -> {pdf_path}")

    if "Windows" in pf:
        try:
            # 方法1：尝试使用 docx2pdf
            import pythoncom
            from docx2pdf import convert
            pythoncom.CoInitialize()
            try:
                with timeout_context(timeout):
                    convert(docx_path, pdf_path)
                logger.info("docx2pdf 转换成功")
                return
            finally:
                pythoncom.CoUninitialize()
        except Exception as e:
            logger.warning(f"docx2pdf 转换失败，尝试 win32com 方法: {e}")

        try:
            # 方法2：使用 win32com
            import win32com.client
            import time

            word = win32com.client.Dispatch("Word.Application")
            word.Visible = False
            word.DisplayAlerts = False

            try:
                with timeout_context(timeout):
                    doc = word.Documents.Open(str(docx_path))
                    doc.SaveAs(str(pdf_path), FileFormat=17)  # 17 表示 PDF
                    doc.Close()
                logger.info("win32com 转换成功")
                return
            except Exception as inner_e:
                logger.error(f"win32com 转换失败: {inner_e}")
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
            logger.warning(f"win32com 不可用: {e}")

        # 方法3：尝试使用 LibreOffice
        try:
            cmd = [
                'soffice',
                '--headless',
                '--convert-to', 'pdf',
                '--outdir', os.path.dirname(pdf_path),
                '--norestore',
                '--nologo',
                '--invisible',
                str(docx_path)
            ]
            with timeout_context(timeout):
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)

            generated_pdf = os.path.join(
                os.path.dirname(pdf_path),
                os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"
            )
            if generated_pdf != pdf_path:
                os.rename(generated_pdf, pdf_path)
            logger.info("LibreOffice 转换成功")
            return
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as e:
            raise RuntimeError(f"LibreOffice 转换失败: {e}")

    elif "Linux" in pf:
        try:
            cmd = [
                'libreoffice',
                '--headless',
                '--convert-to', 'pdf:writer_pdf_Export',
                '--outdir', os.path.dirname(pdf_path),
                '--norestore',
                '--nologo',
                '--invisible',
                docx_path
            ]

            with timeout_context(timeout):
                result = subprocess.run(
                    cmd,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=timeout
                )

            # 检查输出文件
            generated_pdf = os.path.join(
                os.path.dirname(pdf_path),
                os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"
            )

            if os.path.exists(generated_pdf):
                if generated_pdf != pdf_path:
                    os.rename(generated_pdf, pdf_path)
                logger.info("LibreOffice 转换成功")
                return
            else:
                raise RuntimeError("转换失败: 未生成PDF文件")

        except subprocess.TimeoutExpired:
            raise DocxParserTimeoutError(f"LibreOffice 转换超时: {timeout}秒")
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"LibreOffice 转换失败: {str(e)}")
        except DocxParserTimeoutError:
            raise
        except Exception as e:
            raise RuntimeError(f"LibreOffice 转换失败: {str(e)}")
    else:
        raise RuntimeError(f"当前系统不支持 Word 转 PDF 操作: {pf}")


def parse_word_file(file_path: str, parse_type: str, timeout: int = 300, max_retries: int = 3):
    """
    解析Word文档，支持超时控制和重试机制

    Args:
        file_path: 文档路径
        parse_type: 解析类型 ('all', 'section', 'page', 'line')
        timeout: 超时时间（秒）
        max_retries: 最大重试次数
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")

    filename = os.path.basename(file_path)
    logger.info(f"开始解析文档: {filename}")

    with open(file_path, 'rb') as f:
        file_bytes = f.read()

    if not file_bytes:
        raise ValueError("无法获取文件内容")

    # 如果只需要全部文本，直接使用python-docx
    if 'all' in parse_type:
        logger.info("使用直接解析模式")
        return {
            "result": extract_text_from_docx(file_bytes)
        }

    # 需要分页或分段解析，需要转换为PDF
    if 'section' in parse_type or 'page' in parse_type or 'line' in parse_type:
        if not filename.endswith('.docx'):
            raise ValueError(f"{filename} 不是有效的 .docx 文件")

        # 重试机制
        for attempt in range(max_retries):
            try:
                logger.info(f"解析尝试 {attempt + 1}/{max_retries}")

                with tempfile.TemporaryDirectory() as tmpdir:
                    docx_path = os.path.join(tmpdir, filename)
                    pdf_path = docx_path.replace(".docx", ".pdf")

                    with open(docx_path, 'wb') as f:
                        f.write(file_bytes)

                    # 尝试转换，增加超时时间
                    current_timeout = timeout + (attempt * 60)  # 每次重试增加60秒
                    convertWord(docx_path, pdf_path, timeout=current_timeout)

                    # 解析PDF内容
                    return parse_pdf_content(pdf_path, parse_type, filename)

            except (DocxParserTimeoutError, DocxParserMemoryError) as e:
                logger.warning(f"尝试 {attempt + 1} 失败: {e}")
                if attempt < max_retries - 1:
                    logger.info(f"等待5秒后重试...")
                    time.sleep(5)
                else:
                    logger.error("所有重试都失败了，回退到直接解析模式")
                    # 回退到直接解析：保持与 'section' 返回类型一致
                    fallback_text = extract_text_from_docx(file_bytes)
                    section_map = {"section_1": [{"page_1": {"content": fallback_text}}]}
                    return None, section_map
            except Exception as e:
                logger.error(f"解析失败: {e}")
                if attempt < max_retries - 1:
                    logger.info(f"等待5秒后重试...")
                    time.sleep(5)
                else:
                    raise

    raise ValueError("暂不支持的解析类型")


def parse_pdf_content(pdf_path: str, parse_type: str, filename: str):
    """解析PDF内容"""
    try:
        result_page = {}
        result_line = []
        section_map = {}
        skipped_pages = []
        current_section = "section_1"
        section_index = 1
        title_count = 0
        found_attachment = False
        section_char_count = 0

        title_pattern = re.compile(
            r"^\s*(?:\d{1,2}|[一二三四五六七八九十]{1,3})[\.、]\s*[\u4e00-\u9fa5]{2,30}\s*$"
        )
        date_pattern = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月")
        first_page_lines = []

        with fitz.open(pdf_path) as doc:
            total_pages = len(doc)
            logger.info(f"PDF总页数: {total_pages}")

            for i, page in enumerate(doc, start=1):
                if i % 10 == 0:  # 每10页记录一次进度
                    logger.info(f"处理第 {i}/{total_pages} 页")

                lines = clean_text(page.get_text())
                if i == 1:
                    first_page_lines = lines.copy()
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

                    # 如果当前 section 已经超过 3000 字符，则拆成新的 section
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

        # 从第一页内容中精准提取 年 / 月
        start_time = ''
        for line in first_page_lines:
            m = date_pattern.search(line)
            if m:
                year = m.group(1)
                month = m.group(2).zfill(2)
                start_time = f"{year}年{month}月"
                break

        if 'section' in parse_type:
            return start_time, section_map
        elif 'page' in parse_type:
            return None, result_page
        else:
            return None, result_line

    except Exception as e:
        logger.error(f"解析PDF内容失败: {e}")
        raise


if __name__ == '__main__':
    from pathlib import Path

    docx_name_prefix = '张力架线施工方案'
    # docx_name_prefix = sys.argv[1]
    # img_names = ['xxx示意图', 'xxx示意图']
    # 设置文件路径
    # out_dir = Path('app/static').resolve()
    print(1111111111)
    docx_path = Path(f'{docx_name_prefix}.docx').resolve()
    _, text_blocks = parse_word_file(docx_path, "section")
    print(_, text_blocks)


