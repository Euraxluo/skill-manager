#!/bin/bash
# MinIO 初始化脚本

set -e

echo "🚀 Starting MinIO setup..."

# 启动 MinIO
docker-compose up -d

# 等待 MinIO 启动
echo "⏳ Waiting for MinIO to be ready..."
sleep 5

# 检查 MinIO 是否健康
until curl -f http://localhost:9000/minio/health/live 2\u003e/dev/null; do
    echo "Waiting for MinIO..."
    sleep 2
done

echo "✅ MinIO is ready!"
echo ""
echo "📊 MinIO Console: http://localhost:9001"
echo "   Username: minioadmin"
echo "   Password: minioadmin"
echo ""
echo "🔧 API Endpoint: http://localhost:9000"
echo ""
echo "💡 Next steps:"
echo "   1. Start backend: uv run python main.py"
echo "   2. Start frontend: cd frontend \u0026\u0026 pnpm dev"
