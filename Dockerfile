# =========================================================
# Skill Manager Backend — Multi-stage Dockerfile
# =========================================================
# Stage 1: 安装依赖（利用层缓存）
FROM python:3.13-slim AS deps

# 安装 uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

WORKDIR /app

# 拷贝依赖声明文件（变动少，优先缓存）
COPY pyproject.toml uv.lock ./

# 安装项目依赖到虚拟环境
RUN uv sync --frozen --no-dev --no-install-project

# =========================================================
# Stage 2: 运行时镜像
# =========================================================
FROM python:3.13-slim AS runtime

# 安装系统依赖（sentence-transformers 需要 libgomp）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 从 deps 阶段拷贝虚拟环境
COPY --from=deps /app/.venv /app/.venv

# 拷贝应用代码
COPY . .

# 确保 .venv/bin 在 PATH 中
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app"
ENV PYTHONUNBUFFERED=1

# 技能缓存目录
RUN mkdir -p /app/.skills /tmp/skill_manager_skills

# 暴露端口
EXPOSE 8000

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# 启动命令
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
