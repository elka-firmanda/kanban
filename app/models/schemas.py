from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, field_serializer

from app.models.database import (
    ActivityType,
    AgentRole,
    AgentStatus,
    TaskPriority,
    TaskStatus,
    TaskType,
)


# Helper to serialize enums
def serialize_enum(value):
    """Serialize enum to string value."""
    if hasattr(value, "value"):
        return value.value
    return str(value)


# Agent Schemas
class AgentBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    role: str  # Store as string
    model: str
    description: Optional[str] = None
    max_concurrent_tasks: int = 3


class AgentCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    role: AgentRole
    model: str
    description: Optional[str] = None
    max_concurrent_tasks: int = 3


class AgentUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: Optional[str] = None
    status: Optional[AgentStatus] = None
    is_active: Optional[bool] = None
    max_concurrent_tasks: Optional[int] = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    role: str
    model: str
    description: Optional[str] = None
    max_concurrent_tasks: int
    status: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    current_task_count: int = 0
    is_available: bool = False

    @field_serializer("role")
    def serialize_role(self, role: Any) -> str:
        return serialize_enum(role)

    @field_serializer("status")
    def serialize_status(self, status: Any) -> str:
        return serialize_enum(status)


# Task Assignment Schemas
class TaskAssignmentBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role_in_task: str = "worker"


class TaskAssignmentCreate(TaskAssignmentBase):
    agent_id: int


class TaskAssignmentResponse(TaskAssignmentBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    agent: AgentResponse
    is_active: bool
    assigned_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


# Task Schemas
class TaskBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    description: Optional[str] = None
    task_type: TaskType = TaskType.STORY
    priority: TaskPriority = TaskPriority.MEDIUM
    estimated_hours: Optional[float] = None
    parent_id: Optional[int] = None


class TaskCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    description: Optional[str] = None
    task_type: TaskType = TaskType.STORY
    priority: TaskPriority = TaskPriority.MEDIUM
    estimated_hours: Optional[float] = None
    parent_id: Optional[int] = None
    depends_on_ids: List[int] = []


class TaskUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    progress: Optional[int] = None
    estimated_hours: Optional[float] = None
    actual_hours: Optional[float] = None


class TaskStatusUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: TaskStatus


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: Optional[str] = None
    task_type: str
    priority: str
    parent_id: Optional[int] = None
    status: str
    progress: int
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    actual_hours: Optional[float] = None
    estimated_hours: Optional[float] = None
    is_blocked: bool = False
    can_start: bool = False
    children: List["TaskResponse"] = []
    depends_on: List[int] = []
    blocking: List[int] = []
    assignments: List[TaskAssignmentResponse] = []

    @field_serializer("task_type", "status", "priority")
    def serialize_enums(self, value: Any) -> str:
        return serialize_enum(value)


class TaskDetailResponse(TaskResponse):
    comments: List["CommentResponse"] = []
    activities: List["ActivityResponse"] = []


# Comment Schemas
class CommentBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    content: str
    parent_id: Optional[int] = None


class CommentCreate(CommentBase):
    agent_id: int


class CommentResponse(CommentBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    agent: AgentResponse
    is_agent_message: bool
    created_at: datetime
    replies: List["CommentResponse"] = []


# Activity Schemas
class ActivityBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    activity_type: ActivityType
    description: str
    metadata_json: Optional[str] = None


class ActivityCreate(ActivityBase):
    model_config = ConfigDict(from_attributes=True)

    task_id: Optional[int] = None
    agent_id: Optional[int] = None


class ActivityResponse(ActivityBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: Optional[int] = None
    agent: Optional[AgentResponse] = None
    created_at: datetime

    @field_serializer("activity_type")
    def serialize_activity_type(self, value: Any) -> str:
        return serialize_enum(value)


# Kanban Board Schema
class KanbanColumn(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: TaskStatus
    tasks: List[TaskResponse]
    count: int


class KanbanBoard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    columns: List[KanbanColumn]
    total_tasks: int


# Workload Dashboard Schema
class AgentWorkload(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent: AgentResponse
    active_assignments: int
    completed_tasks_today: int
    average_completion_time: Optional[float] = None
    current_tasks: List[TaskResponse]


class WorkloadDashboard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agents: List[AgentWorkload]
    unassigned_tasks_count: int
    total_active_tasks: int


# Orchestrator Schemas
class TaskOrchestrateRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: int
    preferred_agents: Optional[List[int]] = None
    auto_assign: bool = True


class TaskOrchestrateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: int
    assigned_agents: List[AgentResponse]
    message: str


# WebSocket Messages
class WSMessage(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    type: str
    data: Dict[str, Any]
    timestamp: datetime = datetime.utcnow()
