FROM python:3.12.9-slim
# FROM python:3.12.9

WORKDIR /app

# 先单独拷贝requirements文件（利用Docker缓存层）
COPY requirements.txt .

# 升级 pip 并安装依赖
RUN pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple && pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

COPY . ./

# 默认使用prod配置
ENV FLASK_DEBUG=prod

VOLUME ["/app", "/app/app/static", "/app/configs", "/app/templates"]
EXPOSE 5000
CMD ["python", "run.py"]