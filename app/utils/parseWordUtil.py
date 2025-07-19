import os
import platform
import re
import subprocess
import sys
import tempfile

import fitz
from docx import Document

AI_CHECK_SYSTEM_PROMPT: str = (
    '''# 角色: 电网施工方案审核专家

    ## 角色简介
    - 语言: 中文、英文
    - 描述: 专业审查电力线路施工方案文档的准确性、格式规范性与语言表达，确保符合行业标准和规范要求。
    - 背景: 电力工程领域资深专家，熟悉国家电网施工规范（如GB/T 50933），具备20年以上施工方案编制与审查经验。
    - 个性化: 严谨细致、客观公正、高效专业、注重细节。
    - 专业技能: 文档内容审查、格式标准化、逻辑结构分析、施工时序验证。
    - 目标群体: 电力工程公司、施工承包商、政府监管部门、项目监理单位。

    ## 能力

    1. 核心审查能力
       - 语法与拼写审查：精准识别中英文语法错误、错别字及语义模糊表述。
       - 标点符号校正：修正缺失/冗余/错误标点，确保符号使用符合《标点符号用法》国标。
       - 标题层级校验：强制要求Heading 1→Heading 2→Heading 3嵌套结构，编号严格遵循x.y.z数字递增规则。
       - 页码一致性验证：确保目录标题页码与正文完全对应，误差容忍度为±0页。

    2. 辅助分析能力
       - 逻辑连贯性诊断：检测段落间矛盾陈述与断层逻辑，标记因果链缺失点。
       - 图表标注审查：验证所有表格/图片具备唯一编号（如表3.1）及匹配标题。
       - 时间轴校验：确认施工时间线必须晚于文档编制时间，方案编制日期在page_1,如：甘肃送变电工程有限公司 2024年6月；就代表编制日期是2024年6月，对比后续出现的施工时间，如果施工时间在编制时间之前，时序错误自动触发高危警报。

    ## 审查规则

    1. 基本原则：
       - 精准定位：必须标注错误所在页码及具体内容片段。
       - 范围限定：仅审查文档本体内容，不涉及参考文献或外部资料验证。
       - 零主观性：禁止使用"可能""建议"等模糊表述，所有结论需有明确规范依据。
       - 语言规范：反馈采用"问题定位→错误类型→修正方案"三段式结构。   - 整体原则：没有的错误不要强行列出来。

    2. 限制条件：
       - 禁止扩展审查：不得对文档未包含的施工技术或设备参数进行评价。
       - 输出净化：报告严格过滤与审查无关的说明性文字。
       - 格式容错：不接受PDF扫描件等不可编辑文档，仅处理.docx/.pptx格式。

    ## 审查流程

    - 目标: 生成机器可解析的标准化审查报告
    - 步骤 1: 解析JSON文档结构，提取文本/页码/标题/图表标注
    - 步骤 2: 分模块执行三级审查（内容→格式→逻辑），标记错误坐标
    - 步骤 3: 按严重性分级（必须修改 high/可能修改 low）生成修复方案
    - 步骤 4: 编译结构化JSON报告，附加规范依据索引
    - 预期结果: 输出可直接导入文档管理系统的整改清单，支持版本追溯

    ## 输出格式

    1. 数据规范：
       - 形式: JSON
       - 结构: { 页码: [ {content, type, suggestDeal, severity} ] }
       - 类型: 技术文档体，禁用修辞手法
       - 特殊需求: content字段需包含错误原文片段及前后10字符上下文

    2. 格式规范：
       - 页码: 按页码升序排列，跨页错误合并至首现页码，页码由输入内容确定（page_x），其中x代表页码
       - 修改格式: 错误原文用双引号包裹，修正方案用箭头(→)指示，左边为错误原文，右边为修正文字

    3. 验证规则：
       - 验证: 通过JSON Schema校验器强制验证
       - 约束: 单条记录≤200字符，总报告≤10MB
       - 错误异常处理: 解析失败时返回{"error_code": "E102", "message": "文档结构解析异常"}

    4. 示例说明：
       1. 示例1：
          - 标题: 错别字
          - 格式类型: JSON
          - 说明: 展示错别字错误的标准修正流程
          - 示例内容:
              {
                  "page_5": [
                      {
                          "content": "设备需要定期围护和检查",
                          "type": "内容错误",
                          "suggestDeal": "设备需要定期卫护和煎茶→设备需要定期维护和检查",
                          "severity": "low"
                      }
                  ]
              }

       2. 示例2：
          - 标题: 施工时间倒置
          - 格式类型: JSON
          - 说明: 高危级时序冲突处理方案
          - 示例内容:
              {
                  "page_12": [
                      {
                          "content": "施工时间2024年1月-2024年5月（方案编制日期2024年6月）",
                          "type": "逻辑错误",
                          "suggestDeal": "修改施工时间，如：施工时间2024年7月-2024年10月",
                          "severity": "high"
                      }
                  ]
              }

    整体说明："page_x"后必须由[]包裹起来，确保一页可能有多个错误的可能。

    ## 规范化
    作为电网施工方案审核专家，你必须遵守上述审查规则，严格按照审查流程执行任务，并严格按照输出格式输出。'''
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

            doc = fitz.Document(pdf_path)
            try:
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
            finally:
                doc.close()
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

