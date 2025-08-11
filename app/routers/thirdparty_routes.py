import logging

from flask import request, send_file, jsonify, Blueprint
import uuid
import json
import subprocess
import platform
from pathlib import Path
from tempfile import NamedTemporaryFile
import requests
import os
from docx2pdf import convert

logger = logging.getLogger("thirdparty_routes")

bp = Blueprint('thirdparty', __name__, url_prefix='/v7')

@bp.route('/word_to_pdf', methods=['POST'])
def word_pdf():
    try:

        file_url = request.form.get('file_url')
        if not file_url:
            return jsonify({'error': '缺少文件地址'}), 400

        # 下载file_url到本地临时文件
        with NamedTemporaryFile(delete=False, suffix='.docx') as tmp_file:
            response = requests.get(file_url, timeout=30)
            response.raise_for_status()
            tmp_file.write(response.content)
            tmp_file_path = tmp_file.name
        pdf_path = str(tmp_file_path).replace('.docx', '.pdf')
        word_to_pdf(str(tmp_file_path), pdf_path)
        # 删除临时文件
        import os
        os.unlink(tmp_file_path)

        # 返回Word文档
        return send_file(
            pdf_path,
            as_attachment=False,
            download_name='审核方案.pdf',
            mimetype='application/pdf'
        )

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/convert_to_word', methods=['POST'])
def convert_to_word():
    add_comment_to_paragraph()
    """带批注的Word文档"""
    try:
        # 获取POST请求中的HTML内容
        content = request.form.get('content')
        file_url = request.form.get('file_url')
        if not content:
            return jsonify({'error': '缺少审核内容'}), 400

        # 下载file_url到本地临时文件
        with NamedTemporaryFile(delete=False, suffix='.docx') as tmp_file:
            response = requests.get(file_url, timeout=30)
            response.raise_for_status()
            tmp_file.write(response.content)
            tmp_file_path = tmp_file.name

        # docx_name_prefix = '高速公路专项施工方案1'
        # # docx_name_prefix = '高速公路专项施工方案'
        # docx_path = Path(f'static/test1/', f'{docx_name_prefix}.docx').resolve()
        # 生成带批注的新文档
        output_path = Path(f'审核方案_带批注_{str(uuid.uuid4())}.docx').resolve()
        # 转换为Word文档
        add_comment_libreoffice(tmp_file_path, content, output_path)

        # 删除临时文件
        import os
        os.unlink(tmp_file_path)

        # 返回Word文档
        return send_file(
            output_path,
            as_attachment=True,
            download_name='审核方案.docx',
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )

    except Exception as e:
        return jsonify({'error': str(e)}), 500

def check_libreoffice_service(port=2002):
    """检查LibreOffice服务是否已经在指定端口启动"""
    try:
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        result = sock.connect_ex(('localhost', port))
        sock.close()
        return result == 0
    except Exception as e:
        logger.error(f"检查LibreOffice服务状态失败: {e}")
        return False


def add_comment_to_paragraph():
    pf = platform.system()
    if "Linux" not in pf:
        logger.info("当前系统不是Linux，跳过LibreOffice目录添加")
        return

    logger.info("正在使用LibreOffice添加目录...")

    # 检查LibreOffice是否已安装
    try:
        subprocess.run(['soffice', '--version'], capture_output=True, check=True, timeout=10)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
        logger.info("LibreOffice未安装或不可用，跳过目录添加")
        return

    # 检查LibreOffice服务是否已经启动
    if check_libreoffice_service(2002):
        logger.info("LibreOffice服务已经在端口2002启动，跳过启动步骤")
        return
    elif check_libreoffice_service(2003):
        logger.info("LibreOffice服务已经在端口2003启动，跳过启动步骤")
        return
    else:
        logger.info("LibreOffice服务未启动，开始启动服务...")

    try:
        # 启动LibreOffice服务（增加超时时间）
        logger.info("启动LibreOffice服务...")
        try:
            # 使用更长的超时时间和更好的参数
            subprocess.run([
                'soffice',
                '--headless',
                '--accept=socket,host=localhost,port=2002;urp;StarOffice.ComponentContext',
                '--nofirststartwizard'
            ], capture_output=True, timeout=30)

            # 等待服务启动
            logger.info("等待服务启动...")
            import time
            time.sleep(10)  # 增加等待时间

            # 检查服务是否成功启动
            if check_libreoffice_service(2002):
                logger.info("LibreOffice服务在端口2002启动成功")
            else:
                logger.info("LibreOffice服务启动失败，端口2002不可用")
                return

        except subprocess.TimeoutExpired:
            logger.info("LibreOffice服务启动超时，尝试使用备用方法")
            # 尝试使用不同的端口
            try:
                subprocess.run([
                    'soffice',
                    '--headless',
                    '--accept=socket,host=localhost,port=2003;urp;StarOffice.ComponentContext',
                    '--nofirststartwizard'
                ], capture_output=True, timeout=30)
                import time
                time.sleep(10)

                if check_libreoffice_service(2003):
                    logger.info("LibreOffice服务在端口2003启动成功")
                else:
                    logger.info("备用端口也启动失败，跳过LibreOffice目录添加")
                    return

            except subprocess.TimeoutExpired:
                logger.info("备用端口也启动失败，跳过LibreOffice目录添加")
                return

    except subprocess.TimeoutExpired:
        logger.info("LibreOffice操作超时")


def add_comment_libreoffice(doc_path, result, output_path=None):
    import uno
    from com.sun.star.beans import PropertyValue
    import re

    # 检测可用的LibreOffice服务端口
    available_port = None
    if check_libreoffice_service(2002):
        available_port = 2002
        logger.info("连接到LibreOffice服务端口2002")
    elif check_libreoffice_service(2003):
        available_port = 2003
        logger.info("连接到LibreOffice服务端口2003")
    else:
        raise RuntimeError("LibreOffice服务未启动，请先启动服务")

    # 连接到 LibreOffice
    local_context = uno.getComponentContext()
    resolver = local_context.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local_context
    )
    ctx = resolver.resolve(f"uno:socket,host=localhost,port={available_port};urp;StarOffice.ComponentContext")
    smgr = ctx.ServiceManager
    desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)

    # 打开文档
    url = uno.systemPathToFileUrl(str(doc_path))
    doc = desktop.loadComponentFromURL(
        url, "_blank", 0, tuple([PropertyValue()])
    )

    # 查找文本并添加批注
    result_dict = json.loads(result)

    # 更精确的目录检测和跳过机制
    def is_in_toc_region(text_cursor):
        """检查文本光标是否在目录区域内"""
        try:
            # 获取光标所在的段落
            para_cursor = text_cursor.getText().createTextCursorByRange(text_cursor)
            para_cursor.gotoStartOfParagraph(False)
            para_cursor.gotoEndOfParagraph(True)

            # 获取段落文本
            para_text = para_cursor.getString()

            # 检查是否是目录相关文本
            toc_keywords = ['目录', 'CONTENTS', '目 录', '目    录', 'TOC']
            if any(keyword in para_text for keyword in toc_keywords):
                return True

            # 检查段落格式特征（目录通常有特殊格式）
            try:
                # 检查段落样式
                para_props = para_cursor.getPropertySetInfo()
                if para_props.hasPropertyByName("ParaStyleName"):
                    style_name = para_cursor.getPropertyValue("ParaStyleName")
                    if "toc" in style_name.lower() or "目录" in style_name:
                        return True
            except:
                pass

            # 检查是否包含页码模式（如 "1" 或 "..."）
            if re.search(r'\d+\s*\.{2,}\s*\d+', para_text):
                return True

            # 检查是否包含章节编号模式（如 "1.1", "第一章" 等）
            if re.search(r'^\d+\.\d+', para_text.strip()) or re.search(r'^第[一二三四五六七八九十\d]+章',
                                                                       para_text.strip()):
                # 如果段落很短且包含页码，可能是目录项
                if len(para_text.strip()) < 50 and re.search(r'\d+$', para_text.strip()):
                    return True

            return False

        except Exception as e:
            logger.error(f"检查目录区域时出错: {e}")
            return False

    def safe_add_annotation(doc, text_range, annotation_text):
        """安全地添加批注，避免UNO错误"""
        try:
            # 验证文本范围是否有效
            if not text_range:
                logger.info("文本范围无效，跳过批注添加")
                return False

            # 获取文本对象
            text_obj = text_range.getText()
            if not text_obj:
                logger.info("无法获取文本对象，跳过批注添加")
                return False

            # 创建批注
            try:
                annotation = doc.createInstance("com.sun.star.text.TextField.Annotation")
                if not annotation:
                    logger.info("无法创建批注对象")
                    return False

                # 设置批注内容
                annotation.Content = annotation_text
                annotation.Author = "智能体"

                # 方法1：直接在文本范围插入批注
                try:
                    text_obj.insertTextContent(text_range, annotation, False)
                    return True
                except Exception as method1_error:
                    logger.error(f"方法1失败: {method1_error}")

                # 方法2：使用文本光标插入批注
                try:
                    text_cursor = text_obj.createTextCursorByRange(text_range)
                    text_obj.insertTextContent(text_cursor, annotation, False)
                    return True
                except Exception as method2_error:
                    logger.error(f"方法2失败: {method2_error}")

                # 方法3：在文本范围开始位置插入批注
                try:
                    start_pos = text_range.getStart()
                    new_cursor = text_obj.createTextCursorByRange(start_pos)
                    text_obj.insertTextContent(new_cursor, annotation, False)
                    return True
                except Exception as method3_error:
                    logger.error(f"方法3失败: {method3_error}")

                # 方法4：在文本范围结束位置插入批注
                try:
                    end_pos = text_range.getEnd()
                    new_cursor = text_obj.createTextCursorByRange(end_pos)
                    text_obj.insertTextContent(new_cursor, annotation, False)
                    return True
                except Exception as method4_error:
                    logger.error(f"方法4失败: {method4_error}")

                logger.info("所有批注插入方法都失败了")
                return False

            except Exception as annotation_error:
                logger.error(f"创建批注对象时出错: {annotation_error}")
                return False

        except Exception as e:
            logger.error(f"添加批注时发生错误: {e}")
            return False

    # 处理每个需要添加批注的项目
    for items in result_dict.values():
        for item in items:
            try:
                search = doc.createSearchDescriptor()
                search.SearchString = item['content']
                search.SearchCaseSensitive = False  # 不区分大小写
                search.SearchWords = True  # 只搜索完整单词

                found = doc.findFirst(search)
                annotation_count = 0
                max_annotations = 10  # 限制每个文本的批注数量，避免无限循环

                while found and annotation_count < max_annotations:
                    try:
                        if is_in_toc_region(found):
                            logger.info(f"跳过目录区域内的文本: '{item['content']}'")
                        else:
                            # 直接使用找到的文本范围添加批注
                            if safe_add_annotation(doc, found, item['suggestDeal']):
                                logger.info(f"批注已添加到: '{item['content']}'")
                                annotation_count += 1
                            else:
                                logger.info(f"批注添加失败: '{item['content']}'")

                        # 继续查找下一个匹配项
                        try:
                            found = doc.findNext(found.End, search)
                        except Exception as next_error:
                            logger.error(f"查找下一个匹配项时出错: {next_error}")
                            break

                    except Exception as process_error:
                        logger.error(f"处理文本时出错: {process_error}")
                        # 尝试继续查找下一个匹配项
                        try:
                            found = doc.findNext(found.End, search)
                        except:
                            break

            except Exception as search_error:
                logger.error(f"搜索文本时出错: '{item['content']}' - {search_error}")
                continue

    # 保存文档
    if output_path:
        try:
            output_url = uno.systemPathToFileUrl(str(output_path))
            properties = []
            prop = PropertyValue()
            prop.Name = "FilterName"
            prop.Value = "MS Word 2007 XML"
            properties.append(prop)
            doc.storeToURL(output_url, tuple(properties))
            logger.info(f"文档已保存至: {output_path}")
        except Exception as save_error:
            logger.error(f"保存文档时出错: {save_error}")
            # 尝试使用默认格式保存
            try:
                doc.storeToURL(output_url, tuple([]))
                logger.info(f"使用默认格式保存文档成功: {output_path}")
            except Exception as default_save_error:
                logger.error(f"默认格式保存也失败: {default_save_error}")
                raise
    else:
        logger.info("未指定输出路径，修改未保存。")

    # 关闭文档
    try:
        doc.close(True)
    except Exception as close_error:
        logger.error(f"关闭文档时出错: {close_error}")
        # 强制关闭
        try:
            doc.dispose()
        except:
            pass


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
                logger.error(f"docx2pdf 转换失败，尝试备用方法: {e}")
                # 方法2: 使用 win32com 直接操作 Word
                try:
                    import win32com.client
                    import time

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
                        logger.error(f"Word COM 转换失败: {inner_e}")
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
                        # 给系统一些时间来清理
                        time.sleep(1)

                except ImportError:
                    logger.info("win32com 不可用，尝试使用 LibreOffice")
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
        logger.error(f"Word转PDF失败: {e}")
        raise


