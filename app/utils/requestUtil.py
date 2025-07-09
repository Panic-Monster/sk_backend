

import json
import requests


def request_model(
    url:str = '',
    user_content = None,
    system_content = None,
    temperature= 0.7,
    min_temperature = 0,
    model = None,
    authorization = None,
    response_type = 0,
    request_timeout = 300,
    stream = None,
    top_p = None,
    presence_penalty = None,
    **kargs
):
    messages = []
    # 构造消息列表
    if user_content is not None:
        messages.append({"role": "user", "content": user_content})
    if system_content is not None:
        messages.append({"role": "system", "content": system_content})
    # 内网模型 temperature 不能为0
    if temperature < min_temperature:
        temperature = min_temperature
    payload = {
        "messages": messages,
        # "stream": stream,
        "temperature": temperature,
    }
    if model:
        payload['model'] = model
    if stream:
        payload['stream'] = stream
    if top_p:
        payload['top_p'] = top_p
    if presence_penalty:
        payload['presence_penalty'] = presence_penalty
    headers = {
        'Content-Type': 'application/json;charset=utf-8',
        # 'Authorization': authorization
    }
    if authorization:
        headers['Authorization'] = authorization
    # if stream:
    #     headers['Accept'] = 'text/event-stream'
    
    response = requests.request("POST", url=url, headers=headers, data=json.dumps(payload), timeout=request_timeout)
    # time.sleep(1)
    # print(response.text)
    if response.status_code == 200:
        result = response.json()
        if response_type == 0:
            # if stream:
            #     # 返回生成器
            #     for chunk in response:
            #         if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
            #             yield chunk.choices[0].delta.content
            # else:
            # 处理非流式响应
            print(result['choices'][0]['message']['content'])
            return result['choices'][0]['message']['content']
        elif response_type == 1:
            print(result['result'])
            return result['result']
        else:
            print(f"未知的响应类型: {response_type}")
            return ''
    else:
        # print(f"请求失败，状态码: {response.status_code}")
        print(response.text)
        raise Exception(f"请求失败，状态码: {response.status_code}")