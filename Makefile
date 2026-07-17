.PHONY: sync test lint typecheck run up down web-install web-test web-build e2e smoke-ollama

sync:
	cd apps/api && uv sync

test:
	cd apps/api && TEST_DATABASE_URL="$${TEST_DATABASE_URL:-postgresql+asyncpg://rag:replace-with-postgres-password@localhost:5432/rag}" uv run pytest -v

lint:
	cd apps/api && uv run ruff check .
	cd apps/web && npm run lint

typecheck:
	cd apps/api && uv run mypy src

run:
	cd apps/api && uv run uvicorn rag_api.main:app --reload --host 127.0.0.1 --port 8000

worker:
	cd apps/api && uv run celery -A rag_api.core.celery_app worker --loglevel=INFO

web-install:
	cd apps/web && npm install

web-dev:
	cd apps/web && npm run dev

web-test:
	cd apps/web && npm test

web-build:
	cd apps/web && npm run build

up:
	docker compose up -d --build

down:
	docker compose down

e2e:
	bash scripts/wait-for-services.sh
	cd apps/web && npx playwright test

smoke-ollama:
	cd apps/api && uv run python - <<'PY'
import asyncio
from rag_api.core.config import get_settings
from rag_api.core.models import UserModelSettings
from rag_api.providers.factory import build_provider_bundle

async def main() -> None:
    settings = get_settings()
    bundle = build_provider_bundle(settings, UserModelSettings())
    vectors = await bundle.embedding.embed(["ollama smoke test"])
    chunks = [chunk async for chunk in bundle.chat.stream([])]
    assert vectors and "".join(chunks)
    print("ollama smoke ok")

asyncio.run(main())
PY
