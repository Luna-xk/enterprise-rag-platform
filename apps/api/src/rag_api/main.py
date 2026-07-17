import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from rag_api.admin.router import router as admin_router
from rag_api.auth.router import router as auth_router
from rag_api.chat.router import router as chat_router
from rag_api.core.logging import configure_logging
from rag_api.knowledge.router import router as knowledge_router
from rag_api.providers.router import router as providers_router
from rag_api.retrieval.router import router as retrieval_router


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title="Private RAG API")

    cors_origins = [
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        started_at = perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            response = JSONResponse(
                status_code=500, content={"detail": "Internal Server Error"}
            )
        duration_ms = round((perf_counter() - started_at) * 1000, 3)
        response.headers["X-Request-ID"] = request_id
        logging.getLogger("rag_api.access").info(
            "request_completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(auth_router)
    app.include_router(knowledge_router)
    app.include_router(providers_router)
    app.include_router(chat_router)
    app.include_router(retrieval_router)
    app.include_router(admin_router)
    return app


app = create_app()
