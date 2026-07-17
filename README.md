# Enterprise RAG Platform

面向 **AI / RAG 后端** 岗位的私有知识库作品集项目。完整覆盖：文档摄取 → 异步索引 → 混合检索 → SSE 流式问答与引用溯源，并附带 Next.js 管理界面与 Docker 一键部署。

> Production-minded private RAG with FastAPI · pgvector · Celery · Ollama · Next.js

## 效果预览

| 知识库与文档状态 | 流式问答与引用 |
|------------------|----------------|
| ![知识库](docs/screenshots/knowledge-base.png) | ![问答](docs/screenshots/chat-citations.png) |

| 模型设置 | 注册 / 登录 |
|----------|-------------|
| ![设置](docs/screenshots/model-settings.png) | ![登录](docs/screenshots/auth.png) |

> 若本地尚未放入真实截图，可按下方「截图清单」自行补充后替换 `docs/screenshots/` 中的文件。

## 项目亮点

- **多用户隔离**：注册登录、Argon2、JWT + Refresh Cookie 轮换；知识库 / 文档 / 会话按用户隔离
- **异步摄取**：Celery 任务状态机（validating → indexing），SHA-256 去重，幂等写索引
- **混合检索**：PostgreSQL FTS + pgvector，RRF 融合，可选重排与上下文 token 预算
- **带引用问答**：SSE（`meta` / `token` / `citations` / `done` / `error`），引用快照落库
- **可插拔模型**：默认对接本地 Ollama（OpenAI-compatible）；可改环境变量切云端
- **工程化**：Alembic 迁移、结构化 JSON 日志、Ruff / mypy / pytest、GitHub Actions、Playwright E2E

## 架构

```mermaid
flowchart LR
    Browser[Next.js Web :3000] --> API[FastAPI :8000]
    API --> PG[(PostgreSQL + pgvector)]
    API --> Redis[(Redis)]
    Redis --> Worker[Celery Worker]
    Worker --> Parse[Parse / Clean / Chunk]
    Parse --> Embed[Embedding via Ollama]
    Embed --> PG
    API --> Chat[Chat via Ollama]
    API --> Retrieve[FTS + Vector + RRF]
    Retrieve --> PG
```

```text
apps/
├── api/                 # FastAPI + Celery
│   ├── alembic/         # 数据库迁移
│   ├── src/rag_api/
│   │   ├── auth/        # 认证
│   │   ├── knowledge/   # 知识库与上传
│   │   ├── ingestion/   # 解析切分与索引任务
│   │   ├── retrieval/   # 混合检索与上下文预算
│   │   ├── chat/        # 会话与 SSE
│   │   ├── providers/   # Chat / Embedding / Rerank
│   │   └── core/        # 配置、模型、日志
│   └── tests/
└── web/                 # Next.js 前端
    ├── src/app/
    ├── src/components/
    └── e2e/
```

## 快速开始（本地开发）

### 前置条件

| 依赖 | 说明 |
|------|------|
| Python 3.12+ | 后端 |
| [uv](https://docs.astral.sh/uv/) | 包管理 |
| Node.js 22+ | 前端 |
| Docker Desktop | PostgreSQL / Redis（或 Compose 全量） |
| [Ollama](https://ollama.com) | 本地 Embedding + Chat |

### 1. 克隆与环境变量

```bash
git clone https://github.com/Luna-xk/enterprise-rag-platform.git
cd enterprise-rag-platform

cp .env.example .env
cp .env.example apps/api/.env
```

请修改 `JWT_SECRET`、`POSTGRES_PASSWORD`，并保证根目录 `.env` 与 Compose 一致。

关键默认：

| 变量 | 推荐值 |
|------|--------|
| `CHAT_MODEL_ENDPOINT` | `http://localhost:11434/v1` |
| `EMBEDDING_MODEL_ENDPOINT` | `http://localhost:11434/v1` |
| `EMBEDDING_DIMENSIONS` | `768`（匹配 `nomic-embed-text`） |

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
| Web | http://127.0.0.1:3000 |
| Swagger | http://127.0.0.1:8000/docs |
| Health | http://127.0.0.1:8000/api/health |

### 5. 演示路径（约 3 分钟）

1. 注册账号 → 创建知识库  
2. **模型设置**：确认 Chat=`qwen2.5:3b`，Embedding=`nomic-embed-text`（新用户已是默认）  
3. 上传 `apps/web/e2e/fixtures/project-code.md`（或任意 PDF/DOCX/MD/TXT）  
4. 等待文档状态变为 **`succeeded`**  
5. 进入问答，提问：「**项目代号是什么？**」  
6. 应看到流式回答与引用（文档名 + 片段）

上传大小默认上限：**20MB**（`MAX_UPLOAD_MB`）。

## Docker 一键部署

```bash
cp .env.example .env
# 编辑密钥后：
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

E2E（需全栈 + Worker + 模型）：

```bash
cd apps/web && npx playwright install
make e2e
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
| 文档 `failed`：model not found | `ollama pull` 对应模型；设置页模型名与 `ollama list` 一致 |
| `Embedding vectors must have N dimensions` | `EMBEDDING_DIMENSIONS` 与模型输出维数一致（nomic=768） |
| 问答「没有找到资料」 | 文档须为 `succeeded`；问题尽量与文档内容相关；确认 Worker 在跑 |
| 上传后一直 queued | 启动 `make worker`，并检查 Redis |

## 截图清单（上传 GitHub 前建议补齐）

将真实截图保存为：

```text
docs/screenshots/
├── auth.png                 # 登录或注册页
├── knowledge-base.png       # 知识库列表 / 文档 succeeded
├── chat-citations.png       # 流式回答 + 引用
└── model-settings.png       # 模型设置页
```

## 安全边界

- 不提交 `.env`、上传文件目录、本地缓存  
- 模型 API Key 仅服务端环境变量  
- 上传路径使用 UUID，不信任用户文件名  
- 所有资源接口校验用户所有权  

## License

[MIT](LICENSE)
