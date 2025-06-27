import time
import requests
import json
from zhipuai import ZhipuAI

from enums.bigmodelEnums import BMOperateEnum

Add = lambda x, y: x + y
Sub = lambda x, y: x - y
Mult = lambda x, y: x * y
Div = lambda x, y: x / y
Subscript = lambda x, y: x[y]
Slice = lambda x, y: slice(x, y)

# 定义全局函数
# 调用知识库数据召回
def query_knowledgebase(query: str):
    # if isinstance(query, str):
    #     raise TypeError('query 参数类型必须是字符串')
    # 目标 URL
    url = f"{'DIFY_SERVICE'}/v1/chat-message"

    # 请求头
    headers = {
        "Content-Type": "application/json",  # 声明请求体是 JSON 格式
        "Authorization": f"Bearer {'DIFY_SERVICE_KNOWLEDGEBASE_APIKEY'}"  # 传递认证 token
    }

    # 请求体（JSON 数据）
    data = {
        "inputs": {},
        "query": query,
        "response_mode": "blocking",
        "user": "abc-123",
        "conversation_id": 'DIFY_SERVICE_KNOWLEDGEBASE_CONVERSATION_ID'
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
            # 解析响应内容（假设返回的是 JSON 格式）
            response_data = response.json()
            answer = response_data.get("answer")
            answer = answer.replace("'", '"')
            answer_json = json.loads(answer)
            # print("query_knowledgebase =", answer_json)
            return answer_json
        else:
            print(f"请求失败，状态码：{response.status_code}")
            print("错误信息：", response.text)

    except requests.exceptions.RequestException as e:
        print(f"请求异常：{e}")
    return None


# 定义全局函数
# 调用知识库数据召回
def query_knowledgebase_lrx(query: str, api_key: str):
    # if isinstance(query, str):
    #     raise TypeError('query 参数类型必须是字符串')
    # 目标 URL
    url = f"{'DIFY_SERVICE'}/v1/chat-message"

    # 请求头
    headers = {
        "Content-Type": "application/json",  # 声明请求体是 JSON 格式
        "Authorization": f"Bearer {api_key}"  # 传递认证 token
    }

    # 请求体（JSON 数据）
    data = {
        "inputs": {},
        "query": query,
        "response_mode": "blocking",
        "user": "abc-123",
        "conversation_id": 'DIFY_SERVICE_KNOWLEDGEBASE_CONVERSATION_ID'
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
            # 解析响应内容（假设返回的是 JSON 格式）
            response_data = response.json()
            answer = response_data.get("answer")
            answer = answer.replace("'", '"')
            answer_json = json.loads(answer)
            # print("query_knowledgebase =", answer_json)
            return answer_json
        else:
            print(f"请求失败，状态码：{response.status_code}")
            print("错误信息：", response.text)
            print(f'query = {query}, api_key = {api_key}, data = {json.dumps(data, ensure_ascii=False)}')

    except requests.exceptions.RequestException as e:
        print(f"请求异常：{e}")
    return None


def query_bigmodel_inner(query: str):
    time.sleep(3)
    return query


def query_bigmodel_outer(query: str, type=BMOperateEnum.RUNSE.value, max_len=300, base_data=(), **kwargs):
    query = kwargs.get("query", query)
    type = kwargs.get("type", type)
    max_len = kwargs.get("max_len", max_len)
    base_data = kwargs.get("base_data", base_data)
    # prompt = "你是一个专业的数学家,名叫小马"
    # prompt = "你是一个餐厅服务员，负责为顾客提供菜单和点餐服务。"
    prompt = "你是一个专业的电力行业文档润色器，专门负责为用户提供的文档进行润色；只输出润色后的内容，不要多余信息"

    list1 = []
    if len(base_data) != 0: list1.append(f"依据''{json.dumps(base_data)}''")
    list1.append(f"对''{query}''进行{type}输出")
    list1.append(f"限{max_len}字")

    user_content = "，".join(list1) + '。'
    client = ZhipuAI(api_key='BIGMODEL_AUTHORIZATION')  # 填写您自己的APIKey
    response = client.chat.completions.create(
        model='BIGMODEL_MODEL',  # 填写需要调用的模型编码
        message=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_content}
        ],
    )
    # print("query_bigmodel_outer =", response.choices[0].message.content)
    return response.choices[0].message.content


def query_bigmodel_runse(query: str, max_len=300, base_data=(), **kwargs):
    max_len = kwargs.get("max_len", max_len)
    base_data = kwargs.get("base_data", base_data)
    # prompt = "你是一个专业的数学家,名叫小马"
    # prompt = "你是一个餐厅服务员，负责为顾客提供菜单和点餐服务。"
    type = '润色'
    prompt = f"你是一个专业的电力行业文档{type}器，专门负责为用户提供的文档进行{type}；只输出{type}后的内容，不要输出多余内容。"

    list1 = []
    if len(base_data) != 0: list1.append(f"依据''{json.dumps(base_data)}''")
    list1.append(f"对''{query}''进行{type}")
    list1.append(f"限{max_len}字")

    user_content = "，".join(list1) + '。'
    client = ZhipuAI(api_key='BIGMODEL_AUTHORIZATION')  # 填写您自己的APIKey
    response = client.chat.completions.create(
        model='BIGMODEL_MODEL',  # 填写需要调用的模型编码
        message=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_content}
        ],
    )
    # print("query_bigmodel_runse =", response.choices[0].message.content)
    return response.choices[0].message.content


def query_bigmodel_kuoxie(query: str, max_len=300, base_data=(), **kwargs):
    max_len = kwargs.get("max_len", max_len)
    base_data = kwargs.get("base_data", base_data)
    # prompt = "你是一个专业的数学家,名叫小马"
    # prompt = "你是一个餐厅服务员，负责为顾客提供菜单和点餐服务。"
    type = '扩写'
    prompt = f"你是一个专业的电力行业文档{type}器，专门负责为用户提供的文档进行{type}；只输出{type}后的内容，不要输出原文"

    list1 = []
    if len(base_data) != 0: list1.append(f"依据''{json.dumps(base_data)}''")
    list1.append(f"对''{query}''进行{type}")
    list1.append(f"限{max_len}字")

    user_content = "，".join(list1) + '。'
    client = ZhipuAI(api_key='BIGMODEL_AUTHORIZATION')  # 填写您自己的APIKey
    response = client.chat.completions.create(
        model='BIGMODEL_MODEL',  # 填写需要调用的模型编码
        message=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_content}
        ],
    )
    return response.choices[0].message.content


def get_img_data(img_path):
    return f'<img src="{img_path}" style="width:401.5px;height:1097px;" />'


def query_bigmodel_tuili(query: str, **kwargs):
    data = {
        "电压等级": "750",
        "系统": "临时横梁",
        "备注": "临时横担大包",
        "名称": "钢丝绳套",
        "封网长度": 24,
    }
    data = kwargs.get("data", data)
    systemContent = """
    # 角色
    - 你是一个专业的推理机器人。请根据知识库数据{{#context#}}，回答或推理用户的问题。
    # 规则
    - 封网数量只和钢丝绳套数量相关
    - 封网长度只和钢丝绳套直径相关
    - 抱杆规格只和钢丝绳套长度相关
    - 如果用户需要推理数据中不存在的记录时，请参考数据使用数学模型对结果进行推理。
    # - 请用：'名称 + 多少' 回复，不用回复推理过程。
    """

    base_data_query = ' '.join([f'{k}:{v}' for k, v in data.items()])
    base_data = query_knowledgebase(base_data_query)

    # user_content = f"依据''{json.dumps(base_data)}''"
    user_content = f"依据'''{json.dumps(base_data, ensure_ascii=False)}''',当{base_data_query}时,{query}"
    client = ZhipuAI(api_key='BIGMODEL_AUTHORIZATION')  # 填写您自己的APIKey
    response = client.chat.completions.create(
        model='BIGMODEL_MODEL',  # 填写需要调用的模型编码
        message=[
            {"role": "system", "content": systemContent},
            {"role": "user", "content": user_content}
        ],
    )
    return response.choices[0].message.content


def inference_based_on_history(param_id, params):
    systemContent = """
    # 角色
    - 你是一个专业的推理机器人。请根据知识库数据{{#context#}}，回答或推理用户的问题。
    # 规则
    - 如果用户需要推理数据中不存在的记录时，请参考数据使用数学模型对结果进行推理。
    # - 直接回复结果，不要加单位，不用回复推理过程。
    """

    # 读取规则配置文件
    with open('rules.json', 'r', encoding='utf-8') as file:
        data = json.load(file)
    result = [item for item in data if item.get("param_id") == param_id]
    if len(result) == 0:
        print(f'param_id 未在rules.json中设置：{param_id}')
    # print("##################################")
    # print(result)

    # file_path = "rules.xlsx"  # 替换为你的 Excel 文件路径
    # df = pd.read_excel(file_path)
    # filtered_data = df[df['param_id'] == param_id]
    # result = filtered_data.to_json(orient="records", force_ascii=False)

    if result is not None and len(result) > 0:
        api_key = result[0]["api_key"]
        rules = result[0]["rules"]
        result[0].pop("param_id", None)
        result[0].pop("api_key", None)
        result[0].pop("rules", None)

        kb_query = ' '.join([f'{k}:{v}' for k, v in result[0].items()])
        kb_data = query_knowledgebase_lrx(kb_query, api_key)

        user_content = f"依据''{json.dumps(kb_data, ensure_ascii=False)}''中所查询到的历史工程数据，结合当前工程参数信息：{params}，推理计算当前工程{param_id}的值，直接返回结果，不需要返回推理过程"
        client = ZhipuAI(api_key='BIGMODEL_AUTHORIZATION')  # 填写您自己的APIKey
        response = client.chat.completions.create(
            model='BIGMODEL_MODEL',  # 填写需要调用的模型编码
            message=[
                {"role": "system", "content": systemContent},
                {"role": "user", "content": user_content}
            ],
        )
        return response.choices[0].message.content

    return None

