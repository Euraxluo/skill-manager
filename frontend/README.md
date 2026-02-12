# Skill Editor Frontend

技能编辑器前端应用，支持完整的技能管理功能。

## 功能特性

- 📝 技能创建和编辑（YAML + Markdown）
- 📂 多文件管理（支持 Office、CSV、图片等）
- 🔍 语义搜索技能
- 📊 版本历史管理
- 🎨 Monaco 编辑器集成
- 📷 实时预览

## 技术栈

- React 18 + TypeScript
- Vite
- TailwindCSS
- Monaco Editor
- OnlyOffice Document Server

## 快速开始

### 前提条件

- Node.js 18+
- pnpm（推荐）或 npm
- 后端服务运行中

### 安装依赖

```bash
pnpm install
```

### 环境配置

创建 `.env` 文件（参考 `.env.local`）：

```bash
# API后端地址
VITE_API_BASE_URL=http://localhost:8000
```

### 开发模式

```bash
pnpm dev
```

访问 `http://localhost:5173`

## 与后端联调

### 1. 启动 MinIO（S3存储）

```bash
cd ../  # 到 skill 目录
./setup-minio.sh
```

MinIO 控制台：http://localhost:9001
- 用户名：minioadmin
- 密码：minioadmin

### 2. 启动后端服务

```bash
cd ../  # 到 skill 目录

# 确保有 .env.local 文件配置了 S3 信息
python -m opencode.skill.main
```

后端API：http://localhost:8000

### 3. 启动前端

```bash
pnpm dev
```

前端界面：http://localhost:5173

## 项目结构

```
frontend/
├── components/          # React组件
│   ├── editor/         # 编辑器相关组件
│   └── ui/             # 通用UI组件
├── hooks/              # 自定义Hooks
├── lib/                # 工具库
│   └── api.ts          # API客户端
├── pages/              # 页面组件
├── store/              # 状态管理
├── types.ts            # TypeScript类型定义
└── utils/              # 工具函数
```

## API 对接说明

前端通过 `lib/api.ts` 与后端通信：

- `GET /v1/skills` - 获取技能列表
- `POST /v1/skills/query` - 语义搜索
- `GET /v1/skills/{id}` - 获取技能详情
- `POST /v1/skills` - 保存草稿
- `POST /v1/skills/publish` - 发布技能
- `GET /v1/skills/{id}/versions` - 版本历史
- `DELETE /v1/skills/{id}` - 删除技能

## 常见问题

### CORS错误

确保后端已启用CORS（`main.py`中已配置）

### 连接失败

检查 `.env` 中的 `VITE_API_BASE_URL` 是否正确

### MinIO无法访问

确保 Docker 服务正常运行，端口9000和9001未被占用

## 构建生产版本

```bash
pnpm build
```

构建产物在 `dist/` 目录
