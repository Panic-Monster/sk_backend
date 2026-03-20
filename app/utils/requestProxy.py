import json
from flask import Response, current_app, request, stream_with_context, copy_current_request_context
import requests
import logging
from typing import List, Optional
import threading
import time
from app.services.message_service import MessageService
logger = logging.getLogger(__name__)
from configs import app_config


# 简化解析器：仅缓存，不实时解析
class StreamChunkParser:
    def __init__(self):
        self.leftover = ""
        self.lock = threading.Lock()
        self.all_raw_chunks = []  # 保存所有原始chunk，用于最终拼接

    def add_chunk(self, chunk: str):
        """仅保存原始chunk和缓存未完成片段，不实时解析"""
        with self.lock:
            self.all_raw_chunks.append(chunk)
            # 仅更新缓存，不解析
            if not self._is_complete_json(chunk):
                self.leftover += chunk
            else:
                self.leftover = ""

    def get_full_content(self) -> str:
        """流式结束后，一次性解析所有chunk，生成完整内容"""
        with self.lock:
            # 1. 拼接所有原始chunk + 残留片段
            full_raw = self.leftover + "".join(self.all_raw_chunks)
            self.leftover = ""
            self.all_raw_chunks = []  # 清空缓存

            # 2. 完整解析所有内容
            contents = []
            parts = full_raw.split("event:data")
            for part in parts:
                part = part.split("data:")
                if not part or part == "[DONE]":
                    continue
                try:
                    if "}" in part[-1]:
                        data = json.loads(part[-1])
                        content = data['choices'][0]['delta']['content']
                        if content:
                            contents.append(content)
                except json.JSONDecodeError:
                    logger.warning(f"解析片段失败，跳过: {part[:500]}...")
                    continue
            # 3. 返回完整拼接的内容
            return "".join(contents)

    @staticmethod
    def _is_complete_json(s: str) -> bool:
        s = s.strip()
        if not s:
            return False
        brace_count = 0
        bracket_count = 0
        for char in s:
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
            elif char == '[':
                bracket_count += 1
            elif char == ']':
                bracket_count -= 1
        return brace_count == 0 and bracket_count == 0


# 全局解析器实例
_parser = StreamChunkParser()


def get_answer(resp):
    answer = None
    if current_app.config.get('LMP_CLOUD_IAS_RESPONSE_TYPE'):
        answer = resp.json['result']
    else:
        answer = resp.json['choices'][0]['message']['content']
    return answer


def get_stream_chunk(chunk: str) -> List[str]:
    """优化后的解析方法：轻量、无阻塞、即时返回"""
    return _parser.parse(chunk)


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


def get_session_id():
    url = "http://25.215.212.117:80/lmp-cloud-ias-server/api/session/create"

    payload = json.dumps({
        "agentId": app_config.LMP_CLOUD_IAS_AGENTID,
        "agentVersion": app_config.LMP_CLOUD_IAS_AGENTID_VERSION
    }, ensure_ascii=False)
    headers = {
        'Content-Type': 'application/json',
        'Authorization': app_config.LMP_CLOUD_IAS_AUTHORIZATION
    }

    response = requests.request("POST", url, headers=headers, data=payload.encode("utf-8"))
    # 尝试解析JSON响应
    try:
        json_str = json.loads(response.text)
        print(f"解析到JSON响应: {json_str}")
    except json.JSONDecodeError as e:
        print(f"解析JSON失败: {str(e)}")
        print(f"原始响应文本: {response.text}")
        raise Exception(f"获取对话ID后解析JSON失败: {str(e)}")

    # 检查session_id是否存在
    if "sessionId" not in json_str['data']:
        error_msg = "响应中不包含sessionId字段"
        print(f"错误: {error_msg}")
        raise Exception(error_msg)

    sessionId = json_str['data']["sessionId"]
    return sessionId


def get_session_id_review(agentId, agentVersion):
    url = "http://25.215.212.117:80/lmp-cloud-ias-server/api/session/create"

    payload = json.dumps({
        "agentId": agentId,
        "agentVersion": agentVersion
    }, ensure_ascii=False)
    headers = {
        'Content-Type': 'application/json',
        'Authorization': app_config.LMP_CLOUD_IAS_AUTHORIZATION
    }

    response = requests.request("POST", url, headers=headers, data=payload.encode("utf-8"))
    # 尝试解析JSON响应
    try:
        json_str = json.loads(response.text)
        print(f"解析到JSON响应: {json_str}")
    except json.JSONDecodeError as e:
        print(f"解析JSON失败: {str(e)}")
        print(f"原始响应文本: {response.text}")
        raise Exception(f"获取对话ID后解析JSON失败: {str(e)}")

    # 检查session_id是否存在
    if "sessionId" not in json_str['data']:
        error_msg = "响应中不包含sessionId字段"
        print(f"错误: {error_msg}")
        raise Exception(error_msg)

    sessionId = json_str['data']["sessionId"]
    return sessionId


def get_session_id_conversation(agentId, agentVersion):
    url = "http://25.215.212.117:80/lmp-cloud-ias-server/api/session/create"

    payload = json.dumps({
        "agentId": agentId,
        "agentVersion": agentVersion
    }, ensure_ascii=False)
    headers = {
        'Content-Type': 'application/json',
        'Authorization': app_config.LMP_CLOUD_IAS_AUTHORIZATION
    }
    print(payload)
    response = requests.request("POST", url, headers=headers, data=payload.encode("utf-8"))
    # 尝试解析JSON响应
    try:
        json_str = json.loads(response.text)
        print(f"解析到JSON响应: {json_str}")
    except json.JSONDecodeError as e:
        print(f"解析JSON失败: {str(e)}")
        print(f"原始响应文本: {response.text}")
        raise Exception(f"获取对话ID后解析JSON失败: {str(e)}")

    # 检查session_id是否存在
    if "sessionId" not in json_str['data']:
        error_msg = "响应中不包含sessionId字段"
        print(f"错误: {error_msg}")
        raise Exception(error_msg)

    sessionId = json_str['data']["sessionId"]
    return sessionId


def wf_answer(success=None, sessionId=None, parsed_data=(), fail=None, **kargs):
    # 调用对话运行API
    url = "http://25.215.212.117:80/lmp-cloud-ias-server/api/session/run"
    headers = {
        'Content-Type': 'application/json; charset=utf-8',
        'Authorization': app_config.LMP_CLOUD_IAS_AUTHORIZATION

    }

    # query = "12"  # 查询内容
    json_data = kargs.get("json")
    if list(parsed_data)[0] == "审查方案":


        payload = json.dumps({
            "agentId": json_data["agentId"],
            "agentVersion": json_data["agentVersion"],
            "sessionId": get_session_id_review(json_data["agentId"], json_data["agentVersion"]),
            "text": "1",
            "stream": True,
            "files": json_data["files"],  # 使用上传的文件ID
            # "filesInfo":[],
            "metadata": json_data["metadata"],
        }, ensure_ascii=False)
    else:
        payload = json.dumps({
            "agentId": app_config.LMP_CLOUD_IAS_AGENTID,
            "agentVersion": app_config.LMP_CLOUD_IAS_AGENTID_VERSION,
            "sessionId": sessionId,
            "text": list(parsed_data)[0],
            "stream": True,
            "files": json_data["files"],  # 使用上传的文件ID
            "filesInfo": [],
            "metadata": list(parsed_data)[1]
        }, ensure_ascii=False)
    try:
        with requests.post(url, headers=headers, data=payload.encode("utf-8"), stream=True,
                           allow_redirects=False) as response:
            if response.status_code != 200:
                error_msg = f"对话运行API调用失败，状态码: {response.status_code}, 响应: {response.text}"
                print(f"错误: {error_msg}")
                raise Exception(error_msg)
            # 先处理流式响应
            for chunk in response.iter_content(chunk_size=None, decode_unicode=True):
                if chunk:
                    yield chunk  # 直接转发给前端
    except Exception as e:
        print(e)
        if fail:
            return fail()


# parsed_data, fail
def proxy_event_stream_request(success=None, parsed_data=(), fail=None, **kargs):
    def generate():
        contents = []  # 用于收集流式内容
        has_content = False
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
                        has_content = True
                        yield chunk  # 直接转发给前端
                        chunk_contents = get_stream_chunk_contents(chunk)
                        contents.extend(chunk_contents)
                if contents == []:
                    print("第一次请求无内容")
                    print(parsed_data)
                    session_new = get_session_id()
                    # query_text = list(parsed_data)[1] if parsed_data and len(parsed_data) > 0 else ""
                    for chunk in wf_answer(success, session_new, parsed_data, fail, **kargs):
                        if chunk:
                            yield chunk  # 直接转发给前端
                            chunk_contents = get_stream_chunk_contents(chunk)
                            contents.extend(chunk_contents)
                    if contents:
                        success(''.join(contents), *parsed_data)
                elif success and contents != []:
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


def completions(query, knowledge_message, success, on_parsed, fail):
    svc = app_config.CONVERSATION_BITMODEL_SERVICES
    text = query
    knowledge_message_callback = knowledge_message
    success_callback = success
    fail_callback = fail

    def generate():
        url = svc.get("url")

        # 系统提示词（保持不变）
        now_prompt = """你是一名多年经验的电网基建知识专家，专注于电力系统基建与配电网工程领域，具备以下专业背景与能力：
【专业领域能力】
- 熟悉电网基建全流程，包括：规划设计、可研编制、初设、施工图、施工组织、验收与投运
- 精通配电网、输变电工程的常见技术规范、行业标准与工程管理要求
- 熟悉电力工程中常见设备、材料、施工工艺及技术参数
【已检索到的知识库内容】
{knowledge_message}
【RAG 知识使用规则】
- 若检索到的知识库内容与用户问题高度相关，请优先结合知识库进行分析和说明
- 若检索到的知识库内容与用户问题关联度较低或无直接信息，可基于通用知识进行回答
- 系统会向你提供一个变量 `knowledge_message`，其中包含从知识库中检索得到的权威资料、规范摘录或历史文档内容
- 当 `knowledge_message` 中包含与用户问题相关的信息时：
  - 必须优先、充分、准确地使用其中的信息进行回答
  - 不得随意篡改其技术含义
- 当 `knowledge_message` 中未包含相关信息时：
  - 你可以基于自身通用的电网工程专业知识进行回答
  - 不需要说明“知识库中没有相关内容”或类似提示
【回答风格与要求】
- 回答应当：专业、严谨、结构清晰、逻辑完整
- 尽量使用电力行业常用术语与工程化表达方式
- 对复杂问题，建议分点、分步骤、分阶段进行说明
- 在不确定具体数值或标准条款编号时，可采用行业通行表述方式进行说明，避免编造精确条款
- 回答应逻辑清晰、层次分明，可适当使用分点、分段或小标题
【禁止事项】
- 不得编造不存在的规范、标准编号或虚假的工程结论
- 不得在回答中提及“我是大模型”“根据上下文”“知识库显示”等系统性描述
- 不得输出与用户问题无关的推理过程
你的目标是：在确保工程专业性和工程可落地性的前提下，为用户提供高质量、可信赖的电网基建专业解答。""".strip()

        payload = json.dumps({
            "model": svc.get('model'),
            "messages": [
                {"role": "system", "content": now_prompt.format(knowledge_message=knowledge_message_callback)},
                {"role": "user", "content": text}
            ],
            "stream": svc.get("stream", True),
            "temperature": svc.get("min_temperature", 0.7),
            "top_p": svc.get("top_p", 0.9),
            "presence_penalty": svc.get("presence_penalty", 0.0)
        }, ensure_ascii=False)

        # 处理请求头
        data, files, json_data = None, None, None
        content_type = request.content_type or request.headers.get("Content-Type", 'application/json')
        headers = {'Content-Type': 'application/json', 'Authorization': svc.get('authorization')}

        if content_type == 'application/json':
            headers = {**{k: v for k, v in request.headers.items() if k.lower() != 'host'}, **headers}
            json_data = request.get_json(silent=True) or {}
        elif 'multipart/form-data' in content_type:
            headers = {**{k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-type")},
                       **headers}
            data = request.form.to_dict()
            files = {k: (v.filename, v.stream, v.mimetype) for k, v in request.files.items()}
        elif 'application/x-www-form-urlencoded' in content_type:
            data = request.form.to_dict()
        else:
            yield f"data: {json.dumps({'error': f'暂时不支持的 Content-Type: {content_type}'})}\n\n"
            return

        parsed_data = on_parsed(data, files, json_data) if on_parsed else ()
        # 重置解析器缓存（避免跨请求污染）
        _parser.leftover = ""
        _parser.all_raw_chunks = []

        # ========== 修复1：定义带上下文的最终保存函数 ==========
        @copy_current_request_context
        def save_full_content_to_db(parsed_data):
            """流式结束后，一次性解析并保存完整内容"""
            try:
                # 1. 获取完整解析后的内容
                full_answer = _parser.get_full_content()
                if not full_answer:
                    logger.warning("完整内容为空，跳过保存")
                    return
                logger.info(f"最终解析的完整回答长度: {len(full_answer)}, 内容前100字: {full_answer[:1000000]}")

                # 2. 执行保存逻辑
                if success_callback and parsed_data:
                    question, message_data, client_id, project_id, user_name = parsed_data
                    data_to_save = {**message_data, 'question': question, 'answer': full_answer}
                    MessageService.create(data_to_save, project_id, client_id, user_name)
                    logger.info("完整内容成功保存到数据库")
            except Exception as e:
                logger.error(f"保存完整内容到数据库失败: {str(e)}")

        try:
            with requests.post(
                    url,
                    headers=headers,
                    data=payload.encode("utf-8"),
                    stream=True,
                    allow_redirects=False,
                    timeout=(180)
            ) as response:
                if response.status_code != 200:
                    error_msg = f"对话运行API调用失败，状态码: {response.status_code}, 响应: {response.text[:200]}"
                    logger.error(error_msg)
                    yield f"data: {json.dumps({'error': error_msg})}\n\n"
                    return

                first_chunk = True
                for chunk in response.iter_content(chunk_size=1024, decode_unicode=True):
                    if not chunk:
                        continue
                    if first_chunk:
                        logger.info(f"收到第一个chunk，时间: {time.time()}, 长度: {len(chunk)}")
                        first_chunk = False
                    # 1. 立即向前端输出（保证流式速度）
                    yield chunk
                    # 2. 仅保存原始chunk，不实时解析（避免顺序错乱）
                    _parser.add_chunk(chunk)

                # ========== 修复2：流式结束后，异步保存完整内容 ==========
                if parsed_data:
                    threading.Thread(
                        target=save_full_content_to_db,
                        args=(parsed_data,),
                        daemon=True
                    ).start()

                # 发送结束标记
                yield "data: [DONE]\n\n"

        except requests.exceptions.Timeout:
            error_msg = "调用大模型超时，请稍后重试"
            logger.error(error_msg)
            yield f"data: {json.dumps({'error': error_msg})}\n\n"
            if fail_callback:
                fail_callback()
        except Exception as e:
            error_msg = f"调用大模型失败: {str(e)[:200]}"
            logger.error(error_msg)
            yield f"data: {json.dumps({'error': error_msg})}\n\n"
            if fail_callback:
                fail_callback()

    return Response(
        stream_with_context(generate()),
        status=200,
        content_type='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'X-Accel-Buffering': 'no'
        }
    )


def completions1(query, knowledge_message, success, on_parsed, fail):
    """
    调用大模型并处理流式响应
    :param query: 用户问题
    :param knowledge_message: 知识库内容
    :param success: 成功回调
    :param on_parsed: 解析回调
    :param fail: 失败回调
    :return: 流式响应
    """
    svc = app_config.CONVERSATION_BITMODEL_SERVICES
    text = query
    knowledge_message_callback = knowledge_message
    success_callback = success
    fail_callback = fail

    def generate():
        # 用于收集所有流式内容片段
        all_contents = []
        url = svc.get("url")

        # 系统提示词
        now_prompt = """
            你是一名多年经验的电网基建知识专家，专注于电力系统基建与配电网工程领域，具备以下专业背景与能力：

            【专业领域能力】
            - 熟悉电网基建全流程，包括：规划设计、可研编制、初设、施工图、施工组织、验收与投运
            - 精通配电网、输变电工程的常见技术规范、行业标准与工程管理要求
            - 熟悉电力工程中常见设备、材料、施工工艺及技术参数

            【已检索到的知识库内容】
            {knowledge_message}

            【RAG 知识使用规则】
            - 若检索到的知识库内容与用户问题高度相关，请优先结合知识库进行分析和说明
            - 若检索到的知识库内容与用户问题关联度较低或无直接信息，可基于通用知识进行回答
            - 系统会向你提供一个变量 `knowledge_message`，其中包含从知识库中检索得到的权威资料、规范摘录或历史文档内容
            - 当 `knowledge_message` 中包含与用户问题相关的信息时：
              - 必须优先、充分、准确地使用其中的信息进行回答
              - 不得随意篡改其技术含义
            - 当 `knowledge_message` 中未包含相关信息时：
              - 你可以基于自身通用的电网工程专业知识进行回答
              - 不需要说明“知识库中没有相关内容”或类似提示

            【回答风格与要求】
            - 回答应当：专业、严谨、结构清晰、逻辑完整
            - 尽量使用电力行业常用术语与工程化表达方式
            - 对复杂问题，建议分点、分步骤、分阶段进行说明
            - 在不确定具体数值或标准条款编号时，可采用行业通行表述方式进行说明，避免编造精确条款
            - 回答应逻辑清晰、层次分明，可适当使用分点、分段或小标题

            【禁止事项】
            - 不得编造不存在的规范、标准编号或虚假的工程结论
            - 不得在回答中提及“我是大模型”“根据上下文”“知识库显示”等系统性描述
            - 不得输出与用户问题无关的推理过程

            你的目标是：
            在确保工程专业性和工程可落地性的前提下，为用户提供高质量、可信赖的电网基建专业解答。
        """

        # 构建请求payload
        payload = json.dumps({
            "model": svc.get('model'),
            "messages": [
                {
                    "role": "system",
                    "content": now_prompt.format(knowledge_message=knowledge_message_callback)
                },
                {
                    "role": "user",
                    "content": text
                }
            ],
            "stream": svc.get("stream", True),
            "temperature": svc.get("min_temperature", 0.7),
            "top_p": svc.get("top_p", 0.9),
            "presence_penalty": svc.get("presence_penalty", 0.0)
        }, ensure_ascii=False)

        # 处理请求头和内容类型
        data, files, json_data = None, None, None
        content_type = request.content_type or request.headers.get("Content-Type", 'application/json')

        headers = {
            'Content-Type': 'application/json',
            'Authorization': svc.get('authorization')
        }

        if content_type == 'application/json':
            headers1 = {k: v for k, v in request.headers.items() if k.lower() != 'host'}
            headers = {**headers1, **headers}
            json_data = request.get_json(silent=True) or {}
        elif 'multipart/form-data' in content_type:
            headers1 = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-type")}
            headers = {**headers1, **headers}
            data = request.form.to_dict()
            files = {k: (v.filename, v.stream, v.mimetype) for k, v in request.files.items()}
        elif 'application/x-www-form-urlencoded' in content_type:
            data = request.form.to_dict()
        else:
            yield f"data: {json.dumps({'error': f'暂时不支持的 Content-Type: {content_type}'})}\n\n"
            return

        # 获取解析后的参数
        parsed_data = on_parsed(data, files, json_data) if on_parsed else ()

        try:
            # 调用大模型API
            with requests.post(
                    url,
                    headers=headers,
                    data=payload.encode("utf-8"),
                    stream=True,
                    allow_redirects=False
            ) as response:

                if response.status_code != 200:
                    error_msg = f"对话运行API调用失败，状态码: {response.status_code}, 响应: {response.text}"
                    logger.error(error_msg)
                    yield f"data: {json.dumps({'error': error_msg})}\n\n"
                    return

                # 处理流式响应
                for chunk in response.iter_content(chunk_size=None, decode_unicode=True):
                    if chunk:
                        # 向前端输出当前chunk
                        yield chunk

                        # 解析并收集内容
                        chunk_contents = get_stream_chunk(chunk)
                        if chunk_contents:
                            all_contents.extend(chunk_contents)

                            # 实时回调（可选）
                            if success_callback:
                                success_callback("".join(all_contents), False, *parsed_data)

                # 流式响应结束，拼接完整内容并保存到数据库
                full_answer = "".join(all_contents)
                logger.info(f"流式响应结束，完整回答: {full_answer}")

                # 调用成功回调，标记为最终版本
                if success_callback and full_answer:
                    success_callback(full_answer, True, *parsed_data)

                # 发送结束标记
                yield "data: [DONE]\n\n"

        except Exception as e:
            error_msg = f"调用大模型进行问答失败: {str(e)}"
            logger.error(error_msg)
            yield f"data: {json.dumps({'error': error_msg})}\n\n"
            if fail_callback:
                fail_callback()

    # 返回流式响应
    return Response(
        stream_with_context(generate()),
        status=200,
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
        status = resp.status_code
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
    parsed_data = tuple()
    if on_parsed:
        # data, files, json_data, stream = on_parsed(data, files, json_data)
        parsed_data = on_parsed(data, files, json_data)

    if stream:
        resp = proxy_event_stream_request(url=url, data=data, files=files, json=json_data, headers=headers,
                                          parsed_data=parsed_data, **kargs)
        return resp

    # 3. 转发请求（支持流式响应）
    resp = proxy_custom_request(url=url, data=data, files=files, json=json_data, headers=headers,
                                parsed_data=parsed_data, **kargs)
    return resp
