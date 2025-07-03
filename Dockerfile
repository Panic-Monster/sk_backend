FROM python:3.12.9-slim
# FROM python:3.12.9

# 设置阿里云APT源
# 设置清华APT源
RUN echo 'deb https://mirrors.tuna.tsinghua.edu.cn/debian/ bookworm main non-free contrib' > /etc/apt/sources.list && \
    echo 'deb-src https://mirrors.tuna.tsinghua.edu.cn/debian/ bookworm main non-free contrib' >> /etc/apt/sources.list && \
    echo 'deb https://mirrors.tuna.tsinghua.edu.cn/debian-security bookworm-security main' >> /etc/apt/sources.list && \
    echo 'deb-src https://mirrors.tuna.tsinghua.edu.cn/debian-security bookworm-security main' >> /etc/apt/sources.list && \
    echo 'deb https://mirrors.tuna.tsinghua.edu.cn/debian/ bookworm-updates main non-free contrib' >> /etc/apt/sources.list && \
    echo 'deb-src https://mirrors.tuna.tsinghua.edu.cn/debian/ bookworm-updates main non-free contrib' >> /etc/apt/sources.list
# 安装必要的软件包
RUN apt-get update && apt-get install -y --no-install-recommends \
        # Pillow依赖
        libjpeg-dev \
        zlib1g-dev \
        libpng-dev \
        # 其他常见依赖
        libpq-dev \
        libmupdf-dev \
        libffi-dev \
        libssl-dev \
        # 中文字体
        fonts-wqy-zenhei \
        fonts-noto-cjk \
        fonts-arphic-ukai \
        fonts-arphic-uming \
        ttf-mscorefonts-installer \
        # 安装LibreOffice (使用Deb包而不是RPM)
        libreoffice \
        unoconv \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先单独拷贝requirements文件（利用Docker缓存层）
COPY requirements.txt .

# 升级 pip 并安装依赖
RUN pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple && pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

COPY . ./

# 默认使用prod配置
ENV FLASK_DEBUG=prod
# 设置环境变量
ENV HOME=/tmp
ENV PATH=$PATH:/usr/lib/libreoffice/program

VOLUME ["/app", "/app/app/static", "/app/configs", "/app/templates"]
EXPOSE 5000
CMD ["python", "run.py"]