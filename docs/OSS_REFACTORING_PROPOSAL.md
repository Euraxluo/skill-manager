# OSS 抽象层重构建议

## 当前架构分析

### 现状
目前 S3/OSS 操作分散在多个类中：

1. **`SplitBrainS3Loader`** (`loaders/s3/s3_loader.py`)
   - 负责从 S3 读取 skills
   - 管理 index/journal 的加载和合并
   - 处理优先级下载队列
   
2. **`S3SkillPublisher`** (`publisher.py`)
   - 负责写入 skills 到 S3
   - 管理 draft 保存和发布
   - 写入 journal/history 文件
   
3. **`JournalCompactor`** (`compactor.py`)
   - 负责 journal 压缩
   - 生成 snapshot
   - 归档旧 journal

**问题**：
- ❌ S3 客户端初始化重复（每个类都创建 `boto3.client`）
- ❌ S3 路径拼接逻辑分散各处
- ❌ 缺乏统一的错误处理和重试机制
- ❌ 难以 mock 和测试
- ❌ 配置管理不统一

## 重构方案

### 方案1：轻量级改进（推荐用于当前阶段）

创建 `S3StorageService` 基础服务类，专注于最底层的 S3 操作：

```
storage/
├── s3_client.py         # S3StorageService - 底层存储抽象
├── path_builder.py      # S3PathBuilder - 路径管理
└── retry_policy.py      # S3RetryPolicy - 重试策略
```

**优点**：
- ✅ 改动最小，风险低
- ✅ 保留现有业务逻辑分层
- ✅ 易于测试和 mock
- ✅ 可以逐步迁移

**缺点**：
- ⚠️ 仍需在多处调用底层服务

### 方案2：完全重构（未来考虑）

创建完整的 OSS 管理层，封装所有业务逻辑：

```
storage/
├── client/
│   ├── s3_client.py           # 底层客户端
│   └── path_manager.py        # 路径管理
├── services/
│   ├── skill_storage.py       # Skill CRUD 操作
│   ├── journal_service.py     # Journal 管理
│   ├── draft_service.py       # Draft 管理
│   └── version_service.py     # 版本历史管理
└── repository/
    └── skill_repository.py    # 仓储模式统一接口
```

**优点**：
- ✅ 完全的关注点分离
- ✅ 更好的可测试性
- ✅ 符合 DDD 模式

**缺点**：
- ❌ 大规模重构，风险高
- ❌ 可能破坏现有功能
- ❌ 学习曲线较高

## 具体实施建议（方案1）

### Step 1: 创建 S3StorageService

```python
# storage/s3_storage_service.py
class S3StorageService:
    """底层 S3 存储服务，统一管理所有 S3 操作"""
    
    def __init__(self, bucket: str, prefix: str, endpoint_url: str = None, **kwargs):
        self.bucket = bucket
        self.prefix = prefix
        self.s3_client = boto3.client('s3', endpoint_url=endpoint_url, **kwargs)
        
    async def put_object(self, key: str, body: str, content_type: str = None, **kwargs):
        """统一的文件上传接口"""
        
    async def get_object(self, key: str) -> str:
        """统一的文件读取接口"""
        
    async def list_objects(self, prefix: str, **kwargs) -> List[Dict]:
        """统一的文件列表接口"""
        
    async def copy_object(self, src_key: str, dest_key: str):
        """统一的文件复制接口"""
        
    async def delete_object(self, key: str):
        """统一的文件删除接口"""
        
    def build_path(self, *parts) -> str:
        """统一的路径构建"""
        return f"{self.prefix}{'/'.join(parts)}"
```

### Step 2: 重构现有类使用 S3StorageService

```python
# 修改 S3SkillPublisher
class S3SkillPublisher:
    def __init__(self, storage_service: S3StorageService, loader: SplitBrainS3Loader):
        self.storage = storage_service  # 使用注入的服务
        self.loader = loader
        
    async def save_draft(self, request):
        # 使用 storage 服务
        draft_key = self.storage.build_path(
            "skills", request.namespace, request.id, "draft", "SKILL.md"
        )
        await self.storage.put_object(draft_key, request.code, "text/markdown")
```

### Step 3: 逐步迁移

1. 保持向后兼容
2. 逐个文件迁移
3. 增加单元测试
4. 验证功能正常

## 迁移优先级

1. **高优先级**：统一 S3 client 初始化
2. **中优先级**：统一路径管理
3. **低优先级**：统一业务逻辑封装

## 风险评估

- **低风险**：创建新的 S3StorageService（不影响现有代码）
- **中风险**：修改 Publisher/Loader 使用新服务
- **高风险**：完全重构业务逻辑层

## 建议

**当前阶段**：
- ✅ 先完成方案1的 Step 1（创建 S3StorageService）
- ✅ 在新功能中使用新服务
- ⏸️ 暂缓大规模重构

**下一阶段**（功能稳定后）：
- 逐步迁移现有代码
- 增加集成测试
- 考虑引入方案2（如果团队规模扩大）
