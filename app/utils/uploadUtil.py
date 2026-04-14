import json
from pathlib import Path
import datetime
from flask import session

import pandas as pd
import os
import uuid

from configs import app_config
from owl_common.utils import FileUploadUtil
from owl_common.minio_api import MinioClient



# 添加类型
def join_type_name(value, type_name):
        if isinstance(value, list):
            res = [item for pair in zip(value, [type_name] * len(value)) for item in pair]
            return res
        elif isinstance(value, str) or isinstance(value, int) or isinstance(value, float):
            return [value, type_name]
        elif value is None:
            return []
        else:
            print('[ignore] union_value error =', type_name, value)
            return []

# 填空 提取 推理 计算 绘图 默认
def upload_json2xlsx(filename: str, data_dict: dict, folder_id: str = "default", session_id: str = None):
    result = {}
    col_count = 0
    for type_name, type_data in data_dict.items():
        for k, v in type_data.items():
            type_value = join_type_name(v, type_name)
            result[k] = [*result[k], *type_value] if k in result else [k, *type_value]
            if len(result[k]) > col_count:
                col_count = len(result[k])
    
    rows = list(result.values())
    headers = [f'参数值{i//2+1}' if i%2 == 0 else f'参数类型{i//2+1}' for i in range(col_count-1)]
    headers.insert(0, '参数名称')
    
    # 转换为DataFrame
    df = pd.DataFrame(rows, columns=headers)
    
    # 生成存储路径：app/static/filename
    dir_path = Path('app/static').resolve()
    os.makedirs(dir_path, exist_ok=True)
    file_path = os.path.join(dir_path, filename)

    # 使用openpyxl引擎保存Excel文件
    df.to_excel(file_path, index=False, sheet_name="Sheet1", engine="openpyxl")

    # 生成文件ID
    file_uuid = str(uuid.uuid4())
    
    # 构建MinIO存储路径（相对路径，不包含app/static前缀）
    date_path = datetime.datetime.now().strftime('%Y/%m/%d')
    minio_file_path = f"/{date_path}/{folder_id}/{filename}".replace("\\", "/")
    
    # 生成相对路径
    resource_path = f"/static/{date_path}/{folder_id}/{filename}".replace("\\", "/")
    
    # 保存文件记录到数据库
    try:
        from app.services.file_storage_service import FileStorageService
        # 获取文件大小
        file_size = os.path.getsize(file_path)
        # 获取文件扩展名
        file_extension = os.path.splitext(filename)[1].lstrip('.').lower()
        # 创建文件记录
        FileStorageService.create_file_record(
            id=file_uuid,  # 使用生成的UUID作为主键
            folder_id=folder_id,  # 使用传入的folder_id
            file_name=filename,  # 文件原始名
            file_path=resource_path,  # 文件路径
            file_size=file_size,  # 文件大小
            file_extension=file_extension,  # 文件扩展名
            transfer_status="pending"  # 远程传输状态为pending
        )
        print(f"文件记录已保存到数据库: {file_uuid}")
    except Exception as db_error:
        print(f"保存文件记录失败: {db_error}")
    
    # 保存在minio中
    try:
        minio_object = MinioClient(endpoint=app_config.MINIO_ENDPOINT,
                                   access_key=app_config.MINIO_ACCESS_KEY,
                                   secret_key=app_config.MINIO_SECRET_KEY)
        upload_result = minio_object.upload_file(app_config.MINIO_BUCKET_NAME, file_path, minio_file_path, file_uuid, session_id)
        if upload_result == True:
            # 上传成功，更新数据库状态为success
            try:
                from app.services.file_storage_service import FileStorageService
                FileStorageService.update_transfer_status(file_uuid, 'success')
                print(f"文件传输状态已更新为success: {file_uuid}")
            except Exception as db_error:
                print(f"更新文件传输状态失败: {str(db_error)}")
        else:
            # 上传失败，更新数据库状态为failed
            try:
                from app.services.file_storage_service import FileStorageService
                FileStorageService.update_transfer_status(file_uuid, 'failed')
                print(f"文件传输状态已更新为failed: {file_uuid}")
            except Exception as db_error:
                print(f"更新文件传输状态失败: {str(db_error)}")
    except Exception as e:
        print(f"上传到MinIO失败: {e}")
        # 上传异常，更新数据库状态为failed
        try:
            from app.services.file_storage_service import FileStorageService
            FileStorageService.update_transfer_status(file_uuid, 'failed')
            print(f"文件传输状态已更新为failed: {file_uuid}")
        except Exception as db_error:
            print(f"更新文件传输状态失败: {str(db_error)}")
    
    # 返回相对路径
    return filename


# markdown字符串上传为markdown文件
def upload_markdown(filename: str, markdown_content: str, session_id: str = None):
    # 生成存储路径：app/static/filename
    dir_path = Path('app/static').resolve()
    os.makedirs(dir_path, exist_ok=True)

    # 保存markdown文件
    md_file_path = os.path.join(dir_path, filename)
    with open(md_file_path, 'w', encoding='utf-8') as f:
        f.write(markdown_content)

    # 生成.txt版本的文件名和路径
    txt_filename = filename.rsplit('.', 1)[0] + '.txt' if '.' in filename else filename + '.txt'
    txt_file_path = os.path.join(dir_path, txt_filename)
    
    # 保存txt文件
    with open(txt_file_path, 'w', encoding='utf-8') as f:
        f.write(markdown_content)
    
    # 生成文件ID
    file_uuid = str(uuid.uuid4())
    
    # 构建MinIO存储路径（相对路径，不包含app/static前缀）
    date_path = datetime.datetime.now().strftime('%Y/%m/%d')
    # 从session获取folder_id
    try:
        folder_id = session.get('folder_id', '')
        if not folder_id:
            # 如果session中没有folder_id，使用默认值
            folder_id = "default"
    except Exception as e:
        # 异常情况下使用默认值，并记录日志
        print(f"从session获取folder_id失败: {e}")
        folder_id = "default"
    
    # 构建MinIO存储路径（使用.txt文件名）
    minio_file_path = f"/{date_path}/{folder_id}/{txt_filename}".replace("\\", "/")
    
    # 生成相对路径（使用原始文件名）
    resource_path = f"/static/{date_path}/{folder_id}/{filename}".replace("\\", "/")
    
    # 保存文件记录到数据库
    try:
        from app.services.file_storage_service import FileStorageService
        # 获取文件大小
        file_size = os.path.getsize(md_file_path)
        # 获取文件扩展名（使用原始扩展名）
        file_extension = os.path.splitext(filename)[1].lstrip('.').lower()
        # 创建文件记录
        FileStorageService.create_file_record(
            id=file_uuid,  # 使用生成的UUID作为主键
            folder_id=folder_id,  # 使用session中的folder_id
            file_name=filename,  # 文件原始名
            file_path=resource_path,  # 文件路径
            file_size=file_size,  # 文件大小
            file_extension=file_extension,  # 文件扩展名
            transfer_status="pending"  # 远程传输状态为pending
        )
        print(f"文件记录已保存到数据库: {file_uuid}")
    except Exception as db_error:
        print(f"保存文件记录失败: {db_error}")
    
    # 保存在minio中
    try:
        minio_object = MinioClient(endpoint=app_config.MINIO_ENDPOINT,
                                   access_key=app_config.MINIO_ACCESS_KEY,
                                   secret_key=app_config.MINIO_SECRET_KEY)
        upload_result = minio_object.upload_file(app_config.MINIO_BUCKET_NAME, file_path, minio_file_path, file_uuid, session_id)
        if upload_result == True:
            # 上传成功，更新数据库状态为success
            try:
                from app.services.file_storage_service import FileStorageService
                FileStorageService.update_transfer_status(file_uuid, 'success')
                print(f"文件传输状态已更新为success: {file_uuid}")
            except Exception as db_error:
                print(f"更新文件传输状态失败: {str(db_error)}")
        else:
            # 上传失败，更新数据库状态为failed
            try:
                from app.services.file_storage_service import FileStorageService
                FileStorageService.update_transfer_status(file_uuid, 'failed')
                print(f"文件传输状态已更新为failed: {file_uuid}")
            except Exception as db_error:
                print(f"更新文件传输状态失败: {str(db_error)}")
    except Exception as e:
        print(f"上传到MinIO失败: {e}")
        # 上传异常，更新数据库状态为failed
        try:
            from app.services.file_storage_service import FileStorageService
            FileStorageService.update_transfer_status(file_uuid, 'failed')
            print(f"文件传输状态已更新为failed: {file_uuid}")
        except Exception as db_error:
            print(f"更新文件传输状态失败: {str(db_error)}")
        
    return filename