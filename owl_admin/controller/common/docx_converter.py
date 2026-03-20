import os
import platform
import time
import tempfile
import subprocess
from werkzeug.datastructures import FileStorage
from pathlib import Path
from io import BytesIO

# 只有 Windows 才加载
if platform.system() == "Windows":
    import pythoncom
    import win32com.client


def get_operating_system():
    """获取操作系统类型"""
    return platform.system()


def is_windows():
    """判断是否为Windows系统"""
    return get_operating_system() == "Windows"


def is_linux():
    """判断是否为Linux系统"""
    return get_operating_system() == "Linux"


def get_libreoffice_path():
    """获取LibreOffice可执行文件路径（Linux）"""
    possible_paths = [
        "soffice",
        "/usr/bin/soffice",
        "/usr/local/bin/soffice",
        "/opt/libreoffice/program/soffice"
    ]
    for path in possible_paths:
        try:
            # 检查命令是否存在
            subprocess.run(
                [path, "--version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            return path
        except FileNotFoundError:
            continue
    raise Exception("未找到LibreOffice，请确保已安装（Linux需要）")


def convert_doc_to_docx_windows(input_path):
    """Windows平台：使用Word COM接口将doc转换为docx"""
    pythoncom.CoInitialize()
    start = time.perf_counter()
    word = None
    try:
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0

        doc = word.Documents.Open(os.path.abspath(input_path))
        output_dir = tempfile.mkdtemp()
        input_filename = os.path.basename(input_path)
        input_basename = os.path.splitext(input_filename)[0]
        output_path = os.path.join(output_dir, f"{input_basename}.docx")

        doc.SaveAs2(os.path.abspath(output_path), FileFormat=16)  # 16对应docx格式
        doc.Close()
        elapsed = time.perf_counter() - start
        print(f"[耗时] Word 转换 {input_path} -> {output_path} 用时 {elapsed:.3f}s")
        return output_path
    except Exception as e:
        raise Exception(f"Word转换失败: {str(e)}")
    finally:
        if word:
            word.Quit()
        pythoncom.CoUninitialize()


def convert_xls_to_xlsx_windows(input_path):
    """Windows平台：使用Excel COM接口将xls转换为xlsx"""
    pythoncom.CoInitialize()
    start = time.perf_counter()
    excel = None
    try:
        excel = win32com.client.Dispatch("Excel.Application")
        excel.Visible = False
        excel.DisplayAlerts = False

        workbook = excel.Workbooks.Open(os.path.abspath(input_path))
        output_dir = tempfile.mkdtemp()
        input_filename = os.path.basename(input_path)
        input_basename = os.path.splitext(input_filename)[0]
        output_path = os.path.join(output_dir, f"{input_basename}.xlsx")

        workbook.SaveAs(os.path.abspath(output_path), FileFormat=51)  # 51对应xlsx格式
        workbook.Close()
        elapsed = time.perf_counter() - start
        print(f"[耗时] Excel 转换 {input_path} -> {output_path} 用时 {elapsed:.3f}s")
        return output_path
    except Exception as e:
        raise Exception(f"Excel转换失败: {str(e)}")
    finally:
        if excel:
            excel.Quit()
        pythoncom.CoUninitialize()


def convert_document_linux(input_path, output_ext):
    """Linux平台：使用libreoffice转换文档格式"""
    start = time.perf_counter()
    soffice_path = get_libreoffice_path()
    output_dir = tempfile.mkdtemp()

    try:
        cmd = [
            soffice_path,
            "--headless",
            "--convert-to", output_ext,
            "--outdir", output_dir,
            input_path
        ]

        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        if result.returncode != 0:
            raise Exception(f"转换失败: {result.stderr}")

        input_filename = os.path.basename(input_path)
        input_basename = os.path.splitext(input_filename)[0]
        output_filename = f"{input_basename}.{output_ext}"
        output_path = os.path.join(output_dir, output_filename)

        if not os.path.exists(output_path):
            raise Exception("转换后文件未生成")

        elapsed = time.perf_counter() - start
        print(f"[耗时] LibreOffice 转换 {input_path} -> {output_path} 用时 {elapsed:.3f}s")

        return output_path
    except Exception as e:
        raise Exception(f"文档转换错误: {str(e)}")


def process_upload_file(file):
    """处理上传文件或本地文件，根据操作系统选择合适的转换方式"""
    # 处理Path对象的情况
    if isinstance(file, Path):
        filename = file.name
        ext = file.suffix.lower()

        # 创建临时文件并复制内容
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as temp_file:
            with open(file, 'rb') as f:
                temp_file.write(f.read())
            temp_path = temp_file.name
    # 处理FileStorage对象的情况
    elif isinstance(file, FileStorage):
        filename = file.filename
        ext = os.path.splitext(filename)[1].lower()

        # 重置文件流位置，确保每次都能从头读取
        try:
            file.stream.seek(0)
        except Exception:
            pass

        # 创建临时文件保存原文件
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as temp_file:
            file.save(temp_file)
            temp_path = temp_file.name
    else:
        raise TypeError("不支持的文件类型，需要Path或FileStorage对象")

    # 不需要转换的格式直接返回原文件
    if ext not in ['.doc', '.xls']:
        # 返回适当的文件对象
        if isinstance(file, Path):
            return open(file, 'rb'), filename
        else:
            return file, filename

    try:
        if is_windows():
            if ext == '.doc':
                converted_path = convert_doc_to_docx_windows(temp_path)
                new_ext = '.docx'
            else:  # .xls
                converted_path = convert_xls_to_xlsx_windows(temp_path)
                new_ext = '.xlsx'
        elif is_linux():
            if ext == '.doc':
                converted_path = convert_document_linux(temp_path, 'docx')
                new_ext = '.docx'
            else:  # .xls
                converted_path = convert_document_linux(temp_path, 'xlsx')
                new_ext = '.xlsx'
        else:
            raise Exception(f"不支持的操作系统: {get_operating_system()}")

        # 读取文件内容到内存，然后关闭文件句柄，避免文件锁定
        with open(converted_path, 'rb') as f:
            file_content = f.read()

        # 清理临时文件
        print("清理临时文件:")
        print(temp_path, converted_path)

        # 删除原始临时文件
        if os.path.exists(temp_path):
            os.remove(temp_path)

        # 删除转换后的临时文件
        if os.path.exists(converted_path):
            os.remove(converted_path)
            # 清理临时目录
            try:
                os.rmdir(os.path.dirname(converted_path))
            except OSError:
                # 目录可能不为空，忽略错误
                pass

        # 从内存内容创建新的FileStorage对象
        converted_file = FileStorage(
            stream=BytesIO(file_content),
            filename=os.path.splitext(filename)[0] + new_ext
        )

        return converted_file, converted_file.filename

    except Exception as e:
        raise Exception(f"文档转换错误: {str(e)}")


# 调用示例
if __name__ == "__main__":
    file_path = Path('templates', '跨越运行输电线路施工方案模板.doc').resolve()
    try:
        time1 = time.time()
        processed_file, processed_filename = process_upload_file(file_path)
        print(type(processed_file))
        print(f"转换成功: {processed_filename}", time.time() - time1)

    except Exception as e:
        print(f"处理失败: {str(e)}")
