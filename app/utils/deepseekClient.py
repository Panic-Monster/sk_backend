import requests
import json
from typing import Callable, Optional, Dict, Any, Union

class DeepSeekClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com/v1",
        default_model: str = "deepseek-chat",
        timeout: int = 30,
        max_retries: int = 3
    ):
        """
        初始化 DeepSeek 客户端
        
        :param api_key: DeepSeek API 密钥
        :param base_url: API基础地址
        :param default_model: 默认使用的模型
        :param timeout: 请求超时时间(秒)
        :param max_retries: 最大重试次数
        """
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')
        self.default_model = default_model
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        
    def chat(
        self,
        message: list,
        model: Optional[str] = None,
        stream: bool = False,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        on_message: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        on_complete: Optional[Callable[[str], None]] = None,
        extra_params: Optional[Dict[str, Any]] = None
    ) -> Union[str, dict]:
        """
        聊天方法（支持流式和非流式）
        
        :param message: 消息列表，格式: [{"role": "user", "content": "你的问题"}]
        :param model: 使用的模型
        :param stream: 是否使用流式输出
        :param temperature: 生成文本的随机性 (0-1)
        :param max_tokens: 最大生成token数
        :param on_message: 流式模式下收到消息时的回调函数
        :param on_error: 发生错误时的回调函数
        :param on_complete: 完成时的回调函数
        :param extra_params: 额外的API参数
        :return: 流式模式返回完整文本，非流式模式返回完整响应字典
        """
        model = model or self.default_model
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "model": model,
            "message": message,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream
        }
        
        if extra_params:
            payload.update(extra_params)
            
        if stream:
            headers["Accept"] = "text/event-stream"
            return self._handle_stream(
                url, headers, payload, on_message, on_error, on_complete
            )
        else:
            return self._handle_normal_request(url, headers, payload)
            
    def _handle_stream(
        self,
        url: str,
        headers: dict,
        payload: dict,
        on_message: Optional[Callable[[str], None]],
        on_error: Optional[Callable[[Exception], None]],
        on_complete: Optional[Callable[[str], None]]
    ) -> str:
        """处理流式请求"""
        full_response = ""
        retry_count = 0
        
        while retry_count <= self.max_retries:
            try:
                with self.session.post(
                    url,
                    headers=headers,
                    json=payload,
                    stream=True,
                    timeout=self.timeout
                ) as response:
                    response.raise_for_status()
                    
                    for line in response.iter_lines():
                        if line:
                            decoded_line = line.decode('utf-8').strip()
                            if decoded_line.startswith("data:"):
                                try:
                                    data = json.loads(decoded_line[5:])
                                    if 'choices' in data and len(data['choices']) > 0:
                                        delta = data['choices'][0].get('delta', {})
                                        content = delta.get('content', '')
                                        if content:
                                            full_response += content
                                            if callable(on_message):
                                                on_message(content)
                                except json.JSONDecodeError as e:
                                    if callable(on_error):
                                        on_error(e)
                                    continue
                                    
                    if callable(on_complete):
                        on_complete(full_response)
                    return full_response
                    
            except requests.exceptions.RequestException as e:
                retry_count += 1
                if retry_count > self.max_retries:
                    if callable(on_error):
                        on_error(e)
                    raise
                continue
                
        return full_response
        
    def _handle_normal_request(
        self,
        url: str,
        headers: dict,
        payload: dict
    ) -> dict:
        """处理普通请求"""
        retry_count = 0
        
        while retry_count <= self.max_retries:
            try:
                response = self.session.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout
                )
                response.raise_for_status()
                return response.json()
            except requests.exceptions.RequestException as e:
                retry_count += 1
                if retry_count > self.max_retries:
                    raise
                continue


# 使用示例
# if __name__ == "__main__":
#     # 初始化客户端
#     client = DeepSeekClient(
#         api_key="sk-kdlnjrommfadkbtheeifdppiyilttyffjyixoznnsaieelkv",
#         # default_model="deepseek-chat",
#         default_model="Qwen/QwQ-32B",
#         base_url="https://api.siliconflow.cn/v1",
#     )
    
#     # 1. 流式调用示例
#     print("=== 流式调用 ===")
#     def stream_callback(content: str):
#         print(content, end='', flush=True)
        
#     # message = [{"role": "user", "content": "用Python实现快速排序并解释"}]
#     message = [{"role": "user", "content": "你好"}]
#     # stream_response = client.chat(
#     #     message=message,
#     #     stream=True,
#     #     on_message=stream_callback
#     # )
#     # print("\n流式响应完整长度:", len(stream_response))
    
#     # 2. 非流式调用示例
#     print("\n=== 非流式调用 ===")
#     normal_response = client.chat(
#         message=message,
#         stream=False
#     )
#     print("完整响应:")
#     print(json.dumps(normal_response, indent=2, ensure_ascii=False))
#     print("回答内容:", normal_response['choices'][0]['message']['content'])