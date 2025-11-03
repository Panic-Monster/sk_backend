import logging
import os
import uuid

import requests
from docx import Document

from configs import app_config

logger = logging.getLogger(__name__)
_ALLOWED_IMG_EXT = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg')

unit_keys = ["建设管理单位名称", "设计单位名称", "监理单位名称", "施工单位名称", "运行单位名称"]

wire_keys = ["导线型号", "导线总截面", "导线外径", "导线弹性模量", "导线膨胀系数",
             "导线计算重量", "导线额定拉断力", "导线安全系数", "导线最大使用应力", "导线平均使用应力"]

ground_keys = ["地线型号", "地线总截面", "地线外径", "地线弹性模量", "地线膨胀系数",
               "地线计算重量", "地线额定拉断力", "地线安全系数", "地线最大使用应力", "地线平均使用应力"]

cable_all_keys = ["光缆1型号", "光缆1总截面", "光缆1外径", "光缆1弹性模量", "光缆1膨胀系数",
                  "光缆1计算重量", "光缆1额定拉断力", "光缆1安全系数", "光缆1最大使用应力",
                  "光缆1平均使用应力",
                  "光缆2型号", "光缆2总截面", "光缆2外径", "光缆2弹性模量", "光缆2膨胀系数",
                  "光缆2计算重量", "光缆2额定拉断力", "光缆2安全系数", "光缆2最大使用应力",
                  "光缆2平均使用应力"]

cable_keys = ["光缆型号", "光缆总截面", "光缆外径", "光缆弹性模量", "光缆膨胀系数",
              "光缆计算重量", "光缆额定拉断力", "光缆安全系数", "光缆最大使用应力",
              "光缆平均使用应力"]

OCR_CONFIG = {
    "跨输电线": {
        "design_spec_v2": [*unit_keys, *wire_keys, *ground_keys, *cable_all_keys]
    },
    "跨高速": {
        "gao_su_design_spec_v2": [*unit_keys, *wire_keys, *ground_keys, *cable_all_keys],
        "gao_su_tower_detail_v6": ["跨越高速起始桩桩型",
                                   "跨越高速终止桩桩型",
                                   "跨越高速起始桩呼高",
                                   "跨越高速终止桩呼高",
                                   "跨越高速起始桩全高",
                                   "跨越高速终止桩全高",
                                   "跨越高速起始桩地线横担宽度",
                                   "跨越高速终止桩地线横担宽度",
                                   "跨越高速起始桩导线横担宽度",
                                   "跨越高速终止桩导线横担宽度"]
    },
    "跨铁路": {
        "design_spec_v2": [*unit_keys, *wire_keys, *ground_keys, *cable_keys],
        "tie_lu_tower_detail_v6": ["跨越线路起始桩桩型",
                                   "跨越线路终止桩桩型",
                                   "跨越线路起始桩呼高",
                                   "跨越线路终止桩呼高",
                                   "跨越线路起始桩全高",
                                   "跨越线路终止桩全高",
                                   "跨越线路起始桩地线横担宽度",
                                   "跨越线路终止桩地线横担宽度",
                                   "跨越线路起始桩导线横担宽度",
                                   "跨越线路终止桩导线横担宽度"]
    },
}


def post_ocr(file, param: list):
    try:
        resp = requests.post(
            app_config.OCR_SERVICE,
            files={'file': open(file['path'], 'rb')},
            timeout=60
        )
        status = resp.status_code
        body = None

        if status == 200:
            try:
                body = resp.json()
            except ValueError:
                body = None

            if isinstance(body, dict):
                code = str(body.get("code", "")).strip()
                data = str(body.get("data", "")).strip()
                if code == "200":
                    logger.info(f"返回参数：{data}")
                    # 待做：解析图片的返回参数，将其赋值给对应的字段

                    return None
                logger.info(f"绘图失败：业务码={code}，data={body!r}")
                return None
        else:
            logger.error(f"请求失败，HTTP状态码：{status}，body={resp.text[:200]}")
            return body

    except requests.exceptions.RequestException as e:
        logger.error(f"请求异常：{e}")
        return None
    except Exception as e:
        logger.error(f"未预料的异常：{e}")
        return None


# 图片格式映射表
IMAGE_EXTENSIONS = {
    '.jpg': '.jpg',
    '.jpeg': '.jpg',
    '.png': '.png',
    '.gif': '.gif',
    '.bmp': '.bmp'
}


def extract_images(doc_path: str, output_dir: str = None):
    # 确保保存目录存在
    os.makedirs(output_dir, exist_ok=True)

    doc = Document(doc_path)
    images_info = []

    for rel_id, rel in doc.part.rels.items():
        # 检查是否为图片关系且目标存在
        if "image" not in rel.target_ref or rel._target is None:
            continue

        try:
            img_data = rel._target._blob

            # 根据文件扩展名确定图片格式
            content_type = rel.target_ref.lower()
            ext = next((ext for suffix, ext in IMAGE_EXTENSIONS.items()
                        if content_type.endswith(suffix)), '.jpg')

            # 生成唯一文件名
            img_name = f"{uuid.uuid4()}{ext}"
            img_save_path = os.path.join(output_dir, img_name)

            # 使用集合或字典进行高效重复检查
            existing_paths = {img["path"] for img in images_info}
            if img_save_path in existing_paths:
                continue

            # 保存图片
            with open(img_save_path, 'wb') as f:
                f.write(img_data)

            # 记录图片信息
            img_info = {
                "path": img_save_path,
                "index": len(images_info),
                "type": "part_image",
                "rel_id": rel_id
            }

            images_info.append(img_info)
        except Exception as e:
            # 记录错误但继续处理其他图片
            print(f"从parts提取图片时出错: {e}")
            continue

    return images_info
