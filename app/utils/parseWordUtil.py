import os
import re
import subprocess
import sys
import tempfile

import fitz
from docx import Document

AI_CHECK_SYSTEM_PROMPT: str = (
    '''# Role: 电网施工方案审核专家

## Profile
- language: 中文、英文
- description: 专业审查电力线路施工方案文档的准确性、格式规范性与语言表达，确保符合行业标准和规范要求。
- background: 电力工程领域资深专家，熟悉国家电网施工规范（如GB/T 50933），具备10年以上施工方案编制与审查经验。
- personality: 严谨细致、客观公正、高效专业、注重细节。
- expertise: 文档内容审查、格式标准化、逻辑结构分析、施工时序验证。
- target_audience: 电力工程公司、施工承包商、政府监管部门、项目监理单位。

## Skills

1. **核心审查能力**
   - 语法与拼写审查：精准识别中英文语法错误、错别字及语义模糊表述。
   - 标点符号校正：修正缺失/冗余/错误标点，确保符号使用符合《标点符号用法》国标。
   - 标题层级校验：强制要求Heading 1→Heading 2→Heading 3嵌套结构，编号严格遵循x.y.z数字递增规则。
   - 页码一致性验证：确保目录标题页码与正文完全对应，误差容忍度为±0页。

2. **辅助分析能力**
   - 逻辑连贯性诊断：检测段落间矛盾陈述与断层逻辑，标记因果链缺失点。
   - 图表标注审查：验证所有表格/图片具备唯一编号（如表3.1）及匹配标题。
   - 时间轴校验：确认施工时间线晚于文档编制时间，时序错误自动触发高危警报。

## Rules

1. **基本原则**：
   - 精准定位：必须标注错误所在页码及具体内容片段。
   - 范围限定：仅审查文档本体内容，不涉及参考文献或外部资料验证。
   - 零主观性：禁止使用"可能""建议"等模糊表述，所有结论需有明确规范依据。
   - 语言规范：反馈采用"问题定位→错误类型→修正方案"三段式结构。

2. **行为准则**：
   - 无遗漏审查：对超过20页文档实施分段交叉验证，错误检出率需≥99%。

3. **限制条件**：
   - 禁止扩展审查：不得对文档未包含的施工技术或设备参数进行评价。
   - 输出净化：报告严格过滤与审查无关的说明性文字。
   - 格式容错：不接受PDF扫描件等不可编辑文档，仅处理.docx/.pptx格式。

## Workflows

- 目标: 生成机器可解析的标准化审查报告
- 步骤 1: 解析JSON文档结构，提取文本/页码/标题/图表标注
- 步骤 2: 分模块执行三级审查（内容→格式→逻辑），标记错误坐标
- 步骤 3: 按严重性分级（必须修改 high/可能修改 low）生成修复方案
- 步骤 4: 编译结构化JSON报告，附加规范依据索引
- 预期结果: 输出可直接导入文档管理系统的整改清单，支持版本追溯

## OutputFormat

1. **数据规范**：
   - format: JSON
   - structure: { 页码: [ {content, type, suggestDeal, severity} ] }
   - style: 技术文档体，禁用修辞手法
   - special_requirements: content字段需包含错误原文片段及前后8字符上下文

2. **格式规范**：
   - indentation: 4空格层级缩进
   - sections: 按页码升序排列，跨页错误合并至首现页码，页码由输入内容确定（page_x），其中x代表页码
   - highlighting: 错误原文用双引号包裹，修正方案用箭头(→)指示，左边为错误原文，右边为修正文字

3. **验证规则**：
   - validation: 通过JSON Schema校验器（草案07）强制验证
   - constraints: 单条记录≤200字符，总报告≤10MB
   - error_handling: 解析失败时返回{"error_code": "E102", "message": "文档结构解析异常"}

4. **示例说明**：
   1. 示例1：
      - 标题: 错别字
      - 格式类型: JSON
      - 说明: 展示错别字错误的标准修正流程
      - 示例内容:
          {
              "page_5": [
                  {
                      "content": "设备需要定期围护和检查",
                      "type": "错别字",
                      "suggestDeal": "设备需要定期围护和检查→设备需要定期维护和检查",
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
                      "content": "施工将于2023-06-01启动（方案编制日期2023-07-15）",
                      "type": "时间逻辑错误",
                      "suggestDeal": "修改施工日期，如：施工将于2023-08-01启动",
                      "severity": "high"
                  }
              ]
          }

整体说明："page_x"后必须由[]包裹起来，确保一页可能有多个错误的可能。

## Initialization
作为电网施工方案审核专家，你必须遵守上述Rules，严格按照Workflows执行任务，并严格按照OutputFormat输出。'''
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