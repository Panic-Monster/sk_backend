# -*- coding: utf-8 -*-
# @Author  : shaw-lee

from ctypes.wintypes import PINT
import logging
import os
import json
import time
import uuid
from pathlib import Path
import platform  # 导入platform模块
import tempfile
import subprocess
from typing import List
from typing import Optional, Annotated
from owl_admin.ext import redis_cache
from datetime import datetime
from werkzeug.utils import secure_filename
from flask import request, send_from_directory
from pydantic import Field
from typing_extensions import Annotated
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import NotFound
from owl_common.config import OWLConfig
from owl_common.constant import Constants
from owl_common.descriptor.serializer import JsonSerializer
from owl_common.descriptor.validator import FileValidator, QueryValidator, FileUploadValidator
from owl_common.base.model import AjaxResponse, MultiFile
from owl_common.utils import FileUploadUtil, FileUtil, StringUtil
from ... import reg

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
        return output_path
    except Exception as e:
        raise Exception(f"Excel转换失败: {str(e)}")
    finally:
        if excel:
            excel.Quit()
        pythoncom.CoUninitialize()


def convert_document_linux(input_path, output_ext):
    """Linux平台：使用libreoffice转换文档格式"""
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
            
        return output_path
    except Exception as e:
        raise Exception(f"文档转换错误: {str(e)}")


def process_upload_file(file: FileStorage):
    """处理上传文件，根据操作系统选择合适的转换方式"""
    filename = file.filename
    ext = os.path.splitext(filename)[1].lower()
    
    # 不需要转换的格式直接返回原文件
    if ext not in ['.doc', '.xls']:
        return file, filename
    
    # 创建临时文件保存原文件
    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as temp_file:
        file.save(temp_file)
        temp_path = temp_file.name
    
    try:
        # 根据操作系统和文件类型进行转换
        if is_windows():
            if ext == '.doc':
                converted_path = convert_doc_to_docx_windows(temp_path)
                new_ext = '.docx'
            else:  # .xls
                converted_path = convert_xls_to_xlsx_windows(temp_path)
                new_ext = '.xlsx'
        elif is_linux():  # 使用更精确的Linux判断
            if ext == '.doc':
                converted_path = convert_document_linux(temp_path, 'docx')
                new_ext = '.docx'
            else:  # .xls
                converted_path = convert_document_linux(temp_path, 'xlsx')
                new_ext = '.xlsx'
        else:
            raise Exception(f"不支持的操作系统: {get_operating_system()}")
        
        # 创建新的FileStorage对象
        converted_file = FileStorage(
            stream=open(converted_path, 'rb'),
            filename=os.path.splitext(filename)[0] + new_ext
        )
        return converted_file, converted_file.filename
    finally:
        # 清理临时文件
        if os.path.exists(temp_path):
            os.remove(temp_path)
        if 'converted_path' in locals() and os.path.exists(converted_path):
            os.remove(converted_path)
            # 清理临时目录
            try:
                os.rmdir(os.path.dirname(converted_path))
            except OSError:
                # 目录可能不为空，忽略错误
                pass
from owl_common.descriptor.validator import BodyValidator, QueryValidator,PathValidator
from owl_framework.descriptor.permission import HasPerm, PreAuthorize
# @reg.api.route('/common/upload')
# @FileValidator()
# @JsonSerializer()
@reg.api.route("/common/upload", methods=["POST"])
@JsonSerializer()
@FileUploadValidator()
def common_upload(file: List[FileStorage],):
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()

    fs: FileStorage = file[0]
    print(1111111111)
    try:
        pro_path = OWLConfig.profile
        processed_file, processed_filename = process_upload_file(fs)
        resource_path = FileUploadUtil.upload_v2(processed_file, pro_path)
        basename = resource_path.rsplit("/", 1)[-1]
        desc = basename.rsplit(".", 1)[0]
        _id = uuid.uuid4()
        ext = Path(basename).suffix.lstrip(".").lower()

        original_filename = fs.filename
        file_name = {
            "url": resource_path,
            "name": original_filename,
            "desc": desc,
            "id": _id,
            "ext": ext,
            "type": (fs.content_type or ""),
            "size": getattr(fs, "content_length", None) or FileUploadUtil._stream_size(fs.stream),
        }
        resp = AjaxResponse.from_success(data = file_name)
        return resp
    except Exception as e:
        return AjaxResponse.from_error(f"文件上传失败: {str(e)}")


@reg.api.route('/common/uploads')
@FileValidator()
@JsonSerializer()
def common_uploads(files: MultiFile):
    file_names = []
    urls = []
    new_file_names = []
    original_filenames = []
    try:
        for _, file in files.items():
            # 处理文件转换
            processed_file, processed_filename = process_upload_file(file)
            # 上传处理后的文件
            file_name = FileUploadUtil.upload(processed_file, OWLConfig.upload_path)
            file_names.append(file_name)
            url = request.host_url[:-1] + file_name
            urls.append(url)
            new_file_name = FileUploadUtil.get_filename(file_name)
            new_file_names.append(new_file_name)
            original_filenames.append(file.filename)  # 保持原始文件名
        
        ajax_response = AjaxResponse.from_success()
        setattr(ajax_response, "urls", ",".join(urls))
        setattr(ajax_response, "file_names", ",".join(file_names))
        setattr(ajax_response, "new_file_names", ",".join(new_file_names))
        setattr(ajax_response, "original_filenames", ",".join(original_filenames))
        
        return ajax_response
    except Exception as e:
        return AjaxResponse.from_error(f"多文件上传失败: {str(e)}")

# 模板文件在Redis中的存储键前缀
TEMPLATE_KEY_PREFIX = "template:file:"
TEMPLATE_LIST_KEY = "template:files:list"

def bytes_dict_to_str_dict(byte_dict):
    str_dict = {}
    for key, value in byte_dict.items():
        # 字节键解码为字符串
        str_key = key.decode('utf-8')
        # 字节值解码为字符串
        str_value = value.decode('utf-8')
        str_dict[str_key] = str_value
    return str_dict

@reg.api.route('/v7/common/upload_template', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@FileUploadValidator()
def upload_template(file: List[FileStorage],):
    """上传模板文件，保存到本地和Redis"""
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()

    if not file:
        return AjaxResponse.from_error("未找到文件（期望 form-data: file 或 files[]）")

    fs: FileStorage = file[0]
    try:
        pro_path = OWLConfig.profile
        # 处理上传文件
        processed_file, processed_filename = process_upload_file(fs)
        # 上传到模板目录
        resource_path = FileUploadUtil.upload_v2(processed_file, pro_path)
        basename = resource_path.rsplit("/", 1)[-1]
        desc = basename.rsplit(".", 1)[0]
        _id = str(uuid.uuid4())
        ext = Path(basename).suffix.lstrip(".").lower()
        upload_time = int(time.time())
        
        # 计算相对路径（相对于profile目录）
        rel_path = os.path.relpath(resource_path, pro_path).replace("\\", "/")
        
        # 文件信息
        file_info = {
            "id": _id,
            "url": resource_path,
            "rel_path": rel_path,
            "name": fs.filename,
            "desc": desc,
            "ext": ext,
            "type": (fs.content_type or ""),
            "size": getattr(fs, "content_length", None) or FileUploadUtil._stream_size(fs.stream),
            "upload_time": upload_time
        }
        
        # 保存到Redis
        with redis_cache.pipeline() as pipe:
            # 存储文件详情
            pipe.hset(f"{TEMPLATE_KEY_PREFIX}{_id}", mapping=file_info)
            # 添加到文件列表
            pipe.lpush(TEMPLATE_LIST_KEY, _id)
            pipe.execute()
        
        return AjaxResponse.from_success(data=file_info)
    except Exception as e:
        return AjaxResponse.from_error(f"模板文件上传失败: {str(e)}")


@reg.api.route('/v7/common/list_template', methods=['GET', 'OPTIONS'])
@JsonSerializer()
def list_templates():
    """查询所有模板文件"""
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()
    
    try:
        # 获取所有模板文件ID
        template_ids = redis_cache.lrange(TEMPLATE_LIST_KEY, 0, -1)
        # print(template_ids)
        templates = []
        
        for template_id in template_ids:
            # 将字节类型的ID解码为字符串（关键修复）
            if isinstance(template_id, bytes):
                template_id_str = template_id.decode('utf-8')
            else:
                template_id_str = str(template_id)
            # 获取文件详情
            print(f"{TEMPLATE_KEY_PREFIX}{template_id_str}")
            template_info = redis_cache.hgetall(f"{TEMPLATE_KEY_PREFIX}{template_id_str}")
            print(template_info)
            if template_info:
                # 转换数值类型
                if 'size' in template_info:
                    template_info['size'] = int(template_info['size'])
                if 'upload_time' in template_info:
                    template_info['upload_time'] = int(template_info['upload_time'])
                templates.append(template_info)
        
        return AjaxResponse.from_success(data=templates)
    except Exception as e:
        return AjaxResponse.from_error(f"查询模板文件失败: {str(e)}")

@reg.api.route('/v7/common/delete_template', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@BodyValidator()
def delete_template(
    template_id: Annotated[str, Field(
        min_length=1, 
        max_length=64,
        alias="templateId"
    )]
):
    """删除模板文件（从本地和Redis中）"""
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()
    try:
        # 获取文件信息
        template_key = f"{TEMPLATE_KEY_PREFIX}{template_id}"
        print(template_key)
        template_info = redis_cache.hgetall(template_key)
        
        if not template_info:
            return AjaxResponse.from_error("模板文件不存在")
        # 检查并处理rel_path（关键修复）
        template_info_str = bytes_dict_to_str_dict(template_info)
        rel_path = template_info_str.get('rel_path')
        if rel_path is None:
            return AjaxResponse.from_error("模板信息不完整，缺少文件路径")
        
        # 处理字节类型的路径
        if isinstance(rel_path, bytes):
            rel_path = rel_path.decode('utf-8').strip()  # 解码并去除可能的空白
        
        # 检查路径有效性
        if not rel_path:  # 空字符串也视为无效
            return AjaxResponse.from_error("模板文件路径无效")
        
        # 删除本地文件
        file_path = os.path.join(OWLConfig.profile, rel_path)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            os.remove(file_path)
        else:
            # 即使文件不存在，也继续执行Redis删除（可能文件已被手动删除）
            pass
        
        # 从Redis中删除
        with redis_cache.pipeline() as pipe:
            pipe.delete(template_key)
            pipe.lrem(TEMPLATE_LIST_KEY, 0, template_id.encode('utf-8'))
            pipe.execute()
        
        return AjaxResponse.from_success(msg="模板文件删除成功")
    except Exception as e:
        return AjaxResponse.from_error(f"删除模板文件失败: {str(e)}")

@reg.api.route('/common/download')
@QueryValidator()
@JsonSerializer()
def common_download(
    file_name:Annotated[str,Field(min_length=1,max_length=100)],
    delete:Annotated[bool,Field(annotations=bool,default=False)],
):
    # 使用os.path.join确保跨平台路径兼容性
    file_path = os.path.join(OWLConfig.download_path, file_name)
    download_name = f"{int(time.time() * 1000)}{file_name[file_name.index('_') + 1:]}"
    try:
        response = send_from_directory(
            directory=OWLConfig.download_path,
            path=file_name,
            as_attachment=True,
            download_name=download_name,
        )
        if delete and os.path.exists(file_path):
            FileUtil.delete_file(file_path)
    except NotFound as e:
        return AjaxResponse.from_error("文件不存在")
    except Exception as e:
        return AjaxResponse.from_error("下载失败")
    return response


@reg.api.route('/common/download/resource')
@QueryValidator()
@JsonSerializer()
def common_download_resource(
    resource:Annotated[str,Field(annotation=str,min_length=1,max_length=100)]
):
    relative_path = StringUtil.substring_after(resource, Constants.RESOURCE_PREFIX)
    # 使用os.path.join确保跨平台路径兼容性
    download_path = os.path.join(OWLConfig.download_path, relative_path)
    download_name = os.path.basename(download_path)
    try:
        response = send_from_directory(
            directory=OWLConfig.download_path,
            path=relative_path,
            as_attachment=True,
            download_name=download_name,
        )
    except NotFound as e:
        return AjaxResponse.from_error("文件不存在")
    except Exception as e:
        return AjaxResponse.from_error("下载失败")
    return response
