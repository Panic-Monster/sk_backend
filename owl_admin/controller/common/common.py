import os
import uuid
from pathlib import Path
from typing import List
from typing import Optional, Annotated
import time
from flask import send_from_directory, request, Response, redirect, session
from pydantic import Field
from werkzeug.datastructures import FileStorage
from owl_admin.ext import redis_cache
from app.utils.zip_tools import handle_zip_upload, process_one_file
from owl_common.base.model import AjaxResponse
from owl_common.config import OWLConfig
from owl_common.descriptor.serializer import JsonSerializer
from owl_common.descriptor.validator import FileUploadValidator, BodyValidator
from owl_common.utils import FileUploadUtil
from app.utils.redisManager import RedisManager
from .docx_converter import process_upload_file
from ... import reg
from configs import app_config


# 附件下载和上传方法

@reg.api.route('/v7/common/upload', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@FileUploadValidator()
def common_upload(file: List[FileStorage]):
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
        resp = AjaxResponse.from_success(data=file_name)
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
        return AjaxResponse.from_error("未找到文件（期望 form-data: file 或 files[])")

    # 从Redis中获取folder_id
    folder_id = ''
    try:
        # 从Redis中获取folder_id
        folder_id = RedisManager.get(f"folder_id") or ''
    except Exception as e:
        print(f"从Redis获取folder_id失败: {e}")
    
    if not folder_id:
        return AjaxResponse.from_error("会话ID过期,请刷新获取会话ID")

    pro_path = OWLConfig.profile
    results: List[dict] = []
    partial_errors: List[dict] = []

    for idx, fs in enumerate(file):
        try:
            # 文件转换 doc转docx
            processed_file, processed_filename = process_upload_file(fs)
            resource_path = FileUploadUtil.upload_v2(processed_file, pro_path, folder_id=folder_id)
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


@reg.api.route('/v7/common/get_url', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@BodyValidator()
def common_get_url(path: Annotated[str, Field(min_length=1, max_length=512)]):
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()

    if not path:
        return AjaxResponse.from_error("未找到文件（期望 form-data: path 或 files[]）")

    minio_object = MinioClient(endpoint=app_config.MINIO_ENDPOINT, access_key=app_config.MINIO_ACCESS_KEY,
                               secret_key=app_config.MINIO_SECRET_KEY, secure=False)
    url = minio_object.get_modle_url(app_config.MINIO_BUCKET_NAME, path)

    # 部分成功：保持 data = 列表；同时附带一个 partial_errors 字段，前端可选展示
    resp = AjaxResponse.from_success(data=url)
    return resp


@reg.api.route('/common/upload/zip', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@FileUploadValidator()
def common_upload_zip(*, file: List[FileStorage]):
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


@reg.api.route('/v7/common/upload-images', methods=['POST', 'OPTIONS'])
@JsonSerializer()
@FileUploadValidator()
def upload_images(file: List[FileStorage]):
    if request.method == 'OPTIONS':
        return AjaxResponse.from_success()

    if not file:
        return AjaxResponse.from_error("未找到文件（期望 form-data: file 或 files[]）")

    # 使用指定的图片上传路径
    image_path = '/home/imgs/'
    # 确保目录存在
    os.makedirs(image_path, exist_ok=True)

    results: List[dict] = []
    partial_errors: List[dict] = []

    for idx, fs in enumerate(file):
        try:
            # 检查是否为图片文件
            ext = Path(fs.filename).suffix.lstrip(".").lower()
            if ext not in ['jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp']:
                partial_errors.append({
                    "index": idx,
                    "name": fs.filename,
                    "error": f"不支持的图片格式: {ext}"
                })
                continue

            processed_file, processed_filename = process_upload_file(fs)
            resource_path = FileUploadUtil.upload_v2(processed_file, image_path)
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
        return AjaxResponse.from_error("图片上传失败: 全部图片处理失败")
    # 全成功
    if not partial_errors:
        return AjaxResponse.from_success(data=results)

    # 部分成功：保持 data = 列表；同时附带一个 partial_errors 字段，前端可选展示
    resp = AjaxResponse.from_success(data=results)
    setattr(resp, "partial_errors", partial_errors)
    return resp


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
def upload_template(file: List[FileStorage], ):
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
        rel = os.path.normpath(rel)  # "2025/../a" -> "a"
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
        minio_object = MinioClient(endpoint=app_config.MINIO_ENDPOINT, access_key=app_config.MINIO_ACCESS_KEY,
                                   secret_key=app_config.MINIO_SECRET_KEY, secure=False)
        try:
            stat = minio_object.minio_stat_object(app_config.MINIO_BUCKET_NAME, rel)
        except Exception as e:
            print(e)
            return AjaxResponse.from_error(f"文件不存在")
        minio_url = minio_object.get_modle_url(app_config.MINIO_BUCKET_NAME, rel)
        return redirect(minio_url)
        # 7) 返回文件
        # return send_from_directory(
        #     directory=base_dir,
        #     path=rel.replace("\\", "/"),
        #     as_attachment=True,
        #     download_name=download_name,
        # )

    except Exception as e:
        return AjaxResponse.from_error(f"下载失败: {e}")

