#FROM python:3.12.9-slim
# FROM python:3.12.9
ARG TARGETPLATFORM=linux/amd64
FROM --platform=$TARGETPLATFORM python:3.12.9-slim

# 设置清华源
RUN echo "deb https://mirrors.tuna.tsinghua.edu.cn/debian/ bookworm main contrib non-free" > /etc/apt/sources.list && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/debian/ bookworm-updates main contrib non-free" >> /etc/apt/sources.list && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/debian-security bookworm-security main contrib non-free" >> /etc/apt/sources.list

# 设置时区
ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# 安装LibreOffice和Python支持
RUN apt-get update && apt-get install -y --no-install-recommends \
        # 基础依赖
        libjpeg-dev \
        zlib1g-dev \
        libpng-dev \
        libpq-dev \
        libffi-dev \
        libssl-dev \
        # 中文字体
        fonts-wqy-zenhei \
        fonts-noto-cjk \
        # LibreOffice核心
        libreoffice \
        # Python支持包
        python3-uno \
        libreoffice-script-provider-python \
        # 系统Python3（确保兼容性）
        python3 \
        python3-dev \
    && rm -rf /var/lib/apt/lists/*

# 关键：创建Python符号链接
RUN ln -sf /usr/local/bin/python3 /usr/bin/python3 && \
    ln -sf /usr/local/bin/python3 /usr/bin/python && \
    ln -sf /usr/local/bin/python3 /usr/lib/libreoffice/program/python && \
    ln -sf /usr/local/bin/python3 /usr/lib/libreoffice/program/python3

# 设置环境变量
ENV PYTHONPATH=/usr/lib/python3/dist-packages:/usr/local/lib/python3.12/site-packages
ENV UNO_PATH=/usr/lib/libreoffice/program
ENV PATH=$PATH:/usr/lib/libreoffice/program

# 创建LibreOffice Python目录结构
RUN mkdir -p /usr/lib/libreoffice/program/python-core-3.12.0/lib/python3.12 && \
    ln -sf /usr/local/lib/python3.12 /usr/lib/libreoffice/program/python-core-3.12.0/lib/python3.12

# 复制uno模块到Python路径
RUN cp -r /usr/lib/python3/dist-packages/uno* /usr/local/lib/python3.12/site-packages/ 2>/dev/null || true

WORKDIR /app

# 先单独拷贝requirements文件（利用Docker缓存层）
COPY requirements.txt .

RUN mkdir -p /usr/local/share/fonts/simsun/
COPY ./simsun.ttc /usr/local/share/fonts/simsun/
RUN fc-cache -f -v

# 升级 pip 并安装依赖 + 卸载错误的 pathlib、fitz 包
RUN pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple \
    && pip uninstall -y fitz || true \
    && pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple \
    && rm -f /usr/local/lib/python3.12/site-packages/pathlib.py \
    && rm -rf /usr/local/lib/python3.12/site-packages/pathlib.*


COPY . ./

# 默认使用test配置
ENV APP_ENV=test
# 设置环境变量
ENV HOME=/tmp
ENV PATH=$PATH:/usr/lib/libreoffice/program

VOLUME ["/app", "/app/app/static", "/app/configs", "/app/templates"]
EXPOSE 5000
# CMD ["python", "run.py"]

# 环境可调：不设置就走默认值
ENV APP_MODULE="run:create_app()" \
    WORKERS=4 \
    THREADS=4 \
    PORT=5000 \
    TIMEOUT=300

# 用 gunicorn 的 factory 模式启动 Flask（gthread 适配你现有的线程并发）
CMD ["sh","-c","python -m gunicorn ${APP_MODULE} -k gthread --workers ${WORKERS} --threads ${THREADS} --bind 0.0.0.0:${PORT} --timeout ${TIMEOUT} --graceful-timeout 30 --keep-alive 75 --access-logfile - --error-logfile -"]
