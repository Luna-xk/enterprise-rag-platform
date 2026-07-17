# 上传 GitHub 自检清单

## 不要提交

- `.env` / `apps/api/.env`
- `data/`、`node_modules/`、`.next/`、`.venv/`
- `.superpowers/`、`docs/superpowers/`（已在 `.gitignore`）

## 建议提交

- `apps/api/`、`apps/web/`（含 `package-lock.json`）
- `compose.yaml`、`Makefile`、`.env.example`、`.github/`
- `README.md`、`LICENSE`、`docs/screenshots/`

## 推送前本地验证

```bash
export TEST_DATABASE_URL="postgresql+asyncpg://rag:replace-with-postgres-password@localhost:5432/rag"
make test && make lint && make typecheck
make web-test && make web-build
```

## 示例推送命令（自行执行）

```bash
git init   # 若尚未初始化
git add .
git status   # 确认无 .env
git commit -m "feat: enterprise RAG platform with hybrid retrieval and cited SSE chat"
git remote add origin https://github.com/Luna-xk/enterprise-rag-platform.git
git push -u origin main
```
