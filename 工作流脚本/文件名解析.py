import re
from urllib.parse import unquote

def get_filename_from_cd(content_disposition):
    """从 Content-Disposition 头中提取文件名"""
    if not content_disposition:
        return None
    
    # 查找 filename* 参数
    fname_star = re.search(r"filename\*=(UTF-8|utf-8)''([^;]+)", content_disposition)
    if fname_star:
        # 解码 URL 编码的文件名
        return unquote(fname_star.group(2))
    
    # 如果没有找到 filename*，则尝试查找 filename 参数
    fname = re.search(r'filename="([^"]+)"', content_disposition)
    if fname:
        return fname.group(1)
    
    # 作为最后的选择，尝试不带引号的 filename 参数
    fname = re.search(r'filename=([^;]+)', content_disposition)
    if fname:
        return fname.group(1).strip()
    
    return None

# 示例用法
content_disposition = "inline; filename=__fadbe9c1-8960-47d9-988a-d47780d28a92.xlsx; filename*=UTF-8''%E8%B7%A8%E8%BE%93%E7%94%B5%E7%BA%BF%E5%8F%82%E6%95%B0_%E6%8E%A8%E7%90%86_fadbe9c1-8960-47d9-988a-d47780d28a92.xlsx"
filename = get_filename_from_cd(content_disposition)

print(f"Detected filename: {filename}")