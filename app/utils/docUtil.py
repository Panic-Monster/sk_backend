from docx import Document
from docx.shared import Pt
import requests
from zhipuai import ZhipuAI
import json

client = ZhipuAI(api_key="your api key")


def create_doc(file_name: str):
    # 创建一个新的Document对象
    doc = Document()

    # 添加一个标题
    doc.add_heading('文档标题', 0)

    # 添加一个段落
    doc.add_paragraph('这是一个段落。')

    # 保存文档
    doc.save(file_name)


def edit_doc(file_name: str, data: dict):
    # 打开现有的Word文档
    doc = Document(file_name)

    # 添加一个新段落
    # doc.add_paragraph('这是新添加的段落。')

    # 1. 遍历文档中的所有段落
    for paragraph in doc.paragraphs:
        # 2. 遍历段落中的所有运行（run）
        for run in paragraph.runs:
            # 3. 检查运行中的文本内容
            for key, value in data.items():
                if f'(' in run.text:
                    print(run.text)
                # 4. 替换模板文本
                if f'(({key}))' in run.text and isinstance(value, str):  # 注意双花括号的转义
                    run.text = run.text.replace(f'(({key}))', value)

    # 5. 遍历文档中的所有表格
    for table in doc.tables:
        # 6. 遍历表格中的所有行
        for row in table.rows:
            # 7. 遍历行中的所有单元格
            for cell in row.cells:
                # 8. 遍历单元格中的所有段落
                for paragraph in cell.paragraphs:
                    # 9. 遍历段落中的所有运行
                    for run in paragraph.runs:
                        # 10. 替换模板文本
                        for key, value in data.items():
                            if f'(({key}))' in run.text:
                                run.text = run.text.replace(f'(({key}))', value)

    # 保存修改后的文档
    new_file_name = 'test1.docx'
    doc.save(new_file_name)


def file_streamer(file_path, chunk_size=1024):
    with open(file_path, 'rb') as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            yield chunk


def read_doc(file_name: str):
    content = ''
    doc = Document(file_name)
    # 读取文档中的所有段落
    for para in doc.paragraphs:
        # print(para.text)
        content += para.text
    return content


def update_doc_style(file_name: str):
    doc = Document(file_name)
    # 获取第一个段落
    paragraph = doc.paragraphs[0]

    # 修改字体大小
    run = paragraph.runs[0]
    font = run.font
    font.size = Pt(24)

    # 保存修改后的文档
    doc.save(file_name)


def add_table(file_name: str):
    doc = Document(file_name)
    # 添加一个表格，3行3列
    table = doc.add_table(rows=3, cols=3)

    # 填充表格内容
    for i in range(3):
        for j in range(3):
            table.cell(i, j).text = f'行 {i + 1}, 列 {j + 1}'

    # 保存文档
    doc.save(file_name)


def add_img(file_name: str):
    # 创建一个新的Document对象
    doc = Document()

    # 添加一张图片
    doc.add_picture('image.png', width=Pt(200))

    # 保存文档
    doc.save('image_document.docx')


# ![scene.jpg](https://img1.baidu.com/it/u=1097951435,212878480&fm=253&fmt=auto&app=138&f=JPEG?w=800&h=1428)
def dify_upload(file_name: str):
    # Token 认证
    token = 'app-E9y9kPah9xs7dghm6w3PEuDw'  # 替换为实际的 Token
    headers = {
        'Authorization': f'Bearer {token}',  # 将 Token 添加到请求头
    }

    # Form 数据（包括普通字段和文件）
    form_data = {
        'user': 'user-123',  # 普通字段
    }

    # 文件数据
    files = {
        'file': ('file', open(file_name, 'rb')),  # 文件字段
    }

    url = 'http://192.168.43.235:80/v1/files/upload'
    # 发送 POST 请求
    response = requests.post(
        url,
        headers=headers,
        data=form_data,  # 普通字段
        files=files,  # 文件字段
    )

    # 输出响应结果
    print('状态码:', response.status_code)
    print('响应内容:', response.json())


# 调用知识库数据召回
def query_knowledge(query: str):
    # 目标 URL
    url = "http://172.20.157.84/v1/chat-message"

    # 认证 token
    token = "app-ecKTRQAGqGi2kGCJs2FcFsnS"

    # 请求头
    headers = {
        "Content-Type": "application/json",  # 声明请求体是 JSON 格式
        "Authorization": f"Bearer {token}"  # 传递认证 token
    }

    # 请求体（JSON 数据）
    data = {
        "inputs": {},
        "query": query,
        "response_mode": "blocking",
        "user": "abc-123",
        "conversation_id": "60a92403-4345-4c24-a91c-593fd62478bd"
    }

    # 发送 POST 请求
    try:
        response = requests.post(
            url,
            headers=headers,
            data=json.dumps(data)  # 将字典转换为 JSON 字符串
        )

        # 检查响应状态码
        if response.status_code == 200:
            print("请求成功！")
            # 解析响应内容（假设返回的是 JSON 格式）
            response_data = response.json()
            answer = response_data.get("answer")
            print('type(answer) =', type(answer))
            answer = answer.replace("'", '"')
            answerJson = json.loads(answer)
            # answerJson0 = answerJson.get('0', {})
            print('type(answerJson) =', answerJson)
            print("响应数据：", response_data)
            return answerJson
        else:
            print(f"请求失败，状态码：{response.status_code}")
            print("错误信息：", response.text)

    except requests.exceptions.RequestException as e:
        print(f"请求异常：{e}")
    return None
