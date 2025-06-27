from openpyxl import load_workbook
import requests
from io import BytesIO

def fetch_large_file_to_bytesio(url, chunk_size=8192):
    try:
        response = requests.get(url, stream=True)
        response.raise_for_status()  # 检查请求是否成功
        
        byte_stream = BytesIO()
        
        for chunk in response.iter_content(chunk_size=chunk_size):
            if chunk:  # 过滤掉保持活动连接的空块
                byte_stream.write(chunk)
        
        # 回到流的开头以便后续读取
        byte_stream.seek(0)
        return byte_stream
    except requests.RequestException as e:
        print(f"Error fetching file: {e}")
        return None

# 示例用法
url = 'http://localhost:5000/static/跨输电线参数_推理_fadbe9c1-8960-47d9-988a-d47780d28a92.xlsx'
byte_stream = fetch_large_file_to_bytesio(url)

if byte_stream is not None:
    wb = load_workbook(byte_stream, data_only=True)
    ws = wb.active
    result = {}
    for row in ws.iter_rows(min_row=2):
        key = row[0].value
        value = row[1].value
        if key is not None:
            result[key] = value
    print(result)