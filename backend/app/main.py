import asyncio
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import EVENT_HUB, router
from app.config import BASE_DIR, get_settings
from app.db.session import SessionLocal, init_db
from app.agents.registry import sync_agent_registry
from app.services.auth import seed_default_users


settings = get_settings()

app = FastAPI(
    title="ESG Sustainability Intelligence Platform",
    description="Autonomous 12-Agent AI Platform for BRSR, GRI, IFRS S1/S2, ESRS & GHG Protocol Reporting",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    with SessionLocal() as db:
        sync_agent_registry(db)
        seed_default_users(db)
    print(f"[ESG Platform] Ready -> Open http://127.0.0.1:{settings.app_port} (or http://localhost:{settings.app_port}) in your browser.")


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket, workflow_id: str | None = None):
    await websocket.accept()
    loop = asyncio.get_running_loop()
    queue = EVENT_HUB.subscribe(loop, workflow_id=workflow_id)
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=25.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"event": "heartbeat", "data": {}})
    except WebSocketDisconnect:
        EVENT_HUB.unsubscribe(queue)
    except Exception:
        EVENT_HUB.unsubscribe(queue)


# Serve built frontend static files in Docker / production when frontend/dist exists
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
