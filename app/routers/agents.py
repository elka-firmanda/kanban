from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.database import Agent, AgentStatus, TaskAssignment, get_engine
from app.models.schemas import (
    AgentCreate,
    AgentResponse,
    AgentUpdate,
    AgentWorkload,
    WorkloadDashboard,
)
from sqlalchemy.orm import sessionmaker

router = APIRouter()


def get_db():
    engine = get_engine()
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/", response_model=List[AgentResponse])
async def list_agents(
    status: Optional[AgentStatus] = None,
    is_active: Optional[bool] = True,
    db: Session = Depends(get_db),
):
    """List all agents with optional filtering."""
    query = db.query(Agent)

    if is_active is not None:
        query = query.filter(Agent.is_active == is_active)

    if status:
        query = query.filter(Agent.status == status)

    agents = query.all()

    # Add computed fields
    result = []
    for agent in agents:
        current_tasks = [a for a in agent.assignments if a.is_active]
        result.append(
            AgentResponse(
                id=agent.id,
                name=agent.name,
                role=agent.role,
                model=agent.model,
                description=agent.description,
                max_concurrent_tasks=agent.max_concurrent_tasks,
                status=agent.status,
                is_active=agent.is_active,
                created_at=agent.created_at,
                updated_at=agent.updated_at,
                current_task_count=len(current_tasks),
                is_available=agent.is_available,
            )
        )

    return result


@router.post("/", response_model=AgentResponse)
async def create_agent(agent_data: AgentCreate, db: Session = Depends(get_db)):
    """Create a new agent."""
    agent = Agent(
        name=agent_data.name,
        role=agent_data.role,
        model=agent_data.model,
        description=agent_data.description,
        max_concurrent_tasks=agent_data.max_concurrent_tasks,
        status=AgentStatus.IDLE,
        is_active=True,
    )

    db.add(agent)
    db.commit()
    db.refresh(agent)

    return AgentResponse(
        id=agent.id,
        name=agent.name,
        role=agent.role,
        model=agent.model,
        description=agent.description,
        max_concurrent_tasks=agent.max_concurrent_tasks,
        status=agent.status,
        is_active=agent.is_active,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
        current_task_count=0,
        is_available=True,
    )


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(agent_id: int, db: Session = Depends(get_db)):
    """Get a specific agent by ID."""
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    current_tasks = [a for a in agent.assignments if a.is_active]

    return AgentResponse(
        id=agent.id,
        name=agent.name,
        role=agent.role,
        model=agent.model,
        description=agent.description,
        max_concurrent_tasks=agent.max_concurrent_tasks,
        status=agent.status,
        is_active=agent.is_active,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
        current_task_count=len(current_tasks),
        is_available=agent.is_available,
    )


@router.patch("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: int,
    agent_update: AgentUpdate,
    db: Session = Depends(get_db),
):
    """Update an agent."""
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    update_data = agent_update.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(agent, field, value)

    db.commit()
    db.refresh(agent)

    current_tasks = [a for a in agent.assignments if a.is_active]

    return AgentResponse(
        id=agent.id,
        name=agent.name,
        role=agent.role,
        model=agent.model,
        description=agent.description,
        max_concurrent_tasks=agent.max_concurrent_tasks,
        status=agent.status,
        is_active=agent.is_active,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
        current_task_count=len(current_tasks),
        is_available=agent.is_available,
    )


@router.delete("/{agent_id}")
async def delete_agent(agent_id: int, db: Session = Depends(get_db)):
    """Delete (deactivate) an agent."""
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    # Soft delete - just deactivate
    agent.is_active = False
    db.commit()

    return {"message": "Agent deactivated successfully"}


@router.get("/{agent_id}/workload")
async def get_agent_workload(agent_id: int, db: Session = Depends(get_db)):
    """Get detailed workload information for an agent."""
    from app.services.orchestrator import AgentOrchestrator

    orchestrator = AgentOrchestrator(db)
    workload = orchestrator.get_agent_workload(agent_id)

    return workload


@router.get("/dashboard/workload", response_model=WorkloadDashboard)
async def get_workload_dashboard(db: Session = Depends(get_db)):
    """Get workload dashboard for all agents."""
    from datetime import datetime, timedelta

    agents = db.query(Agent).filter(Agent.is_active == True).all()

    agent_workloads = []
    for agent in agents:
        active_assignments = [a for a in agent.assignments if a.is_active]

        # Calculate today's completed tasks
        today = datetime.utcnow().date()
        completed_today = len(
            [a for a in agent.assignments if a.completed_at and a.completed_at.date() == today]
        )

        # Get current task details
        current_tasks = []
        for assignment in active_assignments:
            task = assignment.task
            current_tasks.append(
                {
                    "id": task.id,
                    "title": task.title,
                    "status": task.status.value,
                    "progress": task.progress,
                }
            )

        agent_workloads.append(
            AgentWorkload(
                agent=AgentResponse(
                    id=agent.id,
                    name=agent.name,
                    role=agent.role,
                    model=agent.model,
                    description=agent.description,
                    max_concurrent_tasks=agent.max_concurrent_tasks,
                    status=agent.status,
                    is_active=agent.is_active,
                    created_at=agent.created_at,
                    updated_at=agent.updated_at,
                    current_task_count=len(active_assignments),
                    is_available=agent.is_available,
                ),
                active_assignments=len(active_assignments),
                completed_tasks_today=completed_today,
                average_completion_time=None,  # Would need more complex calculation
                current_tasks=current_tasks,
            )
        )

    # Count unassigned tasks
    from app.models.database import Task

    unassigned_count = db.query(Task).filter(~Task.assignments.any()).count()

    total_active = sum(wl.active_assignments for wl in agent_workloads)

    return WorkloadDashboard(
        agents=agent_workloads,
        unassigned_tasks_count=unassigned_count,
        total_active_tasks=total_active,
    )
