import subprocess
import tempfile
import uuid
from typing import List

from werkzeug.datastructures import FileStorage

from app.utils.zip_tools import handle_zip_upload, process_one_file
from owl_common.base.model import AjaxResponse
from owl_common.config import OWLConfig
from owl_common.constant import Constants
from owl_common.descriptor.serializer import JsonSerializer
from owl_common.descriptor.validator import FileUploadValidator, BodyValidator
from owl_common.utils import FileUploadUtil

from typing import Optional, Annotated
from pydantic import Field
from pathlib import Path
import os
from werkzeug.exceptions import NotFound
from flask import send_from_directory, request

from .docx_converter import process_upload_file
from ... import reg

# 附件下载和上传方法

@reg.api.route('/v7/common/upload', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@FileUploadValidator()
def common_upload(file: List[FileStorage],):
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()

    fs: FileStorage = file[0]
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


@reg.api.route('/v7/common/uploads', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@FileUploadValidator()
def common_uploads(file: List[FileStorage]):
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()

    if not file:
        return AjaxResponse.from_error("未找到文件（期望 form-data: file 或 files[]）")

    pro_path = OWLConfig.profile
    results: List[dict] = []
    partial_errors: List[dict] = []

    for idx, fs in enumerate(file):
        try:
            # 文件转换 doc转docx
            processed_file, processed_filename = process_upload_file(fs)
            resource_path = FileUploadUtil.upload_v2(processed_file, pro_path)
            basename = resource_path.rsplit("/", 1)[-1]
            desc = basename.rsplit(".", 1)[0]
            _id = uuid.uuid4()
            ext = Path(basename).suffix.lstrip(".").lower()

            result_item = {
                "url": resource_path,
                "name": fs.filename,
                "desc": desc,
                "id": _id,
                "ext": ext,
                "type": (fs.content_type or ""),
                "size": getattr(fs, "content_length", None) or FileUploadUtil._stream_size(fs.stream),
            }
            results.append(result_item)
        except Exception as e:
            partial_errors.append({
                "index": idx,
                "name": getattr(fs, "filename", ""),
                "error": str(e)
            })
    # 全失败
    if not results:
        return AjaxResponse.from_error("文件上传失败: 全部文件处理失败")
    # 全成功
    if not partial_errors:
        return AjaxResponse.from_success(data=results)

    # 部分成功：保持 data = 列表；同时附带一个 partial_errors 字段，前端可选展示
    resp = AjaxResponse.from_success(data=results)
    setattr(resp, "partial_errors", partial_errors)
    return resp


@reg.api.route('/common/upload/zip', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@FileUploadValidator()
def common_upload_zip(file: List[FileStorage],):
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()

    if not file:
        return AjaxResponse.from_error("未找到文件（期望 form-data: file 或 files[]）")

    pro_path = OWLConfig.profile
    results: List[dict] = []
    partial_errors: List[dict] = []

    for idx, fs in enumerate(file):
        try:
            filename_lower = (fs.filename or "").lower()
            ctype_lower = (fs.content_type or "").lower()
            is_zip = filename_lower.endswith(".zip") or "zip" in ctype_lower

            if is_zip:
                # 处理ZIP压缩方法
                items = handle_zip_upload(fs, pro_path)
                results.extend(items)
            else:
                results.append(process_one_file(fs, pro_path))

        except Exception as e:
            partial_errors.append({
                "index": idx,
                "name": getattr(fs, "filename", ""),
                "error": str(e),
            })

    if not results:
        return AjaxResponse.from_error("文件上传失败: 全部文件处理失败")

    if not partial_errors:
        return AjaxResponse.from_success(data=results)

    resp = AjaxResponse.from_success(data=results)
    setattr(resp, "partial_errors", partial_errors)
    return resp


@reg.api.route('/v7/common/download', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@BodyValidator()
def common_download(
    # 仅接受“相对 profile 根目录”的路径；允许前端传入形如 "/2025/09/07/xxx.docx"
    path: Annotated[str, Field(min_length=1, max_length=512)],
    name: Annotated[Optional[str], Field(default=None, max_length=255)] = None,
):
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()
    try:
        # base_dir 例如：
        #   Windows: D:/owl/uploadPath
        #   Linux  : /home/files
        base_dir = os.path.abspath(OWLConfig.profile)

        raw = (path or "").strip()
        if not raw:
            return AjaxResponse.from_error("非法路径参数")

        # 1) 统一分隔符，删除前置斜杠，强制当作“相对路径”
        #    "/2025/.." -> "2025/.."
        rel = raw.replace("\\", "/").lstrip("/")

        # 2) 简单防御：拒绝包含冒号（避免误把 "E:/..." 拼接导致忽略 base_dir）
        if ":" in rel:
            return AjaxResponse.from_error("非法路径参数")

        # 3) 规范化，防目录穿越
        rel = os.path.normpath(rel)          # "2025/../a" -> "a"
        if rel in ("", ".", "/"):
            return AjaxResponse.from_error("非法路径参数")
        # 仍阻止以 ".." 开头的相对路径
        if rel.startswith(".."):
            return AjaxResponse.from_error("非法路径参数")

        # 4) 拼接到 base_dir 并再次防护（避免前缀碰撞）
        abs_path = os.path.abspath(os.path.join(base_dir, rel))
        if os.path.commonpath([abs_path, base_dir]) != base_dir:
            return AjaxResponse.from_error("非法路径参数")

        # 5) 校验存在性
        if not (os.path.exists(abs_path) and os.path.isfile(abs_path)):
            return AjaxResponse.from_error("文件不存在")

        # 6) 下载名
        download_name = (name or os.path.basename(abs_path)).strip() or os.path.basename(abs_path)

        # 7) 返回文件
        return send_from_directory(
            directory=base_dir,
            path=rel.replace("\\", "/"),
            as_attachment=True,
            download_name=download_name,
        )

    except Exception as e:
        return AjaxResponse.from_error(f"下载失败: {e}")

