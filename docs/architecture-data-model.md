# 四层数据模型与存储选型

本文说明本项目的知识数据分层，以及「单库 PostgreSQL」相对「MySQL 业务库 + PostgreSQL 向量库」的取舍，方便作品集面试时讲清架构边界。

## 四层数据模型

企业级 RAG 不应停在「调一次大模型」，而是把企业资料拆成可运营、可检索、可溯源的结构：

```text
KnowledgeBase（知识库）
  └── Document（知识文档）
        └── DocumentChunk / Segment（知识片段）
              └── Embedding（向量，本项目内嵌在片段行）
```

| 层级 | 本项目表/字段 | 职责 |
|------|----------------|------|
| 知识库 | `knowledge_bases` | 归属用户、分类、`chunk_size` / `overlap`、是否公开 |
| 文档 | `documents` | 上传文件元数据、解析状态、`parsed_text` |
| 片段 | `document_chunks` | 按库配置切分后的文本块、页码/章节、全文检索向量 |
| 向量 | `document_chunks.embedding` | pgvector 列，供相似度检索 |

对应流水线：

```mermaid
flowchart LR
  Upload[上传文档] --> Parse[解析纯文本]
  Parse --> Chunk[按 chunk/overlap 切分]
  Chunk --> Embed[Embedding 写入 pgvector]
  Embed --> Retrieve[TopK + 阈值过滤]
  Retrieve --> Prompt[拼接上下文]
  Prompt --> Generate[聊天模型生成]
  Generate --> Cite[返回资料来源]
```

与常见「四表拆开」（`knowledgesegment` + `knowledgesegment_vector`）相比：本项目把向量存在片段行上，逻辑层级相同，少一次 join，本地演示更简单；若未来要多 Embedding 模型并存，可再演进为独立向量表。

## 单库 vs 双库

### 本项目：单库 PostgreSQL + pgvector

- **业务数据**（用户、知识库、文档、会话、引用）与 **向量** 同库。
- 事务与外键一致，Docker Compose 一键起，适合作品集与中小规模私有部署。
- 混合检索可直接在同一库做 FTS + 向量 + RRF。

### 常见企业方案：MySQL + PostgreSQL/pgvector

| | 单库 PG（本项目） | MySQL + PG 双库 |
|--|-------------------|-----------------|
| 业务 CRUD | PostgreSQL | MySQL |
| 向量检索 | 同库 pgvector | 独立 PostgreSQL |
| 运维成本 | 低 | 高（两套备份、同步、故障域） |
| 事务边界 | 强一致 | 跨库最终一致 / 应用补偿 |
| 适用场景 | AI/RAG 演示、中小私有知识库 | 已有 MySQL 中台、向量单独扩缩容 |

**结论（面试可直接说）：**

- 双库适合「业务已在 MySQL、向量要独立扩容」的企业现状。
- 本项目刻意选单库，把精力放在 **RAG 全链路、可观测流水线、检索调参与引用溯源**；存储拓扑可按业务演进拆分，而不影响四层模型语义。

## 相关入口

- 管理端流水线：`/admin/knowledge-bases/[id]`
- 片段与解析预览：`/admin/knowledge-bases/[id]/documents/[docId]`
- 检索调试：`/admin/retrieval-debug`
- RAG 问答测试：`/admin/rag-test`
