
import json
from flask import Response, current_app, request, stream_with_context
import requests

def get_answer(resp):
    answer = None
    if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
        answer = resp.json['result']
    else:
        answer = resp.json['choices'][0]['message']['content']
    return answer

def get_stream_chunk_contents(chunk):
    # 解析 data: 行，提取 content 字段
    contents = []
    lines = chunk.strip().splitlines()
    for line in lines:
        index = line.find('{')
        if index < 0:
            continue
        data_str = line[index:]
        if data_str:
            try:
                data = json.loads(data_str)
                content = None
                if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
                    content = data['answer']
                else:
                    content = data['choices'][0]['delta']['content']
                if content:
                    contents.append(content)
            except json.JSONDecodeError:
                pass  # 忽略非 JSON 内容
    return contents

# parsed_data, fail
def proxy_event_stream_request(success=None, parsed_data=(), fail=None, **kargs):
    def generate():
        contents = []  # 用于收集流式内容
        try:
            with requests.request(
                **kargs,
                method=request.method,
                cookies=request.cookies,
                stream=True,
                allow_redirects=False,
            ) as r:
                # 先处理流式响应
                for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                    if chunk:
                        yield chunk  # 直接转发给前端
                        chunk_contents = get_stream_chunk_contents(chunk)
                        contents.extend(chunk_contents)
                
                if success:
                    # 流式传输完成后，保存消息
                    success(''.join(contents), *parsed_data)
        except Exception as e:
            print(e)
            if fail:
                return fail()
            
    # return generate
    return Response(
        stream_with_context(generate()),
        status=200,
        # headers=response_headers,
        content_type='text/event-stream'
    )
    
# parsed_data, fail
def proxy_custom_request(success=None, parsed_data=(), fail=None, **kargs):    
    # content = ''
    # status = 500
    # response_headers = []
    # content_type = 'application/json'
    try:
        resp = requests.request(
            **kargs,
            method=request.method,
            cookies=request.cookies,
            # stream=True,  # 关键：启用流式传输
            allow_redirects=False
        )
        content = resp.text
        status=resp.status_code
        content_type = resp.headers.get('Content-Type', 'application/json')
        # 'date', 'vary', 'x-log-id', 'strict-transport-security', 'content-encoding'
        response_headers = [
            (k, v) for k, v in resp.headers.items() 
            if k.lower() not in ('content-length', 'connection', 'transfer-encoding', 'content-encoding')
        ]
        if success:
            success(content, *parsed_data)
                
        return Response(
            content,
            status=status,
            headers=response_headers,
            content_type=content_type
        )
    except Exception as e:
        print(e)
        if fail:
            return fail()
        
# success, on_parsed, fail
def proxy_request(request, url='', headers={}, stream=False, on_parsed=None, **kargs):
    query_string = request.query_string.decode('utf-8')
    # target_url = urljoin(current_app.config.get('LMP_CLOUD_IAS_SERVER'), subpath) + (f"?{query_string}" if query_string else "")
    url = url + (f"?{query_string}" if query_string else "")
    
    # 2. 动态处理不同Content-Type
    data, files, json_data = None, None, None
    
    content_type = getattr(request, 'content_type')
    if not content_type:
        content_type = request.headers.get("Content-Type", 'application/json')
    if content_type == 'application/json':
        # User-Agent,Accept,Cache-Control,Postman-Token,Accept-Encoding,Connection,Content-Type,Content-Length,Authorization
        headers1 = {k: v for k, v in request.headers if k.lower() != 'host'}
        headers = {**headers1, **headers}
        # if authorization and 'Authorization' not in headers:
        #     headers['Authorization'] = authorization
        json_data = request.get_json(silent=True) or {}
    elif 'multipart/form-data' in content_type:
        # 删除content-type
        headers1 = {k: v for k, v in request.headers if k.lower() not in ("host", "content-type")}
        headers = {**headers1, **headers}
        # if authorization and 'Authorization' not in headers:
        #     headers['Authorization'] = authorization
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
    custom_data = tuple()
    if on_parsed:
        # data, files, json_data, stream = on_parsed(data, files, json_data)
        parsed_data = on_parsed(data, files, json_data)
    
    if stream:
        resp = proxy_event_stream_request(url=url, data=data, files=files, json=json_data, headers=headers, parsed_data=parsed_data, **kargs)
        return resp
    
    # 3. 转发请求（支持流式响应）
    resp = proxy_custom_request(url=url, data=data, files=files, json=json_data, headers=headers, parsed_data=parsed_data, **kargs)
    return resp