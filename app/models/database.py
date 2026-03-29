from datetime import datetime
from enum import Enum
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Table,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


class Base(DeclarativeBase):
    pass


# Association tables
task_dependencies = Table(
    "task_dependencies",
    Base.metadata,
    Column("task_id", Integer, ForeignKey("tasks.id"), primary_key=True),
    Column("depends_on_id", Integer, ForeignKey("tasks.id"), primary_key=True),
)


class TaskStatus(str, Enum):
    BACKLOG = "backlog"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    BLOCKED = "blocked"
    DONE = "done"


class TaskPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TaskType(str, Enum):
    EPIC = "epic"
    STORY = "story"
    SUBTASK = "subtask"


class AgentRole(str, Enum):
    ARCHITECT = "architect"
    CODER = "coder"
    REVIEWER = "reviewer"
    TESTER = "tester"
    DEBUGGER = "debugger"
    OPTIMIZER = "optimizer"
    DOCUMENTER = "documenter"


class AgentStatus(str, Enum):
    IDLE = "idle"
    WORKING = "working"
    OFFLINE = "offline"


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[AgentRole] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[AgentStatus] = mapped_column(String(20), default=AgentStatus.IDLE)
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    max_concurrent_tasks: Mapped[int] = mapped_column(Integer, default=3)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    assignments: Mapped[List["TaskAssignment"]] = relationship(
        back_populates="agent", lazy="dynamic"
    )
    comments: Mapped[List["Comment"]] = relationship(back_populates="agent", lazy="dynamic")
    activities: Mapped[List["Activity"]] = relationship(back_populates="agent", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<Agent {self.name} ({self.role.value})>"

    @property
    def current_tasks(self) -> List["TaskAssignment"]:
        return [
            a
            for a in self.assignments
            if a.task.status in [TaskStatus.IN_PROGRESS, TaskStatus.REVIEW]
        ]

    @property
    def is_available(self) -> bool:
        return (
            self.is_active
            and self.status == AgentStatus.IDLE
            and len(self.current_tasks) < self.max_concurrent_tasks
        )


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    task_type: Mapped[TaskType] = mapped_column(String(20), default=TaskType.STORY)
    status: Mapped[TaskStatus] = mapped_column(String(20), default=TaskStatus.BACKLOG)
    priority: Mapped[TaskPriority] = mapped_column(String(20), default=TaskPriority.MEDIUM)

    # Hierarchy
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tasks.id"), nullable=True)

    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Estimates
    estimated_hours: Mapped[Optional[float]] = mapped_column(nullable=True)
    actual_hours: Mapped[Optional[float]] = mapped_column(nullable=True)

    # Progress tracking
    progress: Mapped[int] = mapped_column(Integer, default=0)  # 0-100

    # Relationships
    parent: Mapped[Optional["Task"]] = relationship(
        "Task", back_populates="children", remote_side=[id]
    )
    children: Mapped[List["Task"]] = relationship("Task", back_populates="parent", lazy="dynamic")

    # Dependencies
    depends_on: Mapped[List["Task"]] = relationship(
        "Task",
        secondary=task_dependencies,
        primaryjoin=id == task_dependencies.c.task_id,
        secondaryjoin=id == task_dependencies.c.depends_on_id,
        backref="blocking",
    )

    # Agent assignments
    assignments: Mapped[List["TaskAssignment"]] = relationship(
        back_populates="task", lazy="dynamic", cascade="all, delete-orphan"
    )

    # Comments and activities
    comments: Mapped[List["Comment"]] = relationship(
        back_populates="task", lazy="dynamic", cascade="all, delete-orphan"
    )
    activities: Mapped[List["Activity"]] = relationship(
        back_populates="task", lazy="dynamic", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Task {self.title[:30]} ({self.status.value})>"

    @property
    def assigned_agents(self) -> List[Agent]:
        return [a.agent for a in self.assignments if a.is_active]

    @property
    def is_blocked(self) -> bool:
        return any(dep.status != TaskStatus.DONE for dep in self.depends_on)

    @property
    def can_start(self) -> bool:
        return self.status == TaskStatus.READY and not self.is_blocked


class TaskAssignment(Base):
    __tablename__ = "task_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), nullable=False)
    role_in_task: Mapped[str] = mapped_column(String(50), default="worker")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    contribution_summary: Mapped[Optional[str]] = mapped_column(Text)

    # Relationships
    task: Mapped[Task] = relationship(back_populates="assignments")
    agent: Mapped[Agent] = relationship(back_populates="assignments")

    def __repr__(self) -> str:
        return f"<Assignment {self.agent.name} -> {self.task.title[:20]}>"


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_agent_message: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Thread support
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("comments.id"), nullable=True)

    # Relationships
    task: Mapped[Task] = relationship(back_populates="comments")
    agent: Mapped[Agent] = relationship(back_populates="comments")
    parent: Mapped[Optional["Comment"]] = relationship(
        "Comment", back_populates="replies", remote_side=[id]
    )
    replies: Mapped[List["Comment"]] = relationship(
        "Comment", back_populates="parent", lazy="dynamic"
    )

    def __repr__(self) -> str:
        return f"<Comment by {self.agent.name[:20]}>"


class ActivityType(str, Enum):
    TASK_CREATED = "task_created"
    TASK_UPDATED = "task_updated"
    TASK_STATUS_CHANGED = "task_status_changed"
    TASK_ASSIGNED = "task_assigned"
    TASK_COMPLETED = "task_completed"
    AGENT_JOINED = "agent_joined"
    AGENT_LEFT = "agent_left"
    COMMENT_ADDED = "comment_added"
    PROGRESS_UPDATED = "progress_updated"
    CONFLICT_RESOLVED = "conflict_resolved"


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tasks.id"), nullable=True)
    agent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("agents.id"), nullable=True)
    activity_type: Mapped[ActivityType] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text)  # JSON string
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    task: Mapped[Optional[Task]] = relationship(back_populates="activities")
    agent: Mapped[Optional[Agent]] = relationship(back_populates="activities")

    def __repr__(self) -> str:
        return f"<Activity {self.activity_type.value}>"


# Database setup
def get_engine(db_path: str = "kanban.db"):
    return create_engine(f"sqlite:///{db_path}", echo=False)


def init_db(engine):
    Base.metadata.create_all(engine)


def get_session_maker(engine):
    return sessionmaker(bind=engine)
