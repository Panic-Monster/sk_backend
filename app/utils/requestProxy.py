
import json
import threading
from flask import Response, current_app, stream_with_context
import requests

def request_proxy(request, url, authorization=None, stream=False, success=None):
    # 2. 动态处理不同Content-Type
    data, files, json_data = None, None, None

    headers = {}
    content_type = getattr(request, 'content_type')
    if not content_type:
        content_type = request.headers.get("Content-Type", 'application/json')
    if content_type == 'application/json':
        # User-Agent,Accept,Cache-Control,Postman-Token,Accept-Encoding,Connection,Content-Type,Content-Length,Authorization
        headers = {k: v for k, v in request.headers if k.lower() != 'host'}
        if authorization and 'Authorization' not in headers:
            headers['Authorization'] = authorization
        json_data = request.get_json(silent=True) or {}
    elif 'multipart/form-data' in content_type:
        # 删除content-type
        headers = {k: v for k, v in request.headers if k.lower() not in ("host", "content-type")}
        if authorization and 'Authorization' not in headers:
            headers['Authorization'] = authorization
        data = request.form.to_dict()
        # files = {k: (v.filename, v.stream, v.content_type) for k, v in request.files.items()}
        files = {k: (v.filename, v.stream, v.mimetype) for k, v in request.files.items()}
    elif 'application/x-www-form-urlencoded' in content_type:
        data = request.form.to_dict()
    else:
        # print(f"暂时不支持的 Content-Type: {content_type}")
        return Response(
            f"暂时不支持的 Content-Type: {content_type}",
            status=500,
            mimetype='text/plain'
        )
        
    if stream:
        generate = get_bigmodel_generate(
            method=request.method,
            url=url,
            headers=headers,
            json=json_data,
            data=data,
            files=files,
            cookies=request.cookies,
            stream=True,  # 关键：启用流式传输
            allow_redirects=False,
            success=success,
        )
        return Response(
            generate(),
            status=200,
            # headers=response_headers,
            content_type='text/event-stream'
        )
    
    
    # 3. 转发请求（支持流式响应）
    resp = requests.request(
        method=request.method,
        url=url,
        headers=headers,
        json=json_data,
        data=data,
        files=files,
        cookies=request.cookies,
        # stream=True,  # 关键：启用流式传输
        allow_redirects=False
    )

    # 'date', 'vary', 'x-log-id', 'strict-transport-security', 'content-encoding'
    response_headers = [
        (k, v) for k, v in resp.headers.items() 
        if k.lower() not in ('content-length', 'connection', 'transfer-encoding', 'content-encoding')
    ]
    
    return Response(
        resp.text,
        status=resp.status_code,
        headers=response_headers,
        content_type=resp.headers.get('Content-Type')
    )
    
def request_default(**kwargs):
    full_content = []
    success = kwargs.get('success')
    # stream = kwargs.get('stream', True)
    def generate():
        # with requests.request("POST", url=url, headers=headers, data=json.dumps(request_data), stream=True) as r:
        with requests.request(**kwargs) as r:
            for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                if chunk:
                    yield chunk  # 直接转发给前端
                    
                    # 解析 data: 行，提取 content 字段
                    lines = chunk.strip().splitlines()
                    for line in lines:
                        full_content.append(line)
        # print('full_content = %s' % "".join(full_content))
        if success:
            success(full_content)
        
    return generate     

def get_bigmodel_generate(**kwargs):
    contents = []
    success = kwargs.get('success')
    kwargs1 = {k: v for k, v in kwargs.items() if k != 'success'}
    # stream = kwargs.get('stream', True)
    def generate():
        # with requests.request("POST", url=url, headers=headers, data=json.dumps(request_data), stream=True) as r:
        with requests.request(**kwargs1) as r:
            for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                if chunk:
                    yield chunk  # 直接转发给前端
                    
                    # 解析 data: 行，提取 content 字段
                    lines = chunk.strip().splitlines()
                    for line in lines:
                        if line.startswith("data:"):
                            index = line.find('{')
                            if index < -1:
                                continue
                            data_str = line[index:]
                            if data_str:
                                try:
                                    data = json.loads(data_str)
                                    # ['choices'][0]['delta']['content']
                                    content = data['choices'][0]['delta']['content']
                                    if content:
                                        contents.append(content)
                                except json.JSONDecodeError:
                                    pass  # 忽略非 JSON 内容
        if success:
            full_content = "".join(contents)
            # print('full_content = %s' % full_content)
            success(full_content)
        
    return generate