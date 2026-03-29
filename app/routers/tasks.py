from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.database import (
    Activity,
    ActivityType,
    Agent,
    AgentStatus,
    Task,
    TaskAssignment,
    TaskStatus,
    get_engine,
)
from app.models.schemas import (
    CommentCreate,
    CommentResponse,
    TaskAssignmentCreate,
    TaskCreate,
    TaskResponse,
    TaskStatusUpdate,
    TaskUpdate,
)
from app.services.orchestrator import AgentOrchestrator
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


@router.get("/", response_model=List[TaskResponse])
async def list_tasks(
    status: Optional[TaskStatus] = None,
    assignee_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    """List all tasks with optional filtering."""
    query = db.query(Task)

    if status:
        query = query.filter(Task.status == status)

    if assignee_id:
        query = query.join(Task.assignments).filter(
            TaskAssignment.agent_id == assignee_id,
            TaskAssignment.is_active == True,
        )

    tasks = query.order_by(Task.created_at.desc()).all()
    return tasks


@router.post("/", response_model=TaskResponse)
async def create_task(task_data: TaskCreate, db: Session = Depends(get_db)):
    """Create a new task."""
    task = Task(
        title=task_data.title,
        description=task_data.description,
        task_type=task_data.task_type,
        priority=task_data.priority,
        estimated_hours=task_data.estimated_hours,
        parent_id=task_data.parent_id,
        status=TaskStatus.BACKLOG,
    )

    db.add(task)
    db.flush()  # Get the ID

    # Add dependencies if specified
    if task_data.depends_on_ids:
        for dep_id in task_data.depends_on_ids:
            dep_task = db.query(Task).filter(Task.id == dep_id).first()
            if dep_task:
                task.depends_on.append(dep_task)

    # Log activity
    activity = Activity(
        task_id=task.id,
        activity_type=ActivityType.TASK_CREATED,
        description=f"Created task: {task.title}",
    )
    db.add(activity)

    db.commit()
    db.refresh(task)

    return task


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(task_id: int, db: Session = Depends(get_db)):
    """Get a specific task by ID."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: int,
    task_update: TaskUpdate,
    db: Session = Depends(get_db),
):
    """Update a task."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    update_data = task_update.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(task, field, value)

    task.updated_at = datetime.utcnow()

    # Log activity
    activity = Activity(
        task_id=task.id,
        activity_type=ActivityType.TASK_UPDATED,
        description=f"Updated task: {task.title}",
    )
    db.add(activity)

    db.commit()
    db.refresh(task)

    return task


@router.patch("/{task_id}/status", response_model=TaskResponse)
async def update_task_status(
    task_id: int,
    status_update: TaskStatusUpdate,
    db: Session = Depends(get_db),
):
    """Update task status."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    old_status = task.status
    task.status = status_update.status
    task.updated_at = datetime.utcnow()

    # Update timestamps based on status
    if status_update.status == TaskStatus.IN_PROGRESS and not task.started_at:
        task.started_at = datetime.utcnow()

    if status_update.status == TaskStatus.DONE and not task.completed_at:
        task.completed_at = datetime.utcnow()
        # Mark all assignments as completed
        for assignment in task.assignments:
            if assignment.is_active:
                assignment.is_active = False
                assignment.completed_at = datetime.utcnow()
                assignment.agent.status = AgentStatus.IDLE

    # Log activity
    old_status_str = (
        old_status.value if hasattr(old_status, "value") else str(old_status)
    )
    new_status_str = (
        status_update.status.value
        if hasattr(status_update.status, "value")
        else str(status_update.status)
    )

    activity = Activity(
        task_id=task.id,
        activity_type=ActivityType.TASK_STATUS_CHANGED,
        description=f"Status changed from {old_status_str} to {new_status_str}",
        metadata_json=f'{{"old": "{old_status_str}", "new": "{new_status_str}"}}',
    )
    db.add(activity)

    db.commit()
    db.refresh(task)

    return task


@router.delete("/{task_id}")
async def delete_task(task_id: int, db: Session = Depends(get_db)):
    """Delete a task."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    db.delete(task)
    db.commit()

    return {"message": "Task deleted successfully"}


@router.post("/{task_id}/assign")
async def assign_agent_to_task(
    task_id: int,
    assignment: TaskAssignmentCreate,
    db: Session = Depends(get_db),
):
    """Manually assign an agent to a task."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    agent = db.query(Agent).filter(Agent.id == assignment.agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    # Check if already assigned
    existing = (
        db.query(TaskAssignment)
        .filter(
            TaskAssignment.task_id == task_id,
            TaskAssignment.agent_id == assignment.agent_id,
            TaskAssignment.is_active == True,
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400, detail="Agent already assigned to this task"
        )

    # Create assignment
    new_assignment = TaskAssignment(
        task_id=task_id,
        agent_id=assignment.agent_id,
        role_in_task=assignment.role_in_task,
        is_active=True,
        assigned_at=datetime.utcnow(),
    )

    db.add(new_assignment)

    # Update agent status
    agent.status = AgentStatus.WORKING

    # Update task status
    if task.status == TaskStatus.READY:
        task.status = TaskStatus.IN_PROGRESS
        task.started_at = datetime.utcnow()

    # Log activity
    activity = Activity(
        task_id=task.id,
        agent_id=agent.id,
        activity_type=ActivityType.TASK_ASSIGNED,
        description=f"{agent.name} assigned to task",
    )
    db.add(activity)

    db.commit()

    return {
        "message": f"Agent {agent.name} assigned to task",
        "assignment_id": new_assignment.id,
    }


@router.delete("/{task_id}/assign/{agent_id}")
async def unassign_agent_from_task(
    task_id: int,
    agent_id: int,
    db: Session = Depends(get_db),
):
    """Remove an agent from a task."""
    orchestrator = AgentOrchestrator(db)
    success = await orchestrator.unassign_agent(task_id, agent_id)

    if not success:
        raise HTTPException(status_code=404, detail="Assignment not found")

    return {"message": "Agent unassigned from task"}


@router.get("/{task_id}/comments", response_model=List[CommentResponse])
async def get_task_comments(task_id: int, db: Session = Depends(get_db)):
    """Get all comments for a task."""
    from app.models.database import Comment

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    return (
        db.query(Comment)
        .filter(Comment.task_id == task_id)
        .order_by(Comment.created_at.desc())
        .all()
    )


@router.post("/{task_id}/comments", response_model=CommentResponse)
async def add_comment(
    task_id: int,
    comment_data: CommentCreate,
    db: Session = Depends(get_db),
):
    """Add a comment to a task."""
    from app.models.database import Comment

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    agent = db.query(Agent).filter(Agent.id == comment_data.agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    comment = Comment(
        task_id=task_id,
        agent_id=comment_data.agent_id,
        content=comment_data.content,
        parent_id=comment_data.parent_id,
        is_agent_message=True,
    )

    db.add(comment)

    # Log activity
    activity = Activity(
        task_id=task.id,
        agent_id=agent.id,
        activity_type=ActivityType.COMMENT_ADDED,
        description=f"Comment added by {agent.name}",
    )
    db.add(activity)

    db.commit()
    db.refresh(comment)

    return comment
