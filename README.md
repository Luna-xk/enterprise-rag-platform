# Enterprise RAG Platform

面向 **AI / RAG 后端（Python）** 岗位的私有知识库作品集。完整覆盖：文档摄取 → 可观测流水线 → 混合检索调试 → SSE 流式问答与引用溯源。同一 Next.js 按角色分流：**Admin 管理端** 与 **User 客服弹窗**。

> 本项目定位为 Python AI/RAG 后端能力展示，与 Java 企业业务栈互补，而非 Spring Boot 重写。

> Production-minded private RAG with FastAPI · pgvector · Celery · Ollama · Next.js

## 效果预览

| 管理端流水线 | 检索调试台 |
|--------------|------------|
| ![流水线](docs/screenshots/admin-pipeline.png) | ![调试](docs/screenshots/retrieval-debug.png) |

| 管理端 RAG 问答测试 | 用户端客服弹窗 |
|--------------------|----------------|
| ![问答测试](docs/screenshots/rag-test.png) | ![客服](docs/screenshots/user-chatbot.png) |

| 流式问答与引用 | 知识库与文档 |
|----------------|--------------|
| ![问答](docs/screenshots/chat-citations.png) | ![知识库](docs/screenshots/knowledge-base.png) |

| 模型设置 | 登录 / 注册 |
|----------|-------------|
| ![设置](docs/screenshots/model-settings.png) | ![登录](docs/screenshots/auth.png) |

> `admin-pipeline` / `retrieval-debug` / `rag-test` / `user-chatbot` 目前为占位图（由已有截图复制，避免 GitHub 裂图）。请在本地按真实页面截图后**同名覆盖**再 push。

## 项目亮点

- **双角色同一前端**：`role=admin|user`；Admin → `/admin/*`，User → `/` + 右下角 AI 客服
- **可观测摄取流水线**：上传后默认自动跑通；解析 / 切分 / 向量化可查看结果并单独重跑
- **切片随库配置**：`chunk_size` / `overlap` / `category`；公开演示库 `is_public`
- **检索调参与调试**：TopK + `similarity_threshold`；检索调试台 + 管理端 RAG 问答测试
- **用户与账号**：管理员可启停用户、调整角色；个人中心支持修改密码
- **多用户隔离**：JWT + Refresh Cookie；知识库按所有者隔离，公开库可供登录用户检索
- **带引用问答**：SSE（`meta` / `token` / `citations` / `done` / `error`）
- **可插拔模型**：默认本地 Ollama；可改环境变量切云端
- **工程化**：Alembic、结构化日志、Ruff / mypy / pytest、GitHub Actions

数据分层与存储选型说明见：[docs/architecture-data-model.md](docs/architecture-data-model.md)（四层模型 + 单库 vs MySQL/PG 双库）。

## 架构

```mermaid
flowchart TB
  subgraph web [Next.js]
    Admin[Admin 流水线/调试]
    UserHome[用户首页 + 客服弹窗]
  end
  Admin --> API[FastAPI]
  UserHome --> API
  API --> PG[(PostgreSQL + pgvector)]
  API --> Redis[(Redis)]
  Redis --> Worker[Celery Worker]
  Worker --> Parse[parse]
  Parse --> Chunk[chunk]
  Chunk --> Embed[embed]
  Embed --> PG
  API --> Retrieve[FTS + Vector + RRF + 阈值]
  Retrieve --> PG
```

```text
apps/
├── api/                 # FastAPI + Celery（Python AI/RAG 后端）
│   ├── alembic/
│   ├── src/rag_api/
│   │   ├── auth/        # 认证与角色
│   │   ├── admin/       # 用户启停与角色
│   │   ├── knowledge/   # 知识库、文档详情/片段、重跑
│   │   ├── ingestion/   # 分阶段索引
│   │   ├── retrieval/   # 混合检索 + debug
│   │   ├── chat/        # 会话与 SSE
│   │   ├── providers/   # Chat / Embedding / Rerank
│   │   └── core/
│   └── tests/
└── web/                 # Next.js（/admin/* 与用户端）
```

## 快速开始（本地开发）

### 前置条件

| 依赖 | 说明 |
|------|------|
| Python 3.12+ | 后端 |
| [uv](https://docs.astral.sh/uv/) | 包管理 |
| Node.js 22+ | 前端 |
| Docker Desktop | PostgreSQL / Redis |
| [Ollama](https://ollama.com) | 本地 Embedding + Chat |

### 1. 克隆与环境变量

```bash
git clone https://github.com/Luna-xk/enterprise-rag-platform.git
cd enterprise-rag-platform

cp .env.example .env
cp .env.example apps/api/.env
```

请修改 `JWT_SECRET`、`POSTGRES_PASSWORD`。将管理员邮箱写入 `ADMIN_EMAILS`（逗号分隔），注册时自动升为 `admin`。

关键默认：

| 变量 | 推荐值 |
|------|--------|
| `CHAT_MODEL_ENDPOINT` | `http://localhost:11434/v1` |
| `EMBEDDING_MODEL_ENDPOINT` | `http://localhost:11434/v1` |
| `EMBEDDING_DIMENSIONS` | `768`（匹配 `nomic-embed-text`） |
| `ADMIN_EMAILS` | `you@example.com` |

### 2. 拉取 Ollama 模型

```bash
ollama pull nomic-embed-text
ollama pull qwen2.5:3b
```

### 3. 启动基础设施与迁移

```bash
docker compose up -d postgres redis

make sync
uv --directory apps/api run alembic upgrade head
make web-install
```

### 4. 启动三个进程

```bash
# 终端 1 — API
make run

# 终端 2 — Worker（必须，否则文档不会索引）
make worker

# 终端 3 — Web
make web-dev
```

| 入口 | URL |
|------|-----|
| 用户端 | http://127.0.0.1:3000 |
| 管理端 | http://127.0.0.1:3000/admin（需 admin 角色） |
| Swagger | http://127.0.0.1:8000/docs |
| Health | http://127.0.0.1:8000/api/health |

### 5. 演示路径（约 5 分钟）

**管理端（`ADMIN_EMAILS` 中的账号）**

1. 登录后进入 `/admin` → 创建知识库（设置 chunk/overlap，可选「公开演示库」）
2. 上传文档，观察流水线：解析 → 切分 → 向量化；可点「重跑」
3. 打开文档详情查看解析文本与片段表
4. `/admin/retrieval-debug`：调 TopK / 阈值，查看命中分数
5. `/admin/rag-test`：完整 RAG 问答测试（流式回答 + 引用来源）
6. `/admin/users`：启停用户、调整角色；`/admin/profile` 修改密码
7. `/admin/settings`：模型与 `similarity_threshold`

**用户端**

1. 普通账号登录首页 → 右下角「AI 客服」；点击邮箱进入 `/profile` 改密
2. 选择公开库或自有库 → 流式问答 + 引用

上传大小默认上限：**20MB**（`MAX_UPLOAD_MB`）。

## Docker 一键部署

```bash
cp .env.example .env
# 编辑密钥与 ADMIN_EMAILS 后：
docker compose up -d --build
```

服务：`web`、`api`（启动时执行 Alembic）、`worker`、`postgres`、`redis`。

可选本地模型容器：

```bash
docker compose --profile local-model up -d ollama
```

## 测试与质量门禁

```bash
# 后端（需 Postgres）
export TEST_DATABASE_URL="postgresql+asyncpg://rag:replace-with-postgres-password@localhost:5432/rag"
make test
make lint
make typecheck

# 前端
make web-test
make web-build
```

## 切换 OpenAI-compatible 云端模型

修改 `apps/api/.env`：

```bash
CHAT_MODEL_ENDPOINT=https://api.openai.com/v1
CHAT_MODEL_API_KEY=sk-...
EMBEDDING_MODEL_ENDPOINT=https://api.openai.com/v1
EMBEDDING_MODEL_API_KEY=sk-...
EMBEDDING_DIMENSIONS=1536   # 若使用 text-embedding-3-small，需同步改维度与迁移策略
```

Web 设置页只改**模型名**；密钥与 Base URL 仅在服务端环境变量中配置。

> 当前仓库默认按 Ollama `nomic-embed-text` 的 **768 维** 设计。若改用 1536 维云端 Embedding，需调整 `EMBEDDING_DIMENSIONS` 并重建向量列 / 索引。

## 常见问题

| 现象 | 处理 |
|------|------|
| 注册 `Failed to fetch` | 确认 API 在 `:8000` 且已启用 CORS；前端用 `127.0.0.1:3000` |
| 登录后不是管理端 | 检查 `ADMIN_EMAILS` 是否包含该邮箱（注册时生效） |
| 文档 `failed`：model not found | `ollama pull` 对应模型；设置页模型名与 `ollama list` 一致 |
| `Embedding vectors must have N dimensions` | `EMBEDDING_DIMENSIONS` 与模型输出维数一致（nomic=768） |
| 问答「没有找到资料」 | 文档须为 `succeeded`；可在检索调试台降低阈值 |
| 上传后一直 queued | 启动 `make worker`，并检查 Redis |

## 截图清单

```text
docs/screenshots/
├── admin-pipeline.png       # 管理端文档流水线（请用真实截图覆盖占位）
├── retrieval-debug.png      # 检索调试台（请用真实截图覆盖占位）
├── rag-test.png             # 管理端 RAG 问答测试（请用真实截图覆盖占位）
├── user-chatbot.png         # 用户端 AI 客服弹窗（请用真实截图覆盖占位）
├── chat-citations.png       # 流式回答 + 引用
├── knowledge-base.png       # 知识库 / 文档状态
├── model-settings.png       # 模型设置
└── auth.png                 # 登录或注册
```

占位说明见 [`docs/screenshots/README.md`](docs/screenshots/README.md)。

## 安全边界

- 不提交 `.env`、上传文件目录、本地缓存
- 模型 API Key 仅服务端环境变量
- 上传路径使用 UUID，不信任用户文件名
- 资源接口校验所有者；公开库仅允许检索问答

## License

[MIT](LICENSE)
