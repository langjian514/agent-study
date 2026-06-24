# ======================================================
# Agentic RAG System Backend
# ======================================================

# ---- Build Stage ----
FROM python:3.11-slim AS builder

WORKDIR /build

RUN rm -f /etc/apt/sources.list.d/*.sources 2>/dev/null; \
    rm -f /etc/apt/sources.list.d/*.list 2>/dev/null; \
    echo "deb http://mirrors.ustc.edu.cn/debian trixie main" > /etc/apt/sources.list && \
    echo "deb http://mirrors.ustc.edu.cn/debian trixie-updates main" >> /etc/apt/sources.list && \
    echo "deb http://mirrors.ustc.edu.cn/debian-security trixie-security main" >> /etc/apt/sources.list

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ python3-dev libpython3-dev \
    libmagic-dev default-libmysqlclient-dev libssl-dev libffi-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

COPY requirements.txt .

RUN pip install --no-cache-dir \
    --timeout 120 --retries 5 \
    -i https://pypi.tuna.tsinghua.edu.cn/simple \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    --extra-index-url https://pypi.org/simple \
    -r requirements.txt

# ---- Runtime Stage ----
FROM python:3.11-slim

WORKDIR /app

RUN rm -f /etc/apt/sources.list.d/*.sources 2>/dev/null; \
    rm -f /etc/apt/sources.list.d/*.list 2>/dev/null; \
    echo "deb http://mirrors.ustc.edu.cn/debian trixie main" > /etc/apt/sources.list && \
    echo "deb http://mirrors.ustc.edu.cn/debian trixie-updates main" >> /etc/apt/sources.list && \
    echo "deb http://mirrors.ustc.edu.cn/debian-security trixie-security main" >> /etc/apt/sources.list

RUN apt-get update && apt-get install -y --no-install-recommends \
    libmagic1 default-libmysqlclient-dev \
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages

# Copy application code first (frequent changes) so it invalidates independently
COPY app/ ./app/

# Then copy everything else (config files, uploads dir, etc.)
COPY . .

RUN mkdir -p /app/uploads

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV HF_ENDPOINT=https://hf-mirror.com
ENV HF_HUB_DISABLE_SYMLINKS_WARNING=1

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
