import json
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, List, Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.models.database import Activity, ActivityType, Task, get_engine, init_db
from app.models.seed import init_database
from app.routers import agents, board, orchestration, tasks
from app.services.openrouter import get_openrouter_client


# Initialize database on startup
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_database()
    yield
    # Shutdown


app = FastAPI(
    title="Kanban Agent Orchestrator",
    description="AI-powered kanban board with multi-agent collaboration",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files and templates
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Include routers
app.include_router(board.router, prefix="/board", tags=["board"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
app.include_router(agents.router, prefix="/api/agents", tags=["agents"])
app.include_router(
    orchestration.router, prefix="/api/orchestrate", tags=["orchestration"]
)


# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: Dict):
        """Broadcast a message to all connected clients."""
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)

        # Clean up disconnected clients
        for conn in disconnected:
            self.disconnect(conn)

    async def broadcast_task_update(self, task_id: int, update_type: str, data: Dict):
        """Broadcast a task-specific update."""
        await self.broadcast(
            {
                "type": "task_update",
                "task_id": task_id,
                "update_type": update_type,
                "data": data,
                "timestamp": datetime.utcnow().isoformat(),
            }
        )

    async def broadcast_activity(self, activity: Dict):
        """Broadcast an activity to all clients."""
        await self.broadcast(
            {
                "type": "activity",
                "data": activity,
                "timestamp": datetime.utcnow().isoformat(),
            }
        )

    async def broadcast_agent_status(self, agent_id: int, status: str):
        """Broadcast agent status change."""
        await self.broadcast(
            {
                "type": "agent_status",
                "agent_id": agent_id,
                "status": status,
                "timestamp": datetime.utcnow().isoformat(),
            }
        )


# Global connection manager
manager = ConnectionManager()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time updates."""
    await manager.connect(websocket)
    try:
        while True:
            # Receive messages from clients (if any)
            data = await websocket.receive_text()
            message = json.loads(data)

            # Handle client messages (e.g., ping, subscribe to specific task)
            if message.get("type") == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"WebSocket error: {e}")
        manager.disconnect(websocket)


@app.get("/")
async def root():
    """Redirect to the kanban board."""
    from fastapi.responses import RedirectResponse

    return RedirectResponse(url="/board")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "websocket_connections": len(manager.active_connections),
    }


# Function to broadcast updates (used by other modules)
async def broadcast_task_change(task_id: int, change_type: str, data: Dict):
    """Broadcast a task change to all connected clients."""
    await manager.broadcast_task_update(task_id, change_type, data)


async def broadcast_new_activity(activity: Activity):
    """Broadcast a new activity."""
    await manager.broadcast_activity(
        {
            "id": activity.id,
            "type": activity.activity_type.value,
            "description": activity.description,
            "task_id": activity.task_id,
            "agent_id": activity.agent_id,
            "timestamp": activity.created_at.isoformat(),
        }
    )


async def broadcast_agent_state_change(agent_id: int, new_status: str):
    """Broadcast agent status change."""
    await manager.broadcast_agent_status(agent_id, new_status)
