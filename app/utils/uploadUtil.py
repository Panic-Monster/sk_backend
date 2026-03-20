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
def upload_json2xlsx(filename: str, data_dict: dict):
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

    # 构建MinIO存储路径（相对路径，不包含app/static前缀）
    date_path = datetime.datetime.now().strftime('%Y/%m/%d')
    # 从session获取folder_id
    try:
        folder_id = session.get('folder_id', '')
        if not folder_id:
            folder_id = str(uuid.uuid4())
            session['folder_id'] = folder_id
    except Exception:
        folder_id = str(uuid.uuid4())
    minio_file_path = f"/{date_path}/{folder_id}/{filename}".replace("\\", "/")
    # 保存在minio中
    try:
        minio_object = MinioClient(endpoint=app_config.MINIO_ENDPOINT,
                                   access_key=app_config.MINIO_ACCESS_KEY,
                                   secret_key=app_config.MINIO_SECRET_KEY)
        minio_object.upload_file(app_config.MINIO_BUCKET_NAME, file_path, minio_file_path, filename)
    except Exception as e:
        print(f"上传到MinIO失败: {e}")
    
    # 返回相对路径
    return filename


# markdown字符串上传为markdown文件
def upload_markdown(filename: str, markdown_content: str):
    # 生成存储路径：app/static/filename
    dir_path = Path('app/static').resolve()
    os.makedirs(dir_path, exist_ok=True)

    # 保存markdown文件
    file_path = os.path.join(dir_path, filename)
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(markdown_content)
    
    # 构建MinIO存储路径（相对路径，不包含app/static前缀）
    date_path = datetime.datetime.now().strftime('%Y/%m/%d')
    # 从session获取folder_id
    try:
        folder_id = session.get('folder_id', '')
        if not folder_id:
            folder_id = str(uuid.uuid4())
            session['folder_id'] = folder_id
    except Exception:
        folder_id = str(uuid.uuid4())
    minio_file_path = f"/{date_path}/{folder_id}/{filename}".replace("\\", "/")
    # 保存在minio中
    try:
        minio_object = MinioClient(endpoint=app_config.MINIO_ENDPOINT,
                                   access_key=app_config.MINIO_ACCESS_KEY,
                                   secret_key=app_config.MINIO_SECRET_KEY)
        minio_object.upload_file(app_config.MINIO_BUCKET_NAME, file_path, minio_file_path, filename)
    except Exception as e:
        print(f"上传到MinIO失败: {e}")
        
    return filename