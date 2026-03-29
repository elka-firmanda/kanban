from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.models.database import Agent, Task, TaskStatus, get_engine
from app.models.schemas import KanbanBoard, KanbanColumn
from sqlalchemy.orm import sessionmaker

router = APIRouter()

# Create templates instance with cache disabled
jinja_env = Environment(
    loader=FileSystemLoader("app/templates"),
    autoescape=select_autoescape(["html", "xml"]),
    cache_size=0,  # Disable caching to avoid unhashable dict errors in tests
)
templates = Jinja2Templates(env=jinja_env)


def get_db_session():
    engine = get_engine()
    Session = sessionmaker(bind=engine)
    return Session()


@router.get("/", response_class=HTMLResponse)
async def board_page(request: Request):
    """Render the main kanban board page."""
    session = get_db_session()

    # Get all tasks grouped by status
    tasks = session.query(Task).all()
    agents = session.query(Agent).filter(Agent.is_active == True).all()

    columns = []
    for status in TaskStatus:
        status_tasks = [t for t in tasks if t.status == status]
        columns.append(
            {
                "status": status,
                "status_label": status.value.replace("_", " ").title(),
                "tasks": status_tasks,
                "count": len(status_tasks),
            }
        )

    board = {"columns": columns, "total_tasks": len(tasks)}

    session.close()

    return templates.TemplateResponse(
        "board.html",
        {
            "request": request,
            "board": board,
            "agents": agents,
        },
    )


@router.get("/task/{task_id}", response_class=HTMLResponse)
async def task_detail(request: Request, task_id: int):
    """Render task detail view."""
    session = get_db_session()
    task = session.query(Task).filter(Task.id == task_id).first()
    agents = session.query(Agent).filter(Agent.is_active == True).all()

    session.close()

    if not task:
        return HTMLResponse(content="Task not found", status_code=404)

    return templates.TemplateResponse(
        "task_detail.html",
        {
            "request": request,
            "task": task,
            "agents": agents,
        },
    )


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page(request: Request):
    """Render the workload dashboard."""
    session = get_db_session()
    agents = session.query(Agent).filter(Agent.is_active == True).all()

    # Calculate workload for each agent
    agent_workloads = []
    for agent in agents:
        active = [a for a in agent.assignments if a.is_active]
        agent_workloads.append(
            {
                "agent": agent,
                "active_count": len(active),
                "tasks": [a.task for a in active],
            }
        )

    # Count unassigned tasks
    unassigned_count = session.query(Task).filter(~Task.assignments.any()).count()

    # Calculate total active tasks
    total_active_tasks = sum(wl["active_count"] for wl in agent_workloads)

    session.close()

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "agent_workloads": agent_workloads,
            "unassigned_count": unassigned_count,
            "total_active_tasks": total_active_tasks,
        },
    )


@router.get("/timeline", response_class=HTMLResponse)
async def timeline_page(request: Request):
    """Render the timeline/Gantt view."""
    session = get_db_session()
    tasks = session.query(Task).all()
    session.close()

    return templates.TemplateResponse(
        "timeline.html",
        {
            "request": request,
            "tasks": tasks,
        },
    )
