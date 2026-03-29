import os
import sys
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
import asyncio

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.database import (
    Base,
    Agent,
    Task,
    TaskStatus,
    TaskAssignment,
    AgentStatus,
    AgentRole,
)
from app.models.seed import seed_agents

# Use file-based SQLite for testing (more stable with FastAPI TestClient)
TEST_DATABASE_URL = "sqlite:///./test.db"


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def db_engine():
    """Create a database engine for the test session."""
    # Remove old test db if exists
    if os.path.exists("./test.db"):
        os.remove("./test.db")

    engine = create_engine(
        TEST_DATABASE_URL, echo=False, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)

    # Seed agents once
    Session = sessionmaker(bind=engine)
    session = Session()
    seed_agents(session)
    session.close()

    yield engine

    # Cleanup
    Base.metadata.drop_all(engine)
    if os.path.exists("./test.db"):
        os.remove("./test.db")


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Create a fresh database session for each test."""
    Session = sessionmaker(bind=db_engine)
    session = Session()

    yield session

    # Rollback any changes
    session.rollback()
    session.close()


@pytest.fixture(scope="function")
def test_client(db_engine):
    """Create a test client with the test database."""
    # Store the original get_engine function
    import app.models.database as db_module
    import app.routers.board as board_module
    import app.routers.tasks as tasks_module
    import app.routers.agents as agents_module
    import app.routers.orchestration as orchestration_module

    original_get_engine = db_module.get_engine
    original_board_get_engine = getattr(board_module, "get_engine", None)
    original_tasks_get_engine = getattr(tasks_module, "get_engine", None)
    original_agents_get_engine = getattr(agents_module, "get_engine", None)
    original_orchestration_get_engine = getattr(
        orchestration_module, "get_engine", None
    )

    # Create a factory that returns our test engine
    def override_get_engine(db_path="kanban.db"):
        return db_engine

    # Monkey patch all get_engine references
    db_module.get_engine = override_get_engine
    board_module.get_engine = override_get_engine
    tasks_module.get_engine = override_get_engine
    agents_module.get_engine = override_get_engine
    orchestration_module.get_engine = override_get_engine

    # Import app after patching
    from app.main import app

    # Create TestClient
    client = TestClient(app)

    yield client

    # Restore original functions
    db_module.get_engine = original_get_engine
    if original_board_get_engine:
        board_module.get_engine = original_board_get_engine
    if original_tasks_get_engine:
        tasks_module.get_engine = original_tasks_get_engine
    if original_agents_get_engine:
        agents_module.get_engine = original_agents_get_engine
    if original_orchestration_get_engine:
        orchestration_module.get_engine = original_orchestration_get_engine


@pytest.fixture(scope="function")
def sample_task(test_client, db_session):
    """Create a sample task for testing."""
    task = Task(
        title="Test Implementation Task",
        description="This is a test task for implementation",
        task_type="story",
        priority="high",
        status=TaskStatus.BACKLOG,
        estimated_hours=8.0,
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)
    return task


@pytest.fixture(scope="function")
def sample_epic(test_client, db_session):
    """Create a sample epic with subtasks."""
    epic = Task(
        title="Test Epic",
        description="A test epic with subtasks",
        task_type="epic",
        priority="high",
        status=TaskStatus.BACKLOG,
    )
    db_session.add(epic)
    db_session.commit()
    db_session.refresh(epic)

    # Create subtasks
    for i in range(3):
        subtask = Task(
            title=f"Subtask {i + 1}",
            description=f"Subtask {i + 1} description",
            task_type="subtask",
            priority="medium",
            status=TaskStatus.BACKLOG,
            parent_id=epic.id,
        )
        db_session.add(subtask)

    db_session.commit()
    return epic


@pytest.fixture(scope="function")
def assigned_task(test_client, db_session, sample_task):
    """Create a task with agent assignments."""
    agent = db_session.query(Agent).first()

    assignment = TaskAssignment(
        task_id=sample_task.id, agent_id=agent.id, role_in_task="lead", is_active=True
    )
    db_session.add(assignment)

    sample_task.status = TaskStatus.IN_PROGRESS
    agent.status = AgentStatus.WORKING

    db_session.commit()
    db_session.refresh(sample_task)
    return sample_task
