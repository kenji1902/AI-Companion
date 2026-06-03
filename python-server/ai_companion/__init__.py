from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
import os
load_dotenv()


def create_app() -> FastAPI:
    app = FastAPI(title="AI Companion Python Server", version="1.0.0")

    origins = os.getenv("CORS_ORIGINS", "*")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins.split(",") if origins != "*" else ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from ai_companion.routes import router, register_websocket_routes
    app.include_router(router, prefix="/api")
    register_websocket_routes(app)

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "ai-companion-python"}

    return app
